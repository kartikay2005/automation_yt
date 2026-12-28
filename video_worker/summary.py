"""Local aggregate production summary."""
from datetime import datetime, timezone
from pathlib import Path


def daily_summary(store, output_root):
    day = datetime.now(timezone.utc).date().isoformat()
    with store.db() as db:
        counts = {row["event"]: row["total"] for row in db.execute(
            "SELECT event, count(*) total FROM events WHERE at LIKE ? GROUP BY event", (day + "%",))}
        states = {row["status"]: row["total"] for row in db.execute(
            "SELECT status, count(*) total FROM content GROUP BY status")}
        usage = [dict(row) for row in db.execute(
            """SELECT provider,model,count(*) requests,coalesce(sum(characters),0) characters
               FROM usage WHERE at LIKE ? GROUP BY provider,model""", (day + "%",))]
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_backlog'").fetchone()
        discovered = db.execute("SELECT count(*) FROM research_backlog WHERE discovered_utc LIKE ?",
                                (day + "%",)).fetchone()[0] if exists else 0
    root = Path(output_root)
    total = 0
    if root.is_dir():
        for path in root.rglob("*"):
            try:
                if path.is_file() and not path.is_symlink():
                    total += path.stat().st_size
            except OSError:
                continue
    return {"date_utc": day, "topics_discovered": discovered,
            "videos_ready_today": counts.get("READY_FOR_REVIEW", 0),
            "claims_today": counts.get("GENERATING", 0),
            "pending": states.get("PENDING", 0),
            "quota_exhausted": states.get("QUOTA_EXHAUSTED", 0),
            "failures_today": counts.get("FAILED", 0),
            "awaiting_review": states.get("READY_FOR_REVIEW", 0),
            "failed_jobs": states.get("FAILED", 0),
            "usage": usage, "output_bytes": total}
