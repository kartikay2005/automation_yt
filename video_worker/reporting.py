"""Refresh scheduled publication status and collect channel video statistics."""
import json
import urllib.parse
from pathlib import Path
from .queue import default_store
from . import youtube

def report():
    store = default_store()
    videos = youtube.statistics(store)
    for video in videos:
        if video.get("status",{}).get("privacyStatus") == "public":
            for row in store.list():
                if row["youtube_id"] == video["id"] and row["status"] in ("SCHEDULED", "PRIVATE_UPLOADED"):
                    store.transition(row["id"], "PUBLISHED")
    path = Path("output/channel_report.json")
    from .queue import now
    path.write_text(json.dumps({"checked_at":now(), "videos":videos}, indent=2), encoding="utf-8")
    return videos

if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
