"""Persistent production settings and a forecast for queued stories."""
import json
from datetime import datetime, timedelta, timezone

DEFAULTS = {"mode": "autonomous", "niches": ["history", "news"], "daily_videos": 3,
            "paused": False}


def settings(store):
    with store.db() as db:
        db.execute("CREATE TABLE IF NOT EXISTS production_settings (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL)")
        row = db.execute("SELECT value FROM production_settings WHERE id=1").fetchone()
    return json.loads(row[0]) if row else dict(DEFAULTS)


def update_settings(store, updates):
    if not isinstance(updates, dict) or set(updates) - set(DEFAULTS):
        raise ValueError("Invalid production settings")
    with store.db() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS production_settings (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL)")
        row = db.execute("SELECT value FROM production_settings WHERE id=1").fetchone()
        current = json.loads(row[0]) if row else dict(DEFAULTS)
        current.update(updates)
        if current["mode"] not in ("manual", "assisted", "autonomous"):
            raise ValueError("Invalid production mode")
        if type(current["daily_videos"]) is not int or not 1 <= current["daily_videos"] <= 3:
            raise ValueError("Daily limit must be between 1 and 3")
        if type(current["paused"]) is not bool:
            raise ValueError("Paused must be a boolean")
        niches = current["niches"]
        if (not isinstance(niches, list) or not niches or
                any(not isinstance(n, str) or not n.strip() or len(n) > 100 for n in niches)):
            raise ValueError("At least one valid niche is required")
        current["niches"] = list(dict.fromkeys(n.strip().casefold() for n in niches))
        db.execute("INSERT OR REPLACE INTO production_settings (id,value) VALUES(1,?)", (json.dumps(current),))
    return current


def remaining(store, limit):
    with store.db() as db:
        used = db.execute("SELECT COUNT(*) FROM events WHERE event='GENERATING' AND at>=?",
                          (datetime.now(timezone.utc).date().isoformat(),)).fetchone()[0]
    return max(0, limit - used)


def forecast(store, days=7):
    from .production import config as limits
    config = settings(store)
    if config["paused"]:
        return []
    limit = min(config["daily_videos"], limits()["daily_videos"])
    used = limit - remaining(store, limit)
    pending = [row for row in store.list() if row["status"] == "PENDING"]
    start = datetime.now(timezone.utc).date()
    return [{"date": (start + timedelta(days=(used + i) // limit)).isoformat(),
             "id": row["id"], "topic": row["topic"], "category": row["category"],
             "reason": "Existing queued job in creation order"}
            for i, row in enumerate(pending[:max(0, days * limit - used)])]
