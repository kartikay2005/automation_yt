"""Rank public leads and curated topics for editorial review."""
from difflib import SequenceMatcher
from .briefs import HISTORY_TOPIC, BERLIN_TOPIC
from .milestones import EPISODES
from .queue import normalized, default_store
from .news import discover
from .projects import is_second

def score(title, existing, source="curated"):
    key = normalized(title)
    similarity = max((SequenceMatcher(None, key, normalized(t)).ratio() for t in existing), default=0)
    relevance = 30 if any(w in key for w in ("history","war","wall","election","parliament","government","un ","president","policy")) else 16
    originality = round(25 * (1-similarity))
    interest = 20 if any(c.isdigit() for c in title) or "?" in title else 13
    education = 20 if source == "curated" else 14
    return {"score": relevance+originality+interest+education, "similarity": round(similarity, 3),
            "relevance": relevance, "originality": originality, "interest": interest, "education": education}

def research(include_news=False, store=None):
    rows = (store or default_store()).list()
    existing = [r["topic"] for r in rows]
    topics = () if is_second() else (HISTORY_TOPIC, BERLIN_TOPIC, *EPISODES)
    leads = [{"title": t, "source": "curated"} for t in topics]
    if include_news:
        leads.extend(discover()["leads"])
    result = []
    for lead in leads:
        ranking = score(lead["title"], existing, lead["source"])
        if ranking["similarity"] < .88:
            result.append({**lead, **ranking})
    return sorted(result, key=lambda r: r["score"], reverse=True)

def refill(limit=10, store=None, rejected=None):
    """Queue sourced briefs from the editorial inbox and curated episodes."""
    store = store or default_store()
    from .planning import settings
    preferences = settings(store)
    if preferences["paused"] or preferences["mode"] != "autonomous":
        return []
    active = sum(r["status"] == "PENDING" for r in store.list())
    added = []
    from .inbox import candidates
    for item in candidates(preferences["niches"], rejected):
        if active >= limit:
            return added
        try:
            added.append(store.add(**item))
            active += 1
        except ValueError:
            continue
    if is_second() and "history" in preferences["niches"]:
        from project2.stories import STORIES
        from .briefs import brief_story
        for story in STORIES:
            if active >= limit:
                break
            brief = brief_story(dict(story, category="history"))
            try:
                added.append(store.add(story["title"], "history", brief=brief))
                active += 1
            except ValueError:
                continue
    for lead in research(store=store):
        if active >= limit:
            break
        if lead["source"] == "curated" and "history" in preferences["niches"]:
            try:
                added.append(store.add(lead["title"], "history"))
                active += 1
            except ValueError:
                continue
    return added
