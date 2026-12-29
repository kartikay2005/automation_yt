"""Synchronous bot entry point. Only aggregate results leave the worker."""
import argparse
import json
import os
import sys

from . import app, backlog, news, planning, production, research, sources
from .queue import default_store, now
from .summary import daily_summary


def discover(store):
    from .projects import is_second, owns_article
    prefs = planning.settings(store)
    if prefs["paused"] or "news" not in prefs["niches"]:
        return {"status": "paused" if prefs["paused"] else "news_disabled"}
    if is_second() and prefs["mode"] == "autonomous":
        research.refill(production.config()["backlog"], store)
        if any(row["status"] == "PENDING" for row in store.list()):
            return {"status": "research_required", "reason": "pending_production", "discovered": 0}
    leads = [lead for lead in news.discover(limit=30)["leads"] if owns_article(lead["url"])]
    added = backlog.add_leads(store, leads)
    if (prefs["mode"] == "autonomous" and os.getenv("WORLD_IN_CONTEXT_AUTO_NEWS") == "1"
            and os.getenv("VOICE_PROVIDER", "").lower() != "windows"):
        # Both Gemini models share one ledger. Finish queued work before
        # reserving two requests for another draft. RSS discovery still runs.
        if any(row["status"] == "PENDING" for row in store.list()):
            return {"status": "research_required", "reason": "pending_production", "discovered": len(added)}
        from .crosscheck import prepare
        from .projects import machine_lock
        with production.exclusive(machine_lock(app.ROOT, "research.lock")):
            result = prepare(store, leads)
        return {**result, "discovered": len(added)}
    count = 0
    if os.environ.get("WIKIMEDIA_USER_AGENT"):
        # Bound automatic public searches. Failed lookups leave the stored lead intact.
        for lead in backlog.list_leads(store):
            if lead["id"] in added:
                count = len(sources.collect(store, lead["id"]))
                break
    return {"status": "research_required", "discovered": len(added), "candidates": count}


def narration_deferred(store, cfg):
    """Avoid claiming a script when shared text usage leaves no TTS capacity."""
    app.require_kore()
    model = os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-lite-tts")
    limits = cfg["providers"]["gemini"][model]
    pending = next((r for r in store.list() if r["status"] == "PENDING"), None)
    if not pending or (app.ROOT / pending["id"] / "narration.wav").is_file():
        return False
    scenes = json.loads(pending["brief"] or "{}").get("scenes") or []
    chars = len(" ".join(s["narration"] for s in scenes))
    usage = [r for r in store.usage() if r["provider"] == "gemini"]
    stamp = now()
    for period, prefix in (("day", stamp[:10]), ("month", stamp[:7])):
        rows = [r for r in usage if r["day"].startswith(prefix)]
        if (sum(r["requests"] for r in rows) >= limits[period+"_requests"]
                or sum(r["characters"] for r in rows) + max(chars, 1) > limits[period+"_characters"]):
            return True
    return False


def generate(store):
    with production.exclusive():
        prefs = planning.settings(store)
        if prefs["paused"] or prefs["mode"] == "manual":
            return {"status": "paused" if prefs["paused"] else "manual"}
        cfg = production.config()
        limit = min(3, prefs["daily_videos"], cfg["daily_videos"])
        store.recover()
        remaining = planning.remaining(store, limit)
        if not remaining:
            return {"status": "daily_limit", "ready": 0}
        rejected = []
        added = research.refill(cfg["backlog"], store, rejected)
        result = {"status": "empty", "added": len(added), "ready": 0,
                  "invalid_submissions": len(rejected), "cancelled": 0}
        for _ in range(remaining):
            if planning.settings(store)["mode"] == "manual":
                result["status"] = "manual"
                break
            if narration_deferred(store, cfg):
                result.update(status="pending", reason="narration_budget")
                break
            row = production.process_locked(store)
            if row is None:
                if planning.settings(store)["paused"]:
                    result["status"] = "paused"
                elif not result["ready"] and any(r["status"] == "PENDING" for r in store.list()):
                    result["status"] = "pending"
                break
            if row["status"] == "READY_FOR_REVIEW":
                result["ready"] += 1
                result["status"] = "review_required"
            elif row["status"] == "CANCELLED":
                result["cancelled"] += 1
                result["status"] = "cancelled"
                break
            else:
                result["status"] = row["status"].lower()
                break
        return result


def run(mode):
    if mode == "Generate":
        return generate(default_store())
    if mode == "Research":
        return discover(default_store())
    if mode == "Report":
        return {"status": "reported", **daily_summary(default_store(), app.ROOT)}
    if mode == "Maintain":
        from .maintenance import maintain
        return {"status": "inspected", "partials": len(maintain()["candidates"])}
    if mode == "Publish":
        from .publishing import publish_authorized
        items = publish_authorized()
        errors = sum("error" in item for item in items)
        return {"status": "failed" if errors else "complete",
                "scheduled": len(items) - errors, "failed": errors}
    raise ValueError("Unknown mode")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["Generate", "Research", "Report", "Maintain", "Publish"])
    mode = parser.parse_args().mode
    try:
        result = run(mode)
    except Exception as exc:
        # Do not forward secrets, private paths, URLs or provider payloads to bot logs.
        result = {"status": "failed", "error_type": type(exc).__name__}
    print(json.dumps({"mode": mode, **result}))
    return int(result["status"] in ("failed", "quota_exhausted"))


if __name__ == "__main__":
    sys.exit(main())
