"""Run the signed-in draft cycle once per UTC budget day."""
import json
import os

from pathlib import Path
from .queue import default_store, now

STAGES = ("Research", "Generate", "Report")


def finished(folder, mode, day):
    path = folder / f"scheduled-{mode}.json"
    if not path.is_file():
        return False
    return json.loads(path.read_text(encoding="utf-8-sig")).get("cycle_utc") == day


def cycle(store, folder):
    from . import planning, production, workflow
    folder.mkdir(parents=True, exist_ok=True)
    with production.exclusive(folder / "daily.lock"):
        day = now()[:10]
        for mode in STAGES:
            path = folder / f"scheduled-{mode}.json"
            if finished(folder, mode, day):
                continue
            prefs = planning.settings(store)
            if prefs["paused"] or prefs["mode"] == "manual" or now()[:10] != day:
                return
            if mode == "Research" and not planning.remaining(store, prefs["daily_videos"]):
                result = {"status": "daily_limit"}
            else:
                result = workflow.run(mode)
            if result["status"] in ("paused", "manual"):
                return
            temp = path.with_suffix(".tmp")
            temp.write_text(json.dumps(dict(result, mode=mode, cycle_utc=day, finished_utc=now())),
                            encoding="utf-8")
            temp.replace(path)


def main():
    # Most 15-minute checks have no work. Skip credential, media and RPA imports.
    folder = Path(os.getenv("VIDEO_OUTPUT_DIR", "output")).resolve() / "rpa"
    day = now()[:10]
    if all(finished(folder, mode, day) for mode in STAGES):
        return
    from . import app
    os.environ["WORLD_IN_CONTEXT_AUTO_NEWS"] = "1"
    os.environ["VOICE_PROVIDER"] = "gemini"
    os.environ["GEMINI_TTS_VOICE"] = app.CHANNEL_VOICE
    os.environ["VOICE_FALLBACK_PROVIDER"] = ""
    from . import free_text, planning, production
    prefs = planning.settings(default_store())
    if not prefs["paused"] and prefs["mode"] == "autonomous" and not finished(folder, "Research", day):
        with production.exclusive(folder / "provider-check.lock"):
            free_text.check_all(pending_only=True)
    cycle(default_store(), app.ROOT / "rpa")


if __name__ == "__main__":
    main()
