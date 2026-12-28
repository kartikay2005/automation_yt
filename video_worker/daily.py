"""Run the signed-in draft cycle once per UTC budget day."""
import json
import os

from . import app, planning, production, workflow
from .queue import default_store, now


def cycle(store, folder):
    folder.mkdir(parents=True, exist_ok=True)
    with production.exclusive(folder / "daily.lock"):
        day = now()[:10]
        for mode in ("Research", "Generate", "Report"):
            path = folder / f"scheduled-{mode}.json"
            if path.is_file():
                previous = json.loads(path.read_text(encoding="utf-8-sig"))
                if previous.get("cycle_utc") == day:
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


if __name__ == "__main__":
    os.environ["WORLD_IN_CONTEXT_AUTO_NEWS"] = "1"
    os.environ["VOICE_PROVIDER"] = "gemini"
    os.environ["GEMINI_TTS_VOICE"] = app.CHANNEL_VOICE
    os.environ["VOICE_FALLBACK_PROVIDER"] = ""
    cycle(default_store(), app.ROOT / "rpa")
