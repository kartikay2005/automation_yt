import argparse
import array
import contextlib
import base64
import bisect
import io
import json
import math
import os
import shutil
import subprocess
import tempfile
import threading
import uuid
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from imageio_ffmpeg import get_ffmpeg_exe

from .art import draw_frame, draw_frame_portrait
from . import budget
from .briefs import brief_story, editorial_story, validate_editorial
from .credentials import get_secret
from .editorial import draw_editorial_frame
from .stories import built_in_story


ROOT = Path(os.getenv("VIDEO_OUTPUT_DIR", "output")).resolve()
CHANNEL_VOICE = "Kore"
JOBS = {}
LOCK = threading.Lock()
SETTINGS = {"bedroom", "kitchen", "street", "office", "park", "classroom", "cafe"}
ACTIONS = {"wake", "rush", "think", "plan", "walk", "point", "celebrate", "sit"}
EXPRESSIONS = {"tired", "worried", "curious", "determined", "happy", "surprised"}
PROPS = {"none", "clock", "phone", "shoes", "note", "plant", "cup", "bus", "book", "backpack"}


def _post(url, payload, headers):
    request = Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json", **headers}, method="POST")
    try:
        with urlopen(request, timeout=120) as response:
            return response.read()
    except HTTPError as error:
        raise RuntimeError(f"Provider returned HTTP {error.code}") from error
    except URLError as error:
        raise RuntimeError(f"Provider connection failed: {error.reason}") from error


def make_script(topic, seconds, demo=False):
    if demo:
        return {"title": "The Shoes by the Door", "character_name": "Maya", "scenes": [
            {"beat": "hook", "setting": "bedroom", "action": "wake", "expression": "tired", "prop": "clock", "caption": "Snooze wins again", "narration": "Maya hits snooze and misses her morning walk."},
            {"beat": "problem", "setting": "office", "action": "think", "expression": "worried", "prop": "phone", "caption": "Tomorrow, she promises", "narration": "At work, she promises herself tomorrow will be different."},
            {"beat": "change", "setting": "bedroom", "action": "plan", "expression": "determined", "prop": "shoes", "caption": "Make the start easy", "narration": "That night, she puts her shoes by the door and chooses a five minute goal."},
            {"beat": "payoff", "setting": "park", "action": "walk", "expression": "happy", "prop": "plant", "caption": "One step becomes many", "narration": "In the morning, one easy step becomes a whole walk."},
        ]}
    if isinstance(topic, dict):
        if "facts" in topic:
            from .storyboard import generate
            return generate(topic)
        return brief_story(topic)
    prepared = editorial_story(topic) or built_in_story(topic)
    if prepared:
        return prepared
    raise ValueError("Add a sourced editorial brief to topics.json before generating a new factual video")


def validate_script(script):
    if script.get("format") == "editorial":
        return validate_editorial(script)
    if not isinstance(script, dict) or not isinstance(script.get("title"), str) or not isinstance(script.get("character_name"), str):
        raise ValueError("Script requires a title and character_name")
    scenes = script.get("scenes")
    if not isinstance(scenes, list) or not 3 <= len(scenes) <= 6:
        raise ValueError("Script requires 3 to 6 scenes")
    for scene in scenes:
        if not isinstance(scene, dict) or any(not isinstance(scene.get(k), str) or not scene[k].strip() for k in ("beat", "caption", "narration")):
            raise ValueError("Each scene requires beat, caption and narration")
        if len(scene["caption"]) > 55 or len(scene["narration"]) > 180:
            raise ValueError("Scene text exceeds the display or voice limit")
        for field, values in (("setting", SETTINGS), ("action", ACTIONS), ("expression", EXPRESSIONS), ("prop", PROPS)):
            if scene.get(field) not in values:
                raise ValueError(f"Unsupported {field}: {scene.get(field)}")


def _speech_chunks(text, limit=190):
    words = text.split()
    chunks = []
    current = []
    for word in words:
        candidate = " ".join(current + [word])
        if len(candidate) > limit and current:
            chunks.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        chunks.append(" ".join(current))
    if any(len(chunk) > limit for chunk in chunks):
        raise ValueError("Narration contains a word longer than the speech limit")
    return chunks


def make_voice(script, path, seconds, demo=False):
    narration = " ".join(scene["narration"] for scene in script["scenes"])
    if demo:
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            wav.writeframes(b"\0\0" * (16000 * max(1, seconds - 1)))
        return
    provider = os.getenv("VOICE_PROVIDER", "gemini").lower()
    voice = os.getenv("GEMINI_TTS_VOICE", CHANNEL_VOICE)
    required = script.get("required_voice")
    if required and (provider != "gemini" or voice != required):
        raise ValueError("This revision requires its specified Gemini voice")
    if provider == "windows":
        # Text stays on stdin. Never interpolate story data into PowerShell code.
        script_path = Path(__file__).with_name("speak.ps1")
        result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive",
                                 "-File", str(script_path), str(path.resolve())],
                                input=narration.encode("utf-8"), capture_output=True, timeout=120)
        if result.returncode:
            raise RuntimeError("Windows narration failed. Check desktop English speech voices.")
        path.with_suffix(".provider.json").write_text('{"provider":"windows"}', encoding="utf-8")
        return provider
    if provider not in ("gemini", "groq", "speechify"):
        raise ValueError("VOICE_PROVIDER must be gemini, groq, speechify or windows")
    try:
        _make_voice_for_provider(provider, narration, path)
        used = provider
    except RuntimeError as primary_error:
        if getattr(budget.context, "enabled", False):
            from .queue import default_store
            default_store().provider_failure(provider, str(primary_error))
        if required or provider == "speechify" or os.getenv("VOICE_FALLBACK_PROVIDER", "").lower() != "speechify":
            raise
        if not get_secret("SPEECHIFY_API_KEY"):
            raise
        try:
            _make_voice_for_provider("speechify", narration, path)
        except RuntimeError as fallback_error:
            if getattr(budget.context, "enabled", False):
                from .queue import default_store
                default_store().provider_failure("speechify", str(fallback_error))
            raise RuntimeError(f"{provider} voice failed ({primary_error}); Speechify fallback failed ({fallback_error})") from fallback_error
        used = "speechify"
    details = {"provider": used}
    if used == "gemini":
        details.update(voice=voice, model=os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-lite-tts"))
    path.with_suffix(".provider.json").write_text(json.dumps(details), encoding="utf-8")
    return used


def _make_voice_for_provider(provider, narration, path):
    if provider == "gemini":
        key = get_secret("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("Set GEMINI_API_KEY")
        model = os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-lite-tts")
        voice = os.getenv("GEMINI_TTS_VOICE", CHANNEL_VOICE)
        if getattr(budget.context, "enabled", False):
            budget.reserve("gemini", model, narration)
        data = json.loads(_post(
            "https://generativelanguage.googleapis.com/v1beta/interactions",
            {"model": model,
             "input": [{"type": "user_input", "content": [{"type": "text", "text": narration}]}],
             "response_format": {"type": "audio"},
             "generation_config": {"speech_config": [{"voice": voice}]}},
            {"x-goog-api-key": key},
        ))
        audio_blocks = [block for step in data.get("steps", []) if step.get("type") == "model_output"
                        for block in step.get("content", []) if block.get("type") == "audio"]
        if not audio_blocks or not audio_blocks[-1].get("data"):
            raise RuntimeError("Gemini TTS did not return audio")
        try:
            audio_bytes = base64.b64decode(audio_blocks[-1]["data"], validate=True)
            with wave.open(io.BytesIO(audio_bytes), "rb") as wav:
                if wav.getnframes() == 0:
                    raise ValueError("Empty speech audio")
        except (ValueError, wave.Error) as error:
            raise RuntimeError("Gemini TTS returned invalid WAV audio") from error
        path.write_bytes(audio_bytes)
        return
    if provider == "speechify":
        key = get_secret("SPEECHIFY_API_KEY")
        if not key:
            raise RuntimeError("Set SPEECHIFY_API_KEY or save it in Windows Credential Manager")
        model = os.getenv("SPEECHIFY_MODEL", "simba-3.2")
        voice = os.getenv("SPEECHIFY_VOICE_ID", "geffen_32")
        if getattr(budget.context, "enabled", False):
            budget.reserve("speechify", model, narration)
        data = json.loads(_post(
            "https://api.speechify.ai/v1/audio/speech",
            {"input": narration, "voice_id": voice, "model": model, "audio_format": "wav"},
            {"Authorization": f"Bearer {key}", "Speechify-Version": "2026-09-30"},
        ))
        if data.get("audio_format") != "wav" or not data.get("audio_data"):
            raise RuntimeError("Speechify did not return WAV audio")
        try:
            audio_bytes = base64.b64decode(data["audio_data"], validate=True)
            with wave.open(io.BytesIO(audio_bytes), "rb") as wav:
                if wav.getnchannels() != 1 or wav.getsampwidth() != 2:
                    raise ValueError("Empty or unsupported speech audio")
                rate = wav.getframerate()
                frames = wav.readframes(min(wav.getnframes(), len(audio_bytes) // 2))
                if not frames:
                    raise ValueError("Empty speech audio")
        except (ValueError, wave.Error) as error:
            raise RuntimeError("Speechify returned invalid WAV audio") from error
        # Speechify can send a streaming-style WAV header with a sentinel frame
        # count. Rewrap actual samples so wave/FFmpeg agree on the duration.
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(rate)
            wav.writeframes(frames)
        marks = data.get("speech_marks")
        if isinstance(marks, dict) and isinstance(marks.get("chunks"), list):
            path.with_suffix(".marks.json").write_text(json.dumps(marks), encoding="utf-8")
        return
    key = get_secret("GROQ_API_KEY")
    model = os.getenv("GROQ_TTS_MODEL")
    voice = os.getenv("GROQ_TTS_VOICE")
    if not all((key, model, voice)):
        raise RuntimeError("Set GROQ_API_KEY, GROQ_TTS_MODEL, and GROQ_TTS_VOICE")
    chunks = _speech_chunks(narration)
    max_requests = int(os.getenv("MAX_TTS_REQUESTS", "2"))
    if not 1 <= max_requests <= 6:
        raise ValueError("MAX_TTS_REQUESTS must be from 1 to 6")
    if len(chunks) > max_requests:
        raise ValueError(f"Narration needs {len(chunks)} speech requests; shorten the script or raise MAX_TTS_REQUESTS")
    audio_parts = []
    format_params = None
    for chunk in chunks:
        if getattr(budget.context, "enabled", False):
            budget.reserve("groq", model, chunk)
        response = _post("https://api.groq.com/openai/v1/audio/speech",
                         {"model": model, "voice": voice, "input": chunk, "response_format": "wav"},
                         {"Authorization": f"Bearer {key}"})
        try:
            with wave.open(io.BytesIO(response), "rb") as wav:
                params = (wav.getnchannels(), wav.getsampwidth(), wav.getframerate())
                if wav.getnframes() == 0 or (format_params and params != format_params):
                    raise ValueError("Empty or inconsistent speech audio")
                format_params = params
                audio_parts.append(wav.readframes(wav.getnframes()))
        except wave.Error as error:
            raise RuntimeError("Speech provider did not return a WAV file") from error
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(format_params[0])
        wav.setsampwidth(format_params[1])
        wav.setframerate(format_params[2])
        wav.writeframes(b"".join(audio_parts))


def scene_boundaries(script, voice_path):
    """Use Speechify word marks when present, otherwise nearby spoken pauses."""
    with wave.open(str(voice_path), "rb") as wav:
        rate = wav.getframerate()
        duration = wav.getnframes() / rate
        if wav.getnchannels() != 1 or wav.getsampwidth() != 2:
            samples = None
        else:
            samples = array.array("h", wav.readframes(wav.getnframes()))
    marks_path = voice_path.with_suffix(".marks.json")
    if marks_path.is_file():
        try:
            marks = json.loads(marks_path.read_text(encoding="utf-8"))["chunks"]
            chunks = sorted((mark for mark in marks if isinstance(mark, dict) and isinstance(mark.get("start"), int)
                             and isinstance(mark.get("start_time"), (int, float))),
                            key=lambda mark: mark["start"])
            offsets = []
            cursor = 0
            for scene in script["scenes"][:-1]:
                cursor += len(scene["narration"]) + 1
                offsets.append(cursor)
            cuts = [next(mark["start_time"] / 1000 for mark in chunks if mark["start"] >= offset)
                    for offset in offsets]
            if all(0 <= earlier < later for earlier, later in zip([0, *cuts], [*cuts, duration])):
                return [0.0, *cuts, duration]
        except (KeyError, StopIteration, TypeError, ValueError):
            pass
    weights = [max(1, len(scene["narration"].split())) for scene in script["scenes"]]
    expected = [duration * sum(weights[:i]) / sum(weights) for i in range(1, len(weights))]
    if samples is None:
        return [0.0, *expected, duration]
    block = max(1, rate // 20)
    levels = [math.sqrt(sum(value * value for value in samples[i:i + block]) /
                        max(1, len(samples[i:i + block])))
              for i in range(0, len(samples), block)]
    threshold = max(120, max(levels, default=0) * 0.025)
    pauses = []
    start = None
    for i, level in enumerate([*levels, threshold + 1]):
        if level < threshold and start is None:
            start = i
        elif level >= threshold and start is not None:
            length = (i - start) * block / rate
            if 0.18 <= length <= 1.5:
                pauses.append((start + i) * block / (2 * rate))
            start = None
    boundaries = [0.0]
    for target in expected:
        choices = [pause for pause in pauses if boundaries[-1] + 0.35 < pause < duration - 0.35
                   and abs(pause - target) < 1.8]
        boundaries.append(min(choices, key=lambda pause: abs(pause - target)) if choices else
                          max(boundaries[-1] + 0.35, target))
    return [*boundaries, duration]


@contextlib.contextmanager
def render_lock():
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / "render.lock").open("a+b") as f:
        f.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            f.seek(0)
            if os.name == "nt":
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f, fcntl.LOCK_UN)

def render(script, voice_path, output_path, seconds):
    with render_lock():
        return _render(script, voice_path, output_path, seconds)

def _render(script, voice_path, output_path, seconds):
    ffmpeg = os.getenv("FFMPEG_PATH") or shutil.which("ffmpeg") or get_ffmpeg_exe()
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required for MP4 rendering; set FFMPEG_PATH or add it to PATH")
    with wave.open(str(voice_path), "rb") as wav:
        voice_seconds = wav.getnframes() / wav.getframerate()
    # Leave a short payoff hold, without a long silent tail if speech is short.
    duration = max(min(float(seconds), 30.0), voice_seconds + 0.7)
    fps = 15
    ratio = os.getenv("VIDEO_RATIO", "9:16")
    if ratio not in ("9:16", "16:9"):
        raise ValueError("VIDEO_RATIO must be 9:16 or 16:9")
    size = "720x1280" if ratio == "9:16" else "1280x720"
    scenes = script["scenes"]
    count = max(1, round(duration * fps))
    boundaries = scene_boundaries(script, voice_path)
    command = [str(ffmpeg), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", size, "-r", str(fps), "-i", "pipe:0", "-i", str(voice_path),
               "-c:v", "libx264", "-preset", "veryfast", "-threads", "4", "-crf", "22",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-af", "apad", "-t", str(duration), str(output_path)]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for index in range(count):
            # Narration ends before the target duration in some stories. Match
            # visual beats to the spoken words, then hold the payoff frame.
            moment = min(index / fps, voice_seconds)
            scene_position = min(len(scenes) - 1, bisect.bisect_right(boundaries, moment) - 1)
            progress = min(1.0, (moment - boundaries[scene_position]) /
                           max(0.01, boundaries[scene_position + 1] - boundaries[scene_position]))
            if script.get("format") == "editorial":
                if ratio != "9:16":
                    raise ValueError("Editorial briefs currently support 9:16 only")
                artist = draw_editorial_frame
            else:
                artist = draw_frame_portrait if ratio == "9:16" else draw_frame
            frame = artist(scenes[scene_position], progress, scene_position + 1, len(scenes), script)
            process.stdin.write(frame.tobytes())
    except Exception:
        process.stdin.close()
        process.kill()
        process.wait()
        process.stderr.close()
        raise
    process.stdin.close()
    error = process.stderr.read().decode(errors="replace")
    process.stderr.close()
    if process.wait() != 0:
        raise RuntimeError(f"FFmpeg failed: {error[-500:]}")


def run_job(job_id, topic, seconds, demo=False, on_render=None, on_stage=None):
    folder = ROOT / job_id
    folder.mkdir(parents=True, exist_ok=True)
    previous_budget = getattr(budget.context, "enabled", False)
    budget.context.enabled = not demo
    try:
        script_path = folder / "script.json"
        if on_stage:
            on_stage("SCRIPTING")
        with LOCK:
            JOBS[job_id]["stage"] = "Writing story"
        script = json.loads(script_path.read_text(encoding="utf-8")) if script_path.is_file() else make_script(topic, seconds, demo)
        validate_script(script)
        if not script_path.is_file():
            temporary_script = folder / "script.json.tmp"
            temporary_script.write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
            temporary_script.replace(script_path)
        voice_path = folder / "narration.wav"
        if on_stage:
            on_stage("GENERATING_AUDIO")
        with LOCK:
            JOBS[job_id]["stage"] = "Creating narration"
        if voice_path.is_file():
            if script.get("required_voice") and not demo:
                recorded = json.loads(voice_path.with_suffix(".provider.json").read_text(encoding="utf-8"))
                if recorded.get("provider") != "gemini" or recorded.get("voice") != script["required_voice"]:
                    raise ValueError("Cached narration does not match the requested voice")
            with wave.open(str(voice_path), "rb") as wav:
                if wav.getnframes() == 0:
                    raise ValueError("Cached narration is empty")
        else:
            # Commit the WAV only after generation and any sidecar files succeed.
            with tempfile.TemporaryDirectory(prefix="voice-", dir=folder) as temporary:
                pending_voice = Path(temporary) / "narration.wav"
                make_voice(script, pending_voice, seconds, demo)
                with wave.open(str(pending_voice), "rb") as wav:
                    if wav.getnframes() == 0:
                        raise ValueError("Generated narration is empty")
                for suffix in (".provider.json", ".marks.json"):
                    source = pending_voice.with_suffix(suffix)
                    destination = voice_path.with_suffix(suffix)
                    if source.is_file():
                        source.replace(destination)
                    else:
                        destination.unlink(missing_ok=True)
                pending_voice.replace(voice_path)
        video_path = folder / "video.mp4"
        if on_render:
            on_render()
        if on_stage:
            on_stage("RENDERING")
        with LOCK:
            JOBS[job_id]["stage"] = "Rendering video"
        if not video_path.is_file() or video_path.stat().st_size < 1000:
            temporary_video = folder / "video.part.mp4"
            render(script, voice_path, temporary_video, seconds)
            temporary_video.replace(video_path)
        provider_path = voice_path.with_suffix(".provider.json")
        voice_provider = json.loads(provider_path.read_text(encoding="utf-8")).get("provider") if provider_path.is_file() else "cached"
        result = {"status": "ready", "stage": "Complete", "script_path": str(script_path), "video_path": str(video_path),
                  "voice_provider": voice_provider,
                  "script_url": f"/jobs/{job_id}/script", "video_url": f"/jobs/{job_id}/video"}
    except Exception as error:
        result = {"status": "failed", "stage": "Failed", "error": str(error)}
    with LOCK:
        JOBS[job_id].update(result)
        (folder / "status.json").write_text(json.dumps(JOBS[job_id], indent=2), encoding="utf-8")
    budget.context.enabled = previous_budget


class Handler(BaseHTTPRequestHandler):
    def authorized(self):
        token = os.getenv("WORKER_TOKEN")
        if token and self.headers.get("Authorization") != f"Bearer {token}":
            self.reply(401, {"error": "Unauthorized"})
            return False
        return True

    def reply(self, status, body):
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if not self.authorized():
            return
        if self.path == "/health":
            return self.reply(200, {"status": "ok", "ffmpeg": bool(os.getenv("FFMPEG_PATH") or shutil.which("ffmpeg") or get_ffmpeg_exe())})
        parts = self.path.split("/")
        if len(parts) not in (3, 4) or parts[1] != "jobs" or not parts[2]:
            return self.reply(404, {"error": "Not found"})
        job_id = parts[2]
        if len(job_id) != 32 or any(c not in "0123456789abcdef" for c in job_id):
            return self.reply(404, {"error": "Unknown job"})
        with LOCK:
            job = JOBS.get(job_id)
        if not job:
            status_path = ROOT / job_id / "status.json"
            if status_path.exists():
                job = json.loads(status_path.read_text(encoding="utf-8"))
        if not job:
            return self.reply(404, {"error": "Unknown job"})
        if len(parts) == 3:
            return self.reply(200, job)
        if job["status"] != "ready" or parts[3] not in ("video", "script"):
            return self.reply(404, {"error": "Artifact unavailable"})
        path = ROOT / job_id / ("video.mp4" if parts[3] == "video" else "script.json")
        if not path.is_file():
            return self.reply(404, {"error": "Artifact missing"})
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4" if parts[3] == "video" else "application/json")
        self.send_header("Content-Length", str(path.stat().st_size))
        self.end_headers()
        with path.open("rb") as artifact:
            shutil.copyfileobj(artifact, self.wfile)

    def do_POST(self):
        if not self.authorized():
            return
        if self.path != "/jobs":
            return self.reply(404, {"error": "Not found"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size < 1 or size > 8192:
                raise ValueError("Request body must be 1 to 8192 bytes")
            request = json.loads(self.rfile.read(size))
            topic = request.get("topic")
            seconds = request.get("seconds", 30)
            if isinstance(topic, dict):
                brief_story(topic)
            elif not isinstance(topic, str) or not 3 <= len(topic.strip()) <= 200:
                raise ValueError("topic must be a short string or sourced editorial brief")
            if type(seconds) is not int or not 10 <= seconds <= 120:
                raise ValueError("seconds must be an integer from 10 to 120")
        except (ValueError, json.JSONDecodeError, AttributeError) as error:
            return self.reply(400, {"error": str(error)})
        job_id = uuid.uuid4().hex
        with LOCK:
            JOBS[job_id] = {"job_id": job_id, "status": "running", "topic": topic if isinstance(topic, dict) else topic.strip()}
        threading.Thread(target=run_job, args=(job_id, topic if isinstance(topic, dict) else topic.strip(), seconds,
                                               os.getenv("VIDEO_DEMO_MODE") == "1"), daemon=True).start()
        self.reply(202, JOBS[job_id])


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    server = commands.add_parser("serve")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=8765)
    single = commands.add_parser("run")
    single.add_argument("--topic", required=True)
    single.add_argument("--seconds", type=int, default=30)
    single.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    if args.command == "serve":
        if args.host not in ("127.0.0.1", "localhost", "::1") and not os.getenv("WORKER_TOKEN"):
            parser.error("Set WORKER_TOKEN before binding outside localhost")
        ROOT.mkdir(parents=True, exist_ok=True)
        ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
    else:
        if not 10 <= args.seconds <= 120:
            parser.error("--seconds must be from 10 to 120")
        job_id = uuid.uuid4().hex
        with LOCK:
            JOBS[job_id] = {"job_id": job_id, "status": "running", "topic": args.topic}
        run_job(job_id, args.topic, args.seconds, args.demo)
        print(json.dumps(JOBS[job_id], indent=2))
        if JOBS[job_id]["status"] != "ready":
            raise SystemExit(1)
