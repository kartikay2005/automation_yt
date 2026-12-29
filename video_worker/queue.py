"""Persistent production queue and quota ledger."""
import contextlib
import hashlib
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone, timedelta
from difflib import SequenceMatcher
from pathlib import Path

STATES = {
    "PENDING": {"GENERATING", "CANCELLED"},
    "GENERATING": {"RENDERING", "FAILED", "QUOTA_EXHAUSTED", "CANCELLED"},
    "RENDERING": {"VALIDATING", "FAILED", "CANCELLED"},
    "VALIDATING": {"READY_FOR_REVIEW", "FAILED", "CANCELLED"},
    "READY_FOR_REVIEW": {"APPROVED", "CANCELLED"},
    "APPROVED": {"UPLOADING", "CANCELLED"},
    "UPLOADING": {"SCHEDULED", "PUBLISHED", "PRIVATE_UPLOADED", "UPLOAD_UNVERIFIED", "FAILED", "QUOTA_EXHAUSTED"},
    "UPLOAD_UNVERIFIED": set(),
    "PRIVATE_UPLOADED": {"SCHEDULED", "PUBLISHED"},
    "SCHEDULED": {"PUBLISHED", "FAILED"},
    "FAILED": {"PENDING", "CANCELLED"},
    "QUOTA_EXHAUSTED": {"PENDING", "CANCELLED"},
    "CANCELLED": set(), "PUBLISHED": set(),
}

def now():
    return datetime.now(timezone.utc).isoformat()

def normalized(topic):
    return " ".join(re.findall(r"\w+", topic.casefold()))

class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS content (
              id TEXT PRIMARY KEY, topic TEXT NOT NULL, normalized TEXT UNIQUE NOT NULL,
              category TEXT, audience TEXT, brief TEXT, status TEXT NOT NULL,
              script_path TEXT, video_path TEXT, thumbnail_path TEXT, duration REAL,
              title TEXT, description TEXT, hashtags TEXT, approved INTEGER DEFAULT 0,
              publish_at TEXT, youtube_id TEXT UNIQUE, retries INTEGER DEFAULT 0,
              error TEXT, created TEXT, updated TEXT, upload_session TEXT);
            CREATE TABLE IF NOT EXISTS events (
              id INTEGER PRIMARY KEY, content_id TEXT, at TEXT, event TEXT, detail TEXT);
            CREATE TABLE IF NOT EXISTS usage (
              id INTEGER PRIMARY KEY, provider TEXT, model TEXT, at TEXT, characters INTEGER, content_id TEXT);
            CREATE TABLE IF NOT EXISTS health (
              provider TEXT PRIMARY KEY, failures INTEGER DEFAULT 0, blocked_until TEXT, reason TEXT);
            CREATE TABLE IF NOT EXISTS youtube_usage (
              id INTEGER PRIMARY KEY, operation TEXT, at TEXT);
            CREATE TABLE IF NOT EXISTS publish_permissions (
              content_id TEXT PRIMARY KEY, mode TEXT NOT NULL, authorized_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS review_fingerprints (
              content_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS production_stages (
              content_id TEXT PRIMARY KEY, stage TEXT NOT NULL, updated TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS cancellation_requests (
              content_id TEXT PRIMARY KEY, requested TEXT NOT NULL);
            """)
            db.execute("BEGIN IMMEDIATE")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(usage)")}
            if "content_id" not in columns:
                db.execute("ALTER TABLE usage ADD COLUMN content_id TEXT")

    @contextlib.contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA journal_mode=WAL")
            with db:
                yield db
        finally:
            db.close()

    def event(self, db, ident, event, detail=""):
        db.execute("INSERT INTO events(content_id,at,event,detail) VALUES(?,?,?,?)",
                   (ident, now(), event, str(detail)[:1000]))

    def add(self, topic, category="history", audience="Global English", brief=None):
        from . import originality
        key = normalized(topic)
        if not key or len(topic) > 200:
            raise ValueError("Invalid topic")
        ident = uuid.uuid4().hex
        with originality.intake_lock(self), self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            for row in db.execute("SELECT normalized,status FROM content"):
                if key == row[0] or (row[1] != "CANCELLED" and SequenceMatcher(None, key, row[0]).ratio() >= .88):
                    raise ValueError("Duplicate or similar topic")
            originality.check(originality.history(self), topic, brief)
            db.execute("INSERT INTO content(id,topic,normalized,category,audience,brief,status,created,updated) VALUES(?,?,?,?,?,?, 'PENDING',?,?)",
                       (ident, topic, key, category, audience, json.dumps(brief) if brief else None, now(), now()))
            self.event(db, ident, "PENDING")
        return ident

    def get(self, ident):
        with self.db() as db:
            row = db.execute("""SELECT content.*, production_stages.stage AS stage,
                EXISTS(SELECT 1 FROM cancellation_requests WHERE content_id=content.id) AS cancel_requested
                FROM content LEFT JOIN production_stages ON content.id=production_stages.content_id
                WHERE content.id=?""", (ident,)).fetchone()
            if not row:
                raise KeyError(ident)
            return dict(row)

    def list(self):
        with self.db() as db:
            return [dict(row) for row in db.execute("""SELECT content.*, production_stages.stage AS stage,
                EXISTS(SELECT 1 FROM cancellation_requests WHERE content_id=content.id) AS cancel_requested
                FROM content LEFT JOIN production_stages ON content.id=production_stages.content_id
                ORDER BY content.created""")]

    def record_stage(self, ident, stage):
        allowed = {"SCRIPTING", "GENERATING_AUDIO", "RENDERING", "VALIDATING", "PACKAGING"}
        if stage not in allowed:
            raise ValueError("Unsupported production stage")
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT status FROM content WHERE id=?", (ident,)).fetchone()
            if not row or row["status"] not in ("GENERATING", "RENDERING", "VALIDATING"):
                raise ValueError("Job is not in production")
            if db.execute("SELECT 1 FROM cancellation_requests WHERE content_id=?", (ident,)).fetchone():
                raise RuntimeError("Cancellation requested")
            stamp = now()
            db.execute("""INSERT INTO production_stages(content_id,stage,updated) VALUES(?,?,?)
                ON CONFLICT(content_id) DO UPDATE SET stage=excluded.stage,updated=excluded.updated""",
                (ident, stage, stamp))
            self.event(db, ident, "STAGE", stage)

    def transition(self, ident, target, **fields):
        allowed = {"script_path","video_path","thumbnail_path","duration","title","description",
                   "hashtags","approved","publish_at","youtube_id","error","upload_session"}
        if fields.keys() - allowed:
            raise ValueError("Unsupported fields")
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT status FROM content WHERE id=?", (ident,)).fetchone()
            if not row or target not in STATES[row[0]]:
                raise ValueError("Invalid state transition")
            if target == "READY_FOR_REVIEW" and db.execute(
                    "SELECT 1 FROM cancellation_requests WHERE content_id=?", (ident,)).fetchone():
                target, fields = "CANCELLED", {"error": "Cancelled during production"}
            values = {"status": target, "updated": now(), **fields}
            db.execute("UPDATE content SET " + ",".join(k+"=?" for k in values) + " WHERE id=?",
                       (*values.values(), ident))
            self.event(db, ident, target, fields.get("error", ""))

    def request_cancel(self, ident):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT status,upload_session FROM content WHERE id=?", (ident,)).fetchone()
            if not row:
                raise ValueError("Unknown job")
            if row["upload_session"]:
                raise ValueError("Reconcile the existing upload first")
            if row["status"] in ("GENERATING", "RENDERING", "VALIDATING"):
                cursor = db.execute("INSERT OR IGNORE INTO cancellation_requests VALUES(?,?)", (ident, now()))
                if cursor.rowcount:
                    self.event(db, ident, "CANCEL_REQUESTED")
            elif "CANCELLED" in STATES[row["status"]]:
                db.execute("UPDATE content SET status='CANCELLED',approved=0,updated=? WHERE id=?", (now(), ident))
                db.execute("DELETE FROM publish_permissions WHERE content_id=?", (ident,))
                self.event(db, ident, "CANCELLED")
            else:
                raise ValueError("Job cannot be cancelled")

    def cancellation_requested(self, ident):
        with self.db() as db:
            return bool(db.execute("SELECT 1 FROM cancellation_requests WHERE content_id=?", (ident,)).fetchone())

    def retry(self, ident):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT status,retries,upload_session FROM content WHERE id=?", (ident,)).fetchone()
            if not row or row["status"] not in ("FAILED", "QUOTA_EXHAUSTED"):
                raise ValueError("Invalid state transition")
            if row["upload_session"]:
                raise ValueError("Reconcile the existing upload first")
            if row["retries"] >= 2:
                raise ValueError("Retry limit reached")
            db.execute("UPDATE content SET status='PENDING',error=NULL,retries=retries+1,updated=? WHERE id=?",
                       (now(), ident))
            self.event(db, ident, "PENDING")

    def schedule(self, ident, stamp):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT status,publish_at FROM content WHERE id=?", (ident,)).fetchone()
            if not row or row[0] not in ('PENDING','READY_FOR_REVIEW','APPROVED'):
                raise ValueError("Cannot change schedule in this state")
            if row[1] != stamp:
                db.execute("DELETE FROM publish_permissions WHERE content_id=?", (ident,))
                db.execute("UPDATE content SET publish_at=?,updated=? WHERE id=?", (stamp, now(), ident))

    @staticmethod
    def fingerprint(row, db=None):
        digest = hashlib.sha256()
        if row["video_path"]:
            manifest = Path(row["video_path"]).with_name("manifest.json")
            if manifest.is_file():
                from .package import verify_package
                verify_package(manifest.parent)
                digest.update(manifest.read_bytes())
            elif db is not None and db.execute(
                    "SELECT 1 FROM events WHERE content_id=? AND event='STAGE' AND detail='PACKAGING'",
                    (row["id"],)).fetchone():
                raise ValueError("Review package manifest is missing")
        for field in ("script_path", "video_path", "thumbnail_path"):
            if not row[field]:
                raise ValueError("Review artifacts are missing")
            digest.update(field.encode())
            with Path(row[field]).open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
        for field in ("title", "description", "hashtags"):
            digest.update(json.dumps(row[field], ensure_ascii=False).encode())
        return digest.hexdigest()

    def approve(self, ident, *, expected_fingerprint=None):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM content WHERE id=?", (ident,)).fetchone()
            if not row or row["status"] not in ("READY_FOR_REVIEW", "APPROVED"):
                raise ValueError("Video is not ready for review")
            fingerprint = self.fingerprint(row, db)
            if expected_fingerprint is not None and fingerprint != expected_fingerprint:
                raise ValueError("Review materials changed. Review the video again.")
            db.execute("INSERT OR REPLACE INTO review_fingerprints VALUES(?,?)", (ident, fingerprint))
            db.execute("DELETE FROM publish_permissions WHERE content_id=?", (ident,))
            db.execute("UPDATE content SET status='APPROVED',approved=1,updated=? WHERE id=?", (now(), ident))
            self.event(db, ident, "APPROVED")

    def verify_review(self, ident):
        with self.db() as db:
            row = db.execute("SELECT * FROM content WHERE id=?", (ident,)).fetchone()
            saved = db.execute("SELECT fingerprint FROM review_fingerprints WHERE content_id=?", (ident,)).fetchone()
            if not row or not saved or self.fingerprint(row, db) != saved[0]:
                raise ValueError("Artifacts or metadata changed; human review is required again")

    def authorize_schedule(self, ident, expected_schedule=None):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT status,approved,publish_at FROM content WHERE id=?", (ident,)).fetchone()
            if not row or row[0] != 'APPROVED' or not row[1] or not row[2] or datetime.fromisoformat(row[2]) <= datetime.now(timezone.utc):
                raise ValueError("Approved video and future schedule required")
            if expected_schedule is not None and row[2] != expected_schedule:
                raise ValueError("The schedule changed. Refresh and confirm the new time.")
            db.execute("INSERT OR REPLACE INTO publish_permissions VALUES(?,?,?)", (ident, "scheduled", now()))

    def begin_upload(self, ident, private, expected_schedule, *, immediate=False):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT status,approved,youtube_id,upload_session,publish_at FROM content WHERE id=?", (ident,)).fetchone()
            if not row or row[0] != 'APPROVED' or not row[1] or row[2] or row[3]:
                raise ValueError("Upload requires an approved video without an existing upload")
            if immediate:
                if private or row[4] or expected_schedule:
                    raise ValueError("Immediate publication requires an unscheduled video")
            elif not private:
                permission = db.execute("SELECT mode FROM publish_permissions WHERE content_id=?", (ident,)).fetchone()
                if not permission or permission[0] != 'scheduled' or row[4] != expected_schedule or not row[4] or datetime.fromisoformat(row[4]) <= datetime.now(timezone.utc):
                    raise ValueError("Explicit authorization for the current future schedule is required")
            mode = "immediate" if immediate else ("private" if private else "scheduled")
            db.execute("INSERT OR REPLACE INTO publish_permissions VALUES(?,?,?)", (ident, mode, now()))
            db.execute("UPDATE content SET status='UPLOADING',updated=? WHERE id=?", (now(), ident))
            self.event(db, ident, "UPLOADING")

    def claim(self, daily_limit=3, *, offline=False):
        from . import originality
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM content WHERE status IN ('GENERATING','RENDERING','VALIDATING') LIMIT 1").fetchone():
                return None
            count = db.execute("SELECT count(*) FROM events WHERE event='GENERATING' AND at >= ?",
                               (datetime.now(timezone.utc).date().isoformat(),)).fetchone()[0]
            if count >= min(3, daily_limit):
                return None
            candidates = db.execute("""SELECT id,created,topic,brief FROM content WHERE status='PENDING'
                             AND (?=0 OR brief IS NULL OR (json_type(brief, '$.facts') IS NULL
                                  AND json_type(brief, '$.required_voice') IS NULL))
                             ORDER BY created,id""", (int(offline),)).fetchall()
            for ident, created, topic, brief in candidates:
                try:
                    originality.check(originality.history(self, current=(created, ident)),
                                      topic, json.loads(brief) if brief else None)
                except originality.DuplicateStory as error:
                    # A stale import or retry must not use a daily generation slot.
                    db.execute("UPDATE content SET status='CANCELLED',updated=?,error=? WHERE id=?",
                               (now(), str(error), ident))
                    self.event(db, ident, "CANCELLED", str(error))
                    continue
                break
            else:
                return None
            db.execute("UPDATE content SET status='GENERATING',updated=? WHERE id=?", (now(), ident))
            db.execute("DELETE FROM production_stages WHERE content_id=?", (ident,))
            self.event(db, ident, "GENERATING")
            return ident

    def recover(self):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute("SELECT id,status FROM content WHERE status IN ('GENERATING','RENDERING','VALIDATING')").fetchall()
            for row in rows:
                cancelled = db.execute("SELECT 1 FROM cancellation_requests WHERE content_id=?", (row[0],)).fetchone()
                if cancelled:
                    db.execute("UPDATE content SET status='CANCELLED',updated=?,error=? WHERE id=?",
                               (now(), "Cancelled after interrupted production", row[0]))
                    self.event(db, row[0], "CANCELLED", "Recovered after interruption")
                else:
                    db.execute("UPDATE content SET status='PENDING',updated=?,error=? WHERE id=?",
                               (now(), "Interrupted production; cached artifacts will be reused", row[0]))
                    self.event(db, row[0], "RECOVERED", row[1])

    def recover_uploads(self):
        """Recover interrupted uploads while the caller holds the upload lock."""
        with self.db() as db:
            db.execute("UPDATE content SET status='FAILED',error='Upload interrupted; reconcile session before retry',updated=? WHERE status='UPLOADING'", (now(),))

    def logs(self, ident=None):
        with self.db() as db:
            sql = "SELECT * FROM events" + (" WHERE content_id=?" if ident else "") + " ORDER BY id DESC LIMIT 200"
            return [dict(r) for r in db.execute(sql, (ident,) if ident else ())]

    def quota(self, provider, model, chars, limits, content_id=None):
        """Reserve before calling a provider. Failed calls also consume allowance."""
        stamp = now()
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if not limits:
                raise ValueError("Provider model is not approved")
            health = db.execute("SELECT blocked_until FROM health WHERE provider=?", (provider,)).fetchone()
            if health and health[0] and health[0] > stamp:
                raise ValueError("Provider circuit is open")
            for period, prefix in (("day", stamp[:10]), ("month", stamp[:7])):
                row = db.execute("SELECT count(*),coalesce(sum(characters),0) FROM usage WHERE provider=? AND at LIKE ?",
                                 (provider, prefix+"%")).fetchone()
                if row[0]+1 > limits[period+"_requests"] or row[1]+chars > limits[period+"_characters"]:
                    raise ValueError("Provider quota exhausted")
            db.execute("INSERT INTO usage(provider,model,at,characters,content_id) VALUES(?,?,?,?,?)",
                       (provider, model, stamp, chars, content_id))

    def job_usage(self, ident):
        with self.db() as db:
            return [dict(row) for row in db.execute(
                """SELECT provider,model,count(*) requests,sum(characters) characters
                   FROM usage WHERE content_id=? GROUP BY provider,model""", (ident,))]

    def usage(self):
        with self.db() as db:
            return [dict(r) for r in db.execute("SELECT provider,model,substr(at,1,10) day,count(*) requests,sum(characters) characters FROM usage GROUP BY provider,model,day")]

    def provider_failure(self, provider, reason):
        hours = 24 if "401" in reason or "403" in reason else 0.25
        until = (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()
        with self.db() as db:
            db.execute("INSERT INTO health(provider,failures,blocked_until,reason) VALUES(?,1,?,?) ON CONFLICT(provider) DO UPDATE SET failures=failures+1,blocked_until=excluded.blocked_until,reason=excluded.reason",
                       (provider, until, reason[:100]))

    def health(self):
        with self.db() as db:
            return [dict(r) for r in db.execute("SELECT * FROM health")]

    def youtube_reserve(self, operation, limit=10):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            day = now()[:10]
            count = db.execute("SELECT count(*) FROM youtube_usage WHERE operation=? AND at LIKE ?",
                               (operation, day+"%")).fetchone()[0]
            if count >= limit:
                raise ValueError("Local YouTube quota exhausted")
            db.execute("INSERT INTO youtube_usage(operation,at) VALUES(?,?)", (operation, now()))

def default_store():
    return Store(Path("output") / "content.sqlite3")
