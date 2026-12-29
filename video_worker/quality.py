"""Inspect encoded media with FFmpeg and produce review artifacts."""
import json
import math
import re
import shutil
import subprocess
import wave
from pathlib import Path
from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image
from .editorial import draw_editorial_frame
from . import NO_CONSOLE

def ffmpeg():
    return shutil.which("ffmpeg") or get_ffmpeg_exe()

def validate(video, script):
    video = Path(video)
    if not video.is_file() or video.stat().st_size < 1000:
        raise ValueError("Missing or incomplete video")
    if video.stat().st_size > 500 * 1024 * 1024:
        raise ValueError("Video exceeds size limit")
    result = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(video), "-vf",
        "scale=160:-2,blackdetect=d=0.5:pix_th=0.10", "-af", "volumedetect",
        "-f", "null", "-"], capture_output=True, text=True, timeout=600, creationflags=NO_CONSOLE)
    log = result.stderr
    if result.returncode:
        raise ValueError("Video failed decoding")
    match = re.search(r"Video: (\w+).*? (\d{2,5})x(\d{2,5}).*? ([\d.]+) fps", log)
    if not match:
        raise ValueError("Missing video stream or frame rate")
    codec, width, height, fps = match.groups()
    if codec != "h264" or (int(width), int(height)) != (720,1280) or not 14 <= float(fps) <= 31:
        raise ValueError("Unexpected video format")
    if not re.search(r"Audio: aac", log):
        raise ValueError("Missing AAC audio")
    duration = re.search(r"Duration: (\d+):(\d+):([\d.]+)", log)
    if not duration:
        raise ValueError("Missing duration")
    h,m,s = map(float,duration.groups())
    seconds = h*3600+m*60+s
    if not 25 <= seconds <= 65:
        raise ValueError("Duration outside short video limits")
    volume = re.search(r"mean_volume: (-?[\d.]+) dB",log)
    if not volume or float(volume[1]) < -45:
        raise ValueError("Audio is silent or too quiet")
    if "black_start:" in log:
        raise ValueError("Unexpected black frames")
    if not script.get("scenes") or any(not s.get("body", s.get("caption")) for s in script["scenes"]):
        raise ValueError("Missing captions")
    narration = video.parent / "narration.wav"
    if narration.is_file():
        with wave.open(str(narration), "rb") as wav:
            voice_seconds = wav.getnframes() / wav.getframerate()
        if abs(seconds - voice_seconds) > 2:
            raise ValueError("Audio and video duration differ too much")
    return {"duration": seconds, "width": int(width), "height": int(height),
            "fps": float(fps), "mean_volume_db": float(volume[1]), "technical_pass": True}

def thumbnail(video, destination):
    result = subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-ss", "1",
        "-i", str(video), "-frames:v", "1", "-vf", "scale=360:640", str(destination)],
        capture_output=True, timeout=60, creationflags=NO_CONSOLE)
    if result.returncode:
        raise ValueError("Thumbnail extraction failed")

def script_checks(script):
    scenes = script.get("scenes", [])
    if not scenes:
        raise ValueError("No scenes")
    lines = [s.get("narration", "").strip().casefold() for s in scenes]
    if any(not line for line in lines) or len(set(lines)) != len(lines):
        raise ValueError("Empty or repeated narration")
    if script.get("format") == "editorial" and len(script.get("sources", [])) < 2:
        raise ValueError("Factual scripts require sources")
    if any(len(line.split()) < 4 for line in lines):
        raise ValueError("Narration contains an incomplete scene")
    return True


def preview(script, folder=None, *, stream=None):
    """Validate story art before the first speech request, even for inbox scripts."""
    script_checks(script)
    if script.get("format") != "editorial":
        return {}
    from .briefs import validate_editorial
    from .editorial import phrases
    validate_editorial(script)
    scenes = script["scenes"]
    words = sum(len(s["narration"].split()) for s in scenes)
    if not 65 <= words <= 135:
        raise ValueError(f"Review length before narration ({words} words). Aim for 85 to 110.")
    if len({s["source"] for s in scenes}) < 2:
        raise ValueError("Cite at least two sources across the scenes before narration")
    opening = re.split(r"[.!?]", scenes[0]["narration"], maxsplit=1)[0]
    notes = []
    if len(opening.split()) > 12:
        notes.append("Try a shorter first sentence to reach the question sooner.")
    if len({s["visual"] for s in scenes}) < 3:
        notes.append("Consider a different visual for the turning point.")
    if len({s["headline"].casefold() for s in scenes}) < len(scenes):
        notes.append("Check repeated headlines for redundant scenes.")
    if folder or stream is not None:
        sheet = Image.new("RGB", (3*288, 2*512), "#101B2C")
    for i, scene in enumerate(scenes):
        try:
            kind = scene["visual"]
            fields = {"stat": ("value",), "quote": ("quote",), "compare": ("left", "right")}
            for field in fields.get(kind, ()):
                if not scene.get(field, "").strip():
                    raise ValueError(f"Missing {field} on {kind} illustration")
            points = scene.get("points", [])
            if kind == "timeline" and (not 2 <= len(points) <= 3 or not all(p.strip() for p in points)):
                raise ValueError("Timeline needs two or three named points")
            phrases(scene["narration"])
            frame = draw_editorial_frame(scene, 0 if not i else .74, i+1, len(scenes), script)
            if folder or stream is not None:
                sheet.paste(frame.resize((288,512), Image.Resampling.LANCZOS),
                            (i%3*288, i//3*512))
        except (ValueError, KeyError) as error:
            raise ValueError(f"Scene {i+1} failed layout review. {error}") from error
    if folder or stream is not None:
        from .editorial import face
        from PIL import ImageDraw
        if len(scenes) < 6:
            draw = ImageDraw.Draw(sheet)
            x = (len(scenes)-3)*288 + 24
            draw.text((x,730), "STORY PREVIEW", font=face(18,True), fill="#F2C66D")
            draw.text((x,772), f"{len(scenes)} scenes / {words} words", font=face(18), fill="white")
            draw.text((x,812), "Before narration", font=face(16), fill="#B8C8D7")
        sheet.save(stream if stream is not None else folder / "preview.jpg",
                   format="JPEG", quality=92, subsampling=0)
    return {"words": words, "opening_words": len(opening.split()), "review_notes": notes}
