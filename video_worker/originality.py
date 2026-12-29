"""Local story comparisons for the two production queues. No model calls."""
from contextlib import closing, nullcontext
from difflib import SequenceMatcher
import json
import re
import sqlite3
import unicodedata
from urllib.parse import parse_qsl, urlsplit

from . import projects
from .briefs import editorial_story


class DuplicateStory(ValueError):
    pass


def paths(store):
    queues = [base / "output" / "content.sqlite3" for base in (projects.ROOT, projects.SECOND)]
    # Standalone fixtures, demos and acceptance stores never consult live queues.
    return queues if store.path.resolve() in queues else []


def intake_lock(store):
    if not paths(store):
        return nullcontext()
    from .production import exclusive
    return exclusive(projects.ROOT / "output" / "intake.lock", wait=True)


STOP = set("""the and that this from how what when where why who with for into after before
over under about behind through was were has had have are did does can will could would should
not its their they our your his her but out more than new says said say just first last ever
world history historic story explained real really happened became changed news today
made makes make years year day time inside back look only one two three""".split())

FORMS = {"sms": "text", "messages": "message", "texts": "text", "elections": "election",
         "elected": "election", "elects": "election", "votes": "vote", "voted": "vote",
         "protests": "protest", "protesters": "protest", "falls": "fall", "fell": "fall",
         "landing": "land", "landed": "land", "lunar": "moon", "minutes": "minute",
         "flew": "fly", "flying": "fly", "flight": "fly", "flights": "fly",
         "learned": "learn", "lessons": "learn", "opens": "open", "opened": "open",
         "opening": "open", "wins": "win", "won": "win", "attacks": "attack",
         "attacked": "attack", "strikes": "strike", "struck": "strike"}


def tokens(text):
    folded = unicodedata.normalize("NFKD", text.casefold())
    return re.findall(r"[^\W_]+", "".join(c for c in folded if not unicodedata.combining(c)))


def terms(words):
    return {FORMS.get(w, w) for w in words if (len(w) >= 3 or w.isdigit()) and w not in STOP}


def source_key(url):
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().removeprefix("www.")
    if host == "bbc.co.uk":
        host = "bbc.com"
    path = parts.path.rstrip("/")
    query = tuple(sorted((k, v) for k, v in parse_qsl(parts.query)
                         if not k.lower().startswith("utm_") and k.lower() not in
                         {"fbclid", "gclid", "ref", "source", "trk", "cmpid"}))
    return (host, path, query) if host and (path or query) else None


class Story:
    def __init__(self, topic, brief=None, title=None):
        brief = brief or editorial_story(topic) or {}
        self.titles = []
        for label in {topic, title, brief.get("title")} - {None, ""}:
            words = tokens(label)
            self.titles.append((" ".join(words), terms(words)))
        self.sources = {source_key(s["url"]) for s in brief.get("sources", [])} - {None}
        self.extracts = set(brief.get("source_comparison", {}).get("extract_sha256", []))
        lines = [s["narration"] for s in brief.get("scenes", [])]
        lines += [fact["text"] for fact in brief.get("facts", [])]
        words = tokens(" ".join(lines))
        self.vocabulary = terms(words)
        self.phrases = set(zip(words, words[1:], words[2:], words[3:]))

    def matches(self, other):
        if self.extracts & other.extracts or len(self.sources & other.sources) >= 2:
            return True
        for text, a in self.titles:
            for label, b in other.titles:
                if text and (text == label or SequenceMatcher(None, text, label).ratio() >= .88):
                    return True
                shared = len(a & b)
                if shared >= 2 and (shared * 3 >= 2 * min(len(a), len(b))
                                    or shared >= .5 * len(a | b)):
                    return True
                if shared and self.sources & other.sources:
                    return True
        common = len(self.phrases & other.phrases)
        if common >= 5 and common >= .25 * min(len(self.phrases), len(other.phrases)):
            return True
        shared = len(self.vocabulary & other.vocabulary)
        return shared >= 10 and shared >= .62 * min(len(self.vocabulary), len(other.vocabulary))


def history(store, *, current=None):
    """Read only story fields. An earlier pending item wins a tie on import."""
    result = []
    for path in paths(store):
        if not path.exists():
            continue
        try:
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=3)) as db:
                for ident, created, status, topic, title, brief in db.execute(
                        "SELECT id,created,status,topic,title,brief FROM content WHERE status != 'CANCELLED'"):
                    if current and (ident == current[1] or
                                    (status == "PENDING" and (created, ident) > current)):
                        continue
                    data = json.loads(brief) if brief else None
                    script = path.parent / ident / "script.json"
                    if (not data or "facts" in data) and re.fullmatch("[0-9a-f]{32}", ident) and script.is_file():
                        data = json.loads(script.read_text(encoding="utf-8"))
                    result.append(Story(topic, data, title))
        except (sqlite3.Error, OSError, ValueError, KeyError, TypeError) as error:
            raise RuntimeError("Story history unavailable. Retry after checking the local queues.") from error
    return result


def check(existing, topic, brief=None):
    if existing:
        candidate = Story(topic, brief)
        if any(candidate.matches(previous) for previous in existing):
            raise DuplicateStory("Duplicate or similar story already in a project. Choose a different topic.")


def fresh_leads(existing, leads):
    """Allow the news matcher to select another pair before spending any text calls."""
    for lead in leads:
        candidate = Story(lead["title"])
        source = source_key(lead["url"])
        if not any(source in old.sources or candidate.matches(old) for old in existing):
            yield lead


def check_articles(existing, pair, texts):
    """Catch a syndicated extract or a rewritten headline before the first text call."""
    from hashlib import sha256
    if existing:
        check(existing, pair[0]["title"], {
            "title": pair[1]["title"], "sources": pair,
            "source_comparison": {"extract_sha256": [sha256(t.encode()).hexdigest() for t in texts]},
            "facts": [{"text": text} for text in texts],
        })
