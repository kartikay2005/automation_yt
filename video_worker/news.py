"""Discover global news leads from a free RSS feed; never auto-publish a lead."""

import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import Request, urlopen


BBC_WORLD = "https://feeds.bbci.co.uk/news/world/rss.xml"
AL_JAZEERA = "https://www.aljazeera.com/xml/rss/all.xml"


def discover(feed=BBC_WORLD, limit=12):
    request = Request(feed, headers={"User-Agent": "StickmanVideoStudio/1.0 (news lead reader)"})
    with urlopen(request, timeout=15) as response:
        body = response.read(1_000_001)
    if len(body) > 1_000_000:
        raise ValueError("News feed is too large")
    root = ET.fromstring(body)
    leads = []
    for item in root.findall("./channel/item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        published = (item.findtext("pubDate") or "").strip()
        if not title or not link.startswith("https://"):
            continue
        try:
            date = parsedate_to_datetime(published).astimezone(timezone.utc).isoformat()
        except (TypeError, ValueError):
            continue
        leads.append({"title": title, "published_utc": date, "url": link,
                      "source": "Al Jazeera" if feed == AL_JAZEERA else "BBC World"})
        if len(leads) >= limit:
            break
    return {"discovered_utc": datetime.now(timezone.utc).isoformat(), "leads": leads}


def main():
    destination = Path("news_candidates.json")
    data = discover()
    destination.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(data['leads'])} news leads to {destination.resolve()}")


if __name__ == "__main__":
    main()
