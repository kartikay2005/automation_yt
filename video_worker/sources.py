"""Collect source candidates from the public MediaWiki search API."""
import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .queue import now

ENDPOINT = "https://en.wikipedia.org/w/api.php"


def collect(store, lead_id):
    from .backlog import schema
    with store.db() as db:
        schema(db)
        row = db.execute("SELECT title,status FROM research_backlog WHERE id=?", (lead_id,)).fetchone()
    if not row or row["status"] != "RESEARCH_REQUIRED":
        raise ValueError("Research lead is unavailable")
    contact = os.environ.get("WIKIMEDIA_USER_AGENT", "").strip()
    if not contact or "\n" in contact or "\r" in contact:
        raise ValueError("Set WIKIMEDIA_USER_AGENT to an identifying user agent with contact information")
    parameters = {"action": "query", "format": "json", "generator": "search",
                  "gsrsearch": row["title"], "gsrlimit": "5", "prop": "info",
                  "inprop": "url"}
    request = Request(ENDPOINT + "?" + urlencode(parameters), headers={"User-Agent": contact})
    with urlopen(request, timeout=15) as response:
        body = response.read(1000001)
    if len(body) > 1000000:
        raise ValueError("Source response is too large")
    payload = json.loads(body)
    if "error" in payload:
        raise ValueError("Source search was rejected")
    pages = payload.get("query", {}).get("pages", {})
    candidates = []
    if not isinstance(pages, dict):
        raise ValueError("Invalid source search response")
    for page in pages.values():
        title, url = page.get("title"), page.get("fullurl")
        if isinstance(title, str) and isinstance(url, str) and url.startswith("https://en.wikipedia.org/wiki/"):
            candidates.append((title, url))
    with store.db() as db:
        db.execute("BEGIN IMMEDIATE")
        current = db.execute("SELECT status FROM research_backlog WHERE id=?", (lead_id,)).fetchone()
        if not current or current["status"] != "RESEARCH_REQUIRED":
            raise ValueError("Research lead is unavailable")
        db.execute("""CREATE TABLE IF NOT EXISTS source_candidates (
            lead_id INTEGER NOT NULL, url TEXT NOT NULL, title TEXT NOT NULL,
            discovered_utc TEXT NOT NULL, PRIMARY KEY (lead_id, url))""")
        for title, url in candidates:
            db.execute("INSERT OR REPLACE INTO source_candidates VALUES(?,?,?,?)", (lead_id, url, title, now()))
    return list_candidates(store, lead_id)


def list_candidates(store, lead_id):
    with store.db() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS source_candidates (
            lead_id INTEGER NOT NULL, url TEXT NOT NULL, title TEXT NOT NULL,
            discovered_utc TEXT NOT NULL, PRIMARY KEY (lead_id, url))""")
        return [dict(row) for row in db.execute(
            "SELECT title,url,discovered_utc FROM source_candidates WHERE lead_id=? ORDER BY title", (lead_id,))]
