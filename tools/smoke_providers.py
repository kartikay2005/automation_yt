"""Exactly one small Gemini request and one small Groq speech request; no retries."""

import json
import os
import wave
from pathlib import Path

from video_worker.app import make_script, make_voice


def main():
    folder = Path("output/provider_smoke")
    folder.mkdir(parents=True, exist_ok=True)
    results = {}
    try:
        script = make_script("How a small daily habit grows", 10)
        (folder / "gemini_script.json").write_text(json.dumps(script, indent=2), encoding="utf-8")
        results["gemini"] = {"ok": True, "model": os.getenv("GEMINI_MODEL"), "scenes": len(script["scenes"])}
    except Exception as error:
        results["gemini"] = {"ok": False, "error": str(error)}

    try:
        voice_script = {"scenes": [{"narration": "A small daily action can grow into a lasting habit."}]}
        path = folder / "groq_voice.wav"
        make_voice(voice_script, path, 10)
        with wave.open(str(path), "rb") as audio:
            duration = round(audio.getnframes() / audio.getframerate(), 2)
        results["groq"] = {"ok": True, "model": os.getenv("GROQ_TTS_MODEL"), "duration_seconds": duration}
    except Exception as error:
        results["groq"] = {"ok": False, "error": str(error)}

    print(json.dumps(results, indent=2))
    if not all(item["ok"] for item in results.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
