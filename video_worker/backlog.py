"""Persistent research leads. A feed headline never becomes a production brief."""
from .queue import normalized, now
from .research import score
from difflib import SequenceMatcher
from urllib.parse import urlparse
import json
import uuid


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS research_backlog (
        id INTEGER PRIMARY KEY, title TEXT NOT NULL, normalized TEXT UNIQUE NOT NULL,
        niche TEXT NOT NULL, status TEXT NOT NULL, source_url TEXT,
        published_utc TEXT, discovered_utc TEXT NOT NULL, score INTEGER NOT NULL,
        reason TEXT NOT NULL)""")


def add_leads(store, leads, niche="news"):
    if not isinstance(niche, str) or not niche.strip() or len(niche) > 100:
        raise ValueError("Invalid niche")
    inserted = []
    with store.db() as db:
        db.execute("BEGIN IMMEDIATE")
        schema(db)
        existing = [r[0] for r in db.execute("SELECT normalized FROM research_backlog")]
        existing += [r[0] for r in db.execute("SELECT normalized FROM content")]
        for lead in leads:
            title = lead.get("title")
            url = lead.get("url")
            if not isinstance(title, str) or not title.strip() or len(title) > 200:
                continue
            if (not isinstance(url, str) or urlparse(url).scheme != "https"
                    or not urlparse(url).hostname or not lead.get("published_utc")):
                continue
            key = normalized(title)
            if not key or any(SequenceMatcher(None, key, item).ratio() >= .88 for item in existing):
                continue
            ranking = score(title, existing, "rss")
            cursor = db.execute("""INSERT INTO research_backlog
                (title,normalized,niche,status,source_url,published_utc,discovered_utc,score,reason)
                VALUES(?,?,?,'RESEARCH_REQUIRED',?,?,?,?,?)""",
                (title, key, niche.strip(), url, lead["published_utc"], now(), ranking["score"],
                 "RSS lead requires corroborated source notes"))
            inserted.append(cursor.lastrowid)
            existing.append(key)
    return inserted


def list_leads(store):
    with store.db() as db:
        schema(db)
        return [dict(row) for row in db.execute(
            "SELECT * FROM research_backlog ORDER BY score DESC, discovered_utc DESC")]


def queue_with_notes(store, lead_id, notes, audience="Global English"):
    """Queue supplied source notes once, retaining the provenance in the brief."""
    from .storyboard import validate_notes
    validate_notes(notes)
    return queue_brief(store, lead_id, notes, audience)


def queue_brief(store, lead_id, notes, audience):
    """Commit a validated draft and its originating lead in the same transaction."""
    from . import originality
    with originality.intake_lock(store), store.db() as db:
        db.execute("BEGIN IMMEDIATE")
        schema(db)
        row = db.execute("SELECT * FROM research_backlog WHERE id=?", (lead_id,)).fetchone()
        if not row or row["status"] != "RESEARCH_REQUIRED":
            raise ValueError("Lead is unavailable or already queued")
        if notes.get("category") != row["niche"]:
            raise ValueError("Source notes category must match the lead niche")
        originality.check(originality.history(store), row["title"], notes)
        for existing in db.execute("SELECT normalized FROM content"):
            if SequenceMatcher(None, row["normalized"], existing[0]).ratio() >= .88:
                raise ValueError("Duplicate or similar topic")
        ident = uuid.uuid4().hex
        stamp = now()
        db.execute("""INSERT INTO content
            (id,topic,normalized,category,audience,brief,status,created,updated)
            VALUES(?,?,?,?,?,?,'PENDING',?,?)""",
            (ident, row["title"], row["normalized"], row["niche"], audience,
             json.dumps(notes, ensure_ascii=False), stamp, stamp))
        store.event(db, ident, "PENDING", "Source notes supplied from research backlog")
        db.execute("UPDATE research_backlog SET status='QUEUED',reason=? WHERE id=?",
                   ("Source notes supplied; claims require editorial verification", lead_id))
        return ident
