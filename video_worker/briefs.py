"""Source-backed editorial scripts and validation for queued explainers."""

from copy import deepcopy
from datetime import date, timedelta
from urllib.parse import urlparse
from .milestones import EPISODES


HISTORY_TOPIC = "The 1896 Anglo-Zanzibar War and its disputed 38-minute duration"

HISTORY_SCRIPT = {
    "format": "editorial", "category": "history", "date": "27 AUG 1896",
    "title": "The 38-minute war", "character_name": "Narrator",
    "sources": [
        {"name": "Historical Association", "url": "https://www.history.org.uk/secondary/resource/7950"},
        {"name": "BBC HistoryExtra", "url": "https://www.historyextra.com/period/victorian/shortest-war-history/"},
    ],
    "scenes": [
        {"visual": "clock", "headline": "A war in 38 minutes?", "marker": "THE HOOK",
         "body": "One number became the headline.", "source": 0,
         "narration": "Can a war end in thirty-eight minutes? In Zanzibar in eighteen ninety-six, even the length of the fighting is disputed."},
        {"visual": "succession", "headline": "Who ruled Zanzibar?", "marker": "THE DISPUTE",
         "body": "A contested throne met British pressure.", "source": 0,
         "narration": "After Sultan Hamad died, Khalid bin Barghash took the throne. Britain wanted a different ruler and demanded that Khalid leave the palace."},
        {"visual": "ultimatum", "headline": "The deadline passed", "marker": "27 AUGUST 1896",
         "body": "British warships opened fire.", "source": 0,
         "narration": "On August twenty-seventh, British warships waited offshore. The ultimatum expired, and they opened fire on the palace."},
        {"visual": "harbor", "headline": "The palace fell", "marker": "THE FIGHTING",
         "body": "Accounts differ on the exact duration.", "source": 1,
         "narration": "The palace was destroyed and Khalid fled. Some accounts put the fighting at thirty-eight minutes; others say as long as forty-five."},
        {"visual": "outcome", "headline": "What the clock hides", "marker": "THE CONSEQUENCE",
         "body": "A brief war reinforced colonial power.", "source": 1,
         "narration": "Britain then backed its preferred sultan. The fighting was brief, but it left casualties and reinforced colonial control. The stopwatch is not the whole story."},
    ],
}

BERLIN_TOPIC = "How a 1989 press conference helped open the Berlin Wall"

BERLIN_SCRIPT = {
    "format": "editorial", "category": "history", "date": "9 NOV 1989",
    "title": "The night the wall opened", "character_name": "Narrator",
    "sources": [
        {"name": "German Federal Government", "url": "https://www.bundesregierung.de/breg-en/service/archive/archive/9-november-a-historically-signficant-date-411370"},
        {"name": "German Bundestag", "url": "https://www.bundestag.de/dokumente/textarchiv/1989-11-09-mauerfall-337756"},
    ],
    "scenes": [
        {"visual": "quote", "quote": "EFFECTIVE IMMEDIATELY", "headline": "Two words changed a border", "marker": "THE HOOK",
         "body": "A travel announcement raced ahead of the plan.", "source": 0,
         "narration": "When would the new travel rules begin? Immediately, an East German official said on November ninth, nineteen eighty-nine. Crowds heard a chance to cross."},
        {"visual": "timeline", "points": ["Public protests", "Travel demands", "New rules"],
         "headline": "Pressure had been building", "marker": "THE CONTEXT",
         "body": "The announcement did not happen in isolation.", "source": 0,
         "narration": "It did not happen out of nowhere. Months of protests had pushed East Germany's leaders for change and freedom to travel."},
        {"visual": "document", "headline": "A policy, then a surprise", "marker": "THE ANNOUNCEMENT",
         "body": "Border guards had not yet been briefed.", "source": 0,
         "narration": "The government had planned new travel rules. But the announcement came before border guards knew how they were supposed to respond."},
        {"visual": "compare", "left": "CLOSED", "right": "OPEN", "headline": "Crowds reached the gates", "marker": "THAT NIGHT",
         "body": "Guards eventually let people through.", "source": 1,
         "narration": "Thousands reached Berlin's checkpoints that night. Under pressure from the crowds, guards finally let people through, and families crossed the border."},
        {"visual": "stat", "value": "28 YEARS", "headline": "The wall was opening", "marker": "WHAT FOLLOWED",
         "body": "Reunification followed in 1990.", "source": 1,
         "narration": "The wall had divided Berlin for twenty-eight years. Its opening became a symbol of a larger political shift. German reunification followed in nineteen ninety."},
    ],
}


def editorial_story(topic):
    if topic in EPISODES:
        return brief_story({**EPISODES[topic], "category": "history"})
    scripts = {HISTORY_TOPIC: HISTORY_SCRIPT, BERLIN_TOPIC: BERLIN_SCRIPT}
    return deepcopy(scripts[topic]) if topic in scripts else None


def brief_story(brief):
    """A saved brief is itself the script; no model invents current events."""
    if not isinstance(brief, dict):
        raise ValueError("Editorial brief must be an object")
    script = {**deepcopy(brief), "format": "editorial", "character_name": "Narrator"}
    validate_editorial(script)
    return script


def validate_editorial(script):
    if (script.get("format") != "editorial" or not isinstance(script.get("category"), str)
            or not script["category"].strip() or len(script["category"]) > 100):
        raise ValueError("Editorial script needs a short category")
    for key in ("title", "date"):
        if not isinstance(script.get(key), str) or not script[key].strip() or len(script[key]) > 90:
            raise ValueError(f"Editorial script needs a short {key}")
    sources = script.get("sources")
    if not isinstance(sources, list) or len(sources) < 2:
        raise ValueError("Editorial brief needs at least two named source links")
    for source in sources:
        if not isinstance(source, dict) or not isinstance(source.get("name"), str) or not source["name"].strip():
            raise ValueError("Each source needs a name")
        url = source.get("url", "")
        if (not isinstance(url, str) or urlparse(url).scheme != "https" or
                not urlparse(url).hostname or urlparse(url).username is not None):
            raise ValueError("Each source needs an HTTPS URL")
    hosts = {urlparse(source["url"]).hostname.lower().removeprefix("www.") for source in sources}
    if len(hosts) < 2:
        raise ValueError("Editorial brief needs sources from two different sites")
    if script["category"].strip().casefold() == "news":
        try:
            checked = date.fromisoformat(script["as_of"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("News briefs need an as_of date in YYYY-MM-DD format") from error
        if not date.today() - timedelta(days=7) <= checked <= date.today():
            raise ValueError("News brief source check is older than seven days or in the future")
    scenes = script.get("scenes")
    if not isinstance(scenes, list) or not 4 <= len(scenes) <= 6:
        raise ValueError("Editorial script needs 4 to 6 scenes")
    for scene in scenes:
        if not isinstance(scene, dict) or scene.get("visual") not in (
                "clock", "succession", "ultimatum", "harbor", "outcome",
                "stat", "timeline", "document", "quote", "compare", "distances", "members", "orbit", "signature", "telegram", "accuracy"):
            raise ValueError("Editorial scene has an unsupported visual")
        for key, limit in (("headline", 70), ("body", 120), ("narration", 260), ("marker", 45)):
            if not isinstance(scene.get(key), str) or not scene[key].strip() or len(scene[key]) > limit:
                raise ValueError(f"Editorial scene needs a short {key}")
        index = scene.get("source")
        if type(index) is not int or not 0 <= index < len(sources):
            raise ValueError("Every editorial scene needs a valid source index")
        for key in ("value", "quote", "left", "right"):
            if key in scene and not isinstance(scene[key], str):
                raise ValueError("Visual labels must be text")
        if "points" in scene and (not isinstance(scene["points"], list) or
                any(not isinstance(label, str) for label in scene["points"])):
            raise ValueError("Timeline labels must be text")
