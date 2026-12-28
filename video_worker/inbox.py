"""Read local editorial submissions. Never fetch arbitrary links from a brief."""
import json
from pathlib import Path
from . import app, quality
from .briefs import brief_story


def read_item(path):
    if path.is_symlink() or path.stat().st_size > 65536:
        raise ValueError("Invalid submission")
    item = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(item, dict) or item.get("sources_checked") is not True:
        raise ValueError("Editorial source check required")
    topic = item.get("topic")
    if not isinstance(topic, str) or not topic.strip() or len(topic) > 200:
        raise ValueError("Invalid topic")
    brief = brief_story(item.get("brief"))
    if "facts" in brief or len({s["source"] for s in brief["scenes"]}) < 2:
        raise ValueError("Supply a complete storyboard citing at least two sources")
    quality.script_checks(brief)
    return {"topic": topic, "category": brief["category"].strip().casefold(), "brief": brief}


def candidates(niches, rejected=None):
    folder = app.ROOT / "inbox"
    for path in sorted(folder.glob("*.json")):
        try:
            item = read_item(path)
        except (ValueError, OSError, TypeError, RecursionError):
            if rejected is not None:
                rejected.append(path.name)
            continue
        if item["category"] in niches:
            yield item
