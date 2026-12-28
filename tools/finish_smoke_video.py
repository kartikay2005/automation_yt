"""Use the already generated script and one Gemini TTS request to render a live sample."""

import json
import wave
from pathlib import Path

from video_worker.app import make_voice, render, validate_script


def main():
    folder = Path("output/provider_smoke")
    script = json.loads((folder / "gemini_script.json").read_text(encoding="utf-8"))
    validate_script(script)
    voice = folder / "gemini_voice.wav"
    video = folder / "live_video.mp4"
    make_voice(script, voice, 15)
    with wave.open(str(voice), "rb") as audio:
        duration = round(audio.getnframes() / audio.getframerate(), 2)
    render(script, voice, video, 15)
    print(json.dumps({"status": "ready", "voice_seconds": duration, "video_path": str(video.resolve())}))


if __name__ == "__main__":
    main()
