"""YouTube Data API OAuth and resumable uploads. Credentials stay in the OS vault."""
import base64
import hashlib
import json
import os
import secrets
import time
import urllib.parse
import urllib.request
import webbrowser
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from .queue import now
from .credentials import keyring

SERVICE = "world-in-context-youtube"
TOKEN_URL = "https://oauth2.googleapis.com/token"
IST = timezone(timedelta(hours=5, minutes=30))
SCOPE = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"

def publishing_enabled():
    return os.getenv("WORLD_IN_CONTEXT_YOUTUBE") == "1"

def publishing_disabled():
    if not publishing_enabled():
        raise RuntimeError("YouTube integration is disabled. Complete production acceptance before opting in.")

def schedule_utc(value):
    if not isinstance(value, str):
        raise ValueError("Expected an ISO timestamp")
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)
    return dt.astimezone(timezone.utc).isoformat()

def display_ist(value):
    return datetime.fromisoformat(value).astimezone(IST).isoformat()

def other_release_times(store):
    """Only the manual channel planner reads the other studio's reserved times."""
    import sqlite3
    from contextlib import closing
    from .projects import ROOT, SECOND
    first = ROOT / "output" / "content.sqlite3"
    second = SECOND / "output" / "content.sqlite3"
    other = {first: second, second: first}.get(store.path.resolve())
    if other is None or not other.is_file():
        return []
    try:
        with closing(sqlite3.connect(other.as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
            return [datetime.fromisoformat(row[0]).astimezone(IST) for row in db.execute(
                "SELECT publish_at FROM content WHERE publish_at IS NOT NULL AND status != 'CANCELLED'")]
    except (sqlite3.Error, ValueError) as error:
        raise ValueError("Could not check the channel calendar. Retry scheduling later.") from error

def release_preview(store, ident, current=None, *, immediate=False):
    """Try India lunch, India evening and a later Europe/Americas window."""
    current = (current or datetime.now(IST)).astimezone(IST)
    with store.db() as db:
        row = db.execute("SELECT * FROM content WHERE id=?", (ident,)).fetchone()
        if not row or row["status"] not in ("READY_FOR_REVIEW", "APPROVED") or row["youtube_id"] or row["upload_session"]:
            raise ValueError("Only an unuploaded review can be scheduled.")
        fingerprint = store.fingerprint(row, db)
        if immediate:
            return {"time":None, "fingerprint":fingerprint, "title":row["title"], "updated":row["updated"],
                    "release":"immediate"}
        reserved = [datetime.fromisoformat(r[0]).astimezone(IST) for r in db.execute(
            "SELECT publish_at FROM content WHERE id != ? AND publish_at IS NOT NULL AND status != 'CANCELLED'", (ident,))]
    reserved.extend(other_release_times(store))
    for day in range(len(reserved) + 3):
        for hour, minute in ((13, 0), (19, 0), (22, 30)):
            slot = (current + timedelta(days=day)).replace(hour=hour, minute=minute, second=0, microsecond=0)
            if slot < current + timedelta(hours=1):
                continue
            if any(abs(slot - other) < timedelta(hours=3) for other in reserved):
                continue
            if sum(other.date() == slot.date() for other in reserved) >= 3:
                continue
            return {"time":slot.astimezone(timezone.utc).isoformat(), "fingerprint":fingerprint,
                    "title":row["title"], "updated":row["updated"]}
    raise ValueError("No available release time.")

def approve_release(store, ident, data, *, immediate=False):
    publishing_disabled()
    if immediate and data.get("publish_now") is not True:
        raise ValueError("Confirm immediate public release.")
    if not all(data.get(k) is True for k in ("reviewed", "authorize_upload", "authorize_publication")):
        raise ValueError("Confirm review, upload and public release.")
    with upload_lock(store):
        store.recover_uploads()
        preview = release_preview(store, ident, immediate=immediate)
        if any(data.get(k) != v for k, v in preview.items()):
            raise ValueError("Video or available time changed. Reopen the confirmation.")
        store.approve(ident, expected_fingerprint=preview["fingerprint"])
        store.schedule(ident, preview["time"])
        if not immediate:
            store.authorize_schedule(ident, preview["time"])
        try:
            _upload(store, ident, True, False, immediate=immediate)
        except Exception as error:
            # A failed preflight must not leave permission for a later unattended retry.
            with store.db() as db:
                db.execute("""DELETE FROM publish_permissions WHERE content_id=? AND EXISTS
                    (SELECT 1 FROM content WHERE id=? AND status='APPROVED')""", (ident, ident))
                db.execute("""UPDATE content SET publish_at=NULL,updated=? WHERE id=?
                    AND status='APPROVED' AND publish_at=?""", (now(), ident, preview["time"]))
            if isinstance(error, OSError):
                raise RuntimeError("Could not reach YouTube or read the video. Check connectivity and the YouTube connection.") from None
            raise
        return store.get(ident)

def request(url, data=None, headers=None, method=None):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    return urllib.request.urlopen(req, timeout=120)

def credentials():
    # Store a new connection atomically so a cancelled setup preserves the old one.
    saved = keyring.get_password(SERVICE, "connection")
    if saved:
        connection = json.loads(saved)
        return connection["client"], connection["token"]
    raw = keyring.get_password(SERVICE, "client")
    token = keyring.get_password(SERVICE, "token")
    if not raw or not token:
        raise RuntimeError("Configure OAuth client and authorize YouTube first")
    return json.loads(raw), json.loads(token)

def token_exchange(fields):
    publishing_disabled()
    with request(TOKEN_URL, urllib.parse.urlencode(fields).encode(),
                 {"Content-Type": "application/x-www-form-urlencoded"}) as response:
        return json.load(response)

def access_token(*, upload_store=None):
    publishing_disabled()
    client, token = credentials()
    refreshed = token_exchange({"client_id":client["client_id"], "client_secret":client["client_secret"],
        "refresh_token":token["refresh_token"], "grant_type":"refresh_token"})
    if "refresh_token" in refreshed:
        token["refresh_token"] = refreshed["refresh_token"]
        save_connection(client, token)
    access = refreshed["access_token"]
    if upload_store is not None:
        if not token.get("channel_id"):
            raise RuntimeError("Reconnect YouTube to confirm the upload channel first.")
        channel_id, _ = channel_for_token(access, upload_store)
        if channel_id != token["channel_id"]:
            raise RuntimeError("The Google account no longer matches the confirmed YouTube channel.")
    return access

def save_connection(client, token):
    keyring.set_password(SERVICE, "connection", json.dumps({"client": client, "token": token}))


def channel_for_token(token, store=None):
    from .queue import default_store
    (store if store is not None else default_store()).youtube_reserve("channels.list")
    url = "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true&maxResults=2"
    with request(url, headers={"Authorization": "Bearer " + token}) as response:
        data = json.load(response)
    items = data.get("items", [])
    if len(items) != 1 or not items[0].get("id") or data.get("nextPageToken"):
        raise ValueError("Select a Google account with a single YouTube channel.")
    return items[0]["id"], items[0]["snippet"]["title"]


def authorize(client_file, confirm_channel=None):
    publishing_disabled()
    data = json.loads(Path(client_file).read_text(encoding="utf-8-sig"))
    client = data.get("installed") if isinstance(data, dict) else None
    if not isinstance(client, dict) or not all(isinstance(client.get(k), str) and client[k].strip()
                                               for k in ("client_id", "client_secret")):
        raise ValueError("Choose a Google OAuth Desktop app client file.")
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode()
    result = {}
    class Callback(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            query = urllib.parse.parse_qs(parsed.query)
            if parsed.path != "/" or query.get("state") != [state]:
                self.send_response(400)
            elif query.get("error"):
                result["denied"] = True
                self.send_response(403)
            elif query.get("code"):
                result["code"] = query["code"][0]
                self.send_response(200)
            else:
                self.send_response(400)
            self.end_headers()
            self.wfile.write(b"Return to the local channel setup window.")
        def log_message(self, *args):
            pass
    server = HTTPServer(("127.0.0.1", 0), Callback)
    redirect = "http://127.0.0.1:" + str(server.server_port) + "/"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id":client["client_id"], "redirect_uri":redirect, "response_type":"code",
        "scope":SCOPE, "access_type":"offline", "prompt":"consent", "state":state,
        "code_challenge":challenge, "code_challenge_method":"S256"})
    try:
        if not webbrowser.open(url):
            raise RuntimeError("Could not open a browser for Google sign-in")
        deadline = time.monotonic() + 180
        while not result and time.monotonic() < deadline:
            server.timeout = max(.1, deadline - time.monotonic())
            server.handle_request()
    finally:
        server.server_close()
    if "code" not in result:
        raise RuntimeError("OAuth authorization did not complete")
    token = token_exchange({"client_id":client["client_id"], "client_secret":client["client_secret"],
        "code":result["code"], "redirect_uri":redirect, "grant_type":"authorization_code",
        "code_verifier":verifier})
    if not token.get("refresh_token") or not token.get("access_token"):
        raise RuntimeError("OAuth did not return the required tokens")
    if "scope" in token and not set(SCOPE.split()).issubset(token["scope"].split()):
        raise RuntimeError("Google did not grant all requested YouTube permissions")
    channel_id, title = channel_for_token(token["access_token"])
    if confirm_channel and not confirm_channel(title, channel_id):
        return False
    save_connection({k:client[k] for k in ("client_id","client_secret")},
                    {"refresh_token":token["refresh_token"], "channel_id":channel_id})
    return True

@contextmanager
def upload_lock(store):
    from .production import exclusive
    from .projects import machine_lock
    path = store.path.with_suffix(".youtube.lock")
    with exclusive(machine_lock(path.parent, path.name)):
        yield

def recover_interrupted_uploads(store):
    try:
        with upload_lock(store):
            store.recover_uploads()
    except OSError:
        # Production can proceed while another process holds the upload lock.
        return

def upload(store, ident, authorize_upload=False, private_test=True):
    publishing_disabled()
    with upload_lock(store):
        store.recover_uploads()
        return _upload(store, ident, authorize_upload, private_test)

def _upload(store, ident, authorize_upload, private_test, *, immediate=False):
    if type(private_test) is not bool:
        raise ValueError("private_test must be a boolean")
    row = store.get(ident)
    if authorize_upload is not True or row["status"] != "APPROVED" or not row["approved"] or row["youtube_id"]:
        raise ValueError("Upload requires an approved video and explicit authorization")
    if row["upload_session"]:
        raise ValueError("Existing upload session requires reconciliation before another upload")
    from .quality import validate
    scheduled = not private_test and not immediate
    if scheduled and (not row["publish_at"] or datetime.fromisoformat(row["publish_at"]) <= datetime.now(timezone.utc)):
        raise ValueError("A future approved publishing time is required")
    if scheduled:
        with store.db() as db:
            permission = db.execute("SELECT mode FROM publish_permissions WHERE content_id=?", (ident,)).fetchone()
        if not permission or permission[0] != "scheduled":
            raise ValueError("Explicit publication authorization required")
    script = reviewed_script(store, row, scheduled=scheduled, immediate=immediate)
    validate(row["video_path"], script)
    token = access_token(upload_store=store)
    store.youtube_reserve("videos.insert")
    metadata = {"snippet":{"title":row["title"], "description":row["description"] or "",
        "tags":(row["hashtags"] or "").replace("#","").split(), "categoryId":"27"},
        "status":{"privacyStatus":"public" if immediate else "private", "selfDeclaredMadeForKids":False}}
    if scheduled:
        metadata["status"]["publishAt"] = row["publish_at"]
    store.begin_upload(ident, private_test, row["publish_at"], immediate=immediate)
    file = Path(row["video_path"])
    try:
        with request("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
            json.dumps(metadata).encode(), {"Authorization":"Bearer "+token, "Content-Type":"application/json",
            "X-Upload-Content-Type":"video/mp4","X-Upload-Content-Length":str(file.stat().st_size)}) as response:
            session = response.headers["Location"]
            if not session:
                raise RuntimeError("No resumable session returned")
        # Persist session before sending bytes. Never initiate a second upload after an uncertain result.
        with store.db() as db:
            db.execute("UPDATE content SET upload_session=? WHERE id=?", (session, ident))
        result = send_chunks(session, file, token)
        video_id = result["id"]
        state, warning = release_status(result, None if private_test else row["publish_at"], immediate=immediate)
        store.transition(ident, state, youtube_id=video_id, error=warning)
        return video_id
    except Exception:
        store.transition(ident, "FAILED", error="Upload interrupted. Reconcile saved session before retrying.")
        raise RuntimeError("Upload failed or uncertain. Check for a saved session.") from None

def reviewed_script(store, row, scheduled=False, *, immediate=False):
    store.verify_review(row["id"])
    script = json.loads(Path(row["script_path"]).read_text(encoding="utf-8"))
    if script.get("format") == "editorial":
        from .briefs import validate_editorial
        validate_editorial(script)
        if (scheduled or immediate) and script["category"].strip().casefold() == "news":
            from datetime import date
            release = datetime.now(IST).date() if immediate else datetime.fromisoformat(row["publish_at"]).astimezone(IST).date()
            if release > date.fromisoformat(script["as_of"]) + timedelta(days=7):
                raise ValueError("News source check would be stale at publication")
    return script

def release_status(result, expected, *, immediate=False):
    if immediate:
        if (result.get("status") or {}).get("privacyStatus") == "public":
            return "PUBLISHED", None
        return "UPLOAD_UNVERIFIED", "Uploaded, but YouTube did not confirm public visibility. Check YouTube Studio before retrying."
    if not expected:
        return "PRIVATE_UPLOADED", None
    status = result.get("status") or {}
    try:
        if status.get("privacyStatus") == "private" and schedule_utc(status.get("publishAt")) == schedule_utc(expected):
            return "SCHEDULED", None
    except ValueError:
        pass
    return "UPLOAD_UNVERIFIED", "Uploaded, but YouTube did not confirm the requested release. Check visibility and time in YouTube Studio before taking further action."

def send_chunks(session, file, token, offset=0):
    size = file.stat().st_size
    with file.open("rb") as stream:
        stream.seek(offset)
        while offset < size:
            chunk = stream.read(min(8 * 1024 * 1024, size-offset))
            end = offset + len(chunk) - 1
            req = urllib.request.Request(session, data=chunk, method="PUT", headers={
                "Authorization":"Bearer "+token, "Content-Type":"video/mp4",
                "Content-Length":str(len(chunk)), "Content-Range":f"bytes {offset}-{end}/{size}"})
            try:
                response = urllib.request.urlopen(req, timeout=120)
            except urllib.error.HTTPError as error:
                if error.code != 308:
                    raise
                response = error
            with response:
                if response.status in (200, 201):
                    return json.load(response)
                if response.status != 308:
                    raise RuntimeError("Unexpected upload response")
                acknowledged = response.headers.get("Range", "")
                next_offset = int(acknowledged.rsplit("-", 1)[-1])+1 if acknowledged else 0
                if next_offset <= offset or next_offset > size:
                    raise RuntimeError("Upload made no progress")
                offset = next_offset
                stream.seek(offset)
    raise RuntimeError("Upload completion was not confirmed")

def reconcile(store, ident, authorize_resume=False):
    publishing_disabled()
    with upload_lock(store):
        store.recover_uploads()
        return _reconcile(store, ident, authorize_resume)

def _reconcile(store, ident, authorize_resume):
    row = store.get(ident)
    if not row["upload_session"] or row["youtube_id"]:
        raise ValueError("No unresolved upload session")
    token = access_token(upload_store=store)
    file = Path(row["video_path"])
    req = urllib.request.Request(row["upload_session"], data=b"", method="PUT", headers={
        "Authorization":"Bearer "+token, "Content-Length":"0",
        "Content-Range":f"bytes */{file.stat().st_size}"})
    try:
        response = urllib.request.urlopen(req, timeout=120)
    except urllib.error.HTTPError as error:
        if error.code != 308:
            raise RuntimeError("Session unavailable. Check YouTube before creating another upload.") from error
        response = error
    with response:
        if response.status in (200, 201):
            result = json.load(response)
        elif response.status == 308:
            received = response.headers.get("Range", "")
            offset = int(received.rsplit("-",1)[-1])+1 if received else 0
            if authorize_resume is not True:
                return {"received_bytes":offset, "complete":False}
            with store.db() as db:
                intent = db.execute("SELECT mode FROM publish_permissions WHERE content_id=?", (ident,)).fetchone()
            if not intent or not row["approved"] or row["status"] != "FAILED":
                raise ValueError("No active approval for this upload")
            if intent[0] == "scheduled" and (not row["publish_at"] or
                    datetime.fromisoformat(row["publish_at"]) <= datetime.now(timezone.utc)):
                raise ValueError("Scheduled time has passed. Inspect the existing session in YouTube.")
            reviewed_script(store, row, scheduled=intent[0] == "scheduled", immediate=intent[0] == "immediate")
            result = send_chunks(row["upload_session"], file, token, offset)
        else:
            raise RuntimeError("Unexpected session response")
    # Preserve the original privacy intent across interrupted uploads.
    with store.db() as db:
        permission = db.execute("SELECT mode FROM publish_permissions WHERE content_id=?", (ident,)).fetchone()
        video_id = result["id"]
        status, warning = release_status(result, row["publish_at"] if permission and permission[0] == "scheduled" else None,
                                         immediate=bool(permission and permission[0] == "immediate"))
        db.execute("UPDATE content SET youtube_id=?,status=?,updated=?,error=? WHERE id=?",
                   (video_id, status, now(), warning, ident))
        store.event(db, ident, "UPLOAD_RECONCILED")
    return {"youtube_id":video_id, "complete":True}

def statistics(store):
    publishing_disabled()
    ids = [r["youtube_id"] for r in store.list() if r["youtube_id"]]
    if not ids:
        return []
    token = access_token()
    results = []
    for i in range(0, len(ids), 50):
        store.youtube_reserve("videos.list", 100)
        query = urllib.parse.urlencode({"part":"statistics,status", "id":",".join(ids[i:i+50])})
        with request("https://www.googleapis.com/youtube/v3/videos?"+query,
                     headers={"Authorization":"Bearer "+token}) as response:
            results.extend(json.load(response).get("items", []))
    return results
