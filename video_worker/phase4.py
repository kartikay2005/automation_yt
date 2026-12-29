"""Offline production-readiness checks. No provider calls or publishing."""
import argparse
from contextlib import closing
from datetime import date
import importlib.util
import json
import math
import os
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from . import NO_CONSOLE

ROOT = Path(__file__).resolve().parent.parent
LIMITS = ("day_requests", "month_requests", "day_characters", "month_characters")
MANUAL = ("provider account", "editorial review", "YouTube", "public scheduling",
          "native RPA", "independent review")


def read_evidence(path):
    """Read operator attestations without exposing references in reports."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) - set(MANUAL):
        raise ValueError("Invalid evidence keys")
    for item in data.values():
        if not isinstance(item, dict) or not isinstance(item.get("reference"), str) or not item["reference"].strip():
            raise ValueError("Evidence requires a local reference")
        try:
            checked = date.fromisoformat(item["checked_at"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("Evidence requires an ISO date") from error
        if checked > date.today():
            raise ValueError("Evidence date cannot be in the future")
    return set(data)


def check_config(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if type(data.get("daily_videos")) is not int or not 1 <= data["daily_videos"] <= 3:
            raise ValueError()
        for field in ("generation_hour_ist", "publishing_hour_ist"):
            if type(data.get(field)) is not int or not 0 <= data[field] <= 23:
                raise ValueError()
        providers = data["providers"]
        if not isinstance(providers, dict) or not providers:
            raise ValueError()
        for models in providers.values():
            if not isinstance(models, dict) or not models:
                raise ValueError()
            for limits in models.values():
                if not isinstance(limits, dict) or any(
                    type(limits.get(k)) is not int or limits[k] <= 0 for k in LIMITS
                ):
                    raise ValueError()
                if (limits["day_requests"] > limits["month_requests"] or
                        limits["day_characters"] > limits["month_characters"]):
                    raise ValueError()
        return True
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return False


def database_check(path):
    path = Path(path).resolve()
    if not path.is_file():
        return "SKIP", "Database has not been created."
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
            ok = db.execute("PRAGMA quick_check").fetchall() == [("ok",)]
        return ("PASS", "SQLite quick check passed.") if ok else ("FAIL", "SQLite quick check failed.")
    except sqlite3.Error:
        return "FAIL", "SQLite could not be checked read-only."


def ffmpeg_check():
    try:
        from .quality import ffmpeg
        result = subprocess.run([ffmpeg(), "-version"], capture_output=True, timeout=15, creationflags=NO_CONSOLE)
        return result.returncode == 0
    except (ImportError, OSError, RuntimeError, subprocess.TimeoutExpired):
        return False


def run_tests(root):
    try:
        result = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"],
            cwd=root, capture_output=True, timeout=240, creationflags=NO_CONSOLE)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def production_smoke(root):
    """Exercise the shared queue and renderer with disposable local fixtures."""
    try:
        from .app import render_lock
        from .production import exclusive
        from .queue import Store

        with exclusive(), render_lock(), tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            output = workspace / "output"
            shutil.copyfile(root / "automation.json", workspace / "automation.json")
            store = Store(output / "content.sqlite3")
            ident = store.add("Phase 4 synthetic review fixture")
            folder = output / ident
            folder.mkdir()
            # The demo voice is silent. Supply an audible test signal to exercise audio validation.
            with wave.open(str(folder / "narration.wav"), "wb") as audio:
                audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                block = b"".join(struct.pack("<h", round(3500 * math.sin(i * math.tau / 40)))
                                 for i in range(16000))
                audio.writeframes(block * 44)

            result = subprocess.run(
                [sys.executable, "-m", "video_worker.phase2", "demo"],
                cwd=workspace, capture_output=True, timeout=240, creationflags=NO_CONSOLE,
                env={**os.environ, "PYTHONPATH": str(root.resolve()), "VIDEO_OUTPUT_DIR": str(output)})
            row = store.get(ident)
            if result.returncode or row["status"] != "READY_FOR_REVIEW":
                return False
            report = json.loads((folder / "quality.json").read_text(encoding="utf-8"))
            manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
            from .package import verify_package
            verify_package(folder)
            stages = {event["detail"] for event in store.logs(ident) if event["event"] == "STAGE"}
            return (report.get("technical_pass") is True and not row["approved"]
                    and not row["youtube_id"] and manifest.get("review_required") is True
                    and stages == {"SCRIPTING", "GENERATING_AUDIO", "RENDERING", "VALIDATING", "PACKAGING"}
                    and all((folder / name).is_file() for name in
                            ("thumbnail.png", "captions.srt", "subtitles.srt", "sources.json",
                             "narration.wav", "script.json",
                             "storyboard.json", "production.json", "provider-usage.json")))
    except (ImportError, OSError, ValueError, KeyError, RuntimeError, sqlite3.Error,
            subprocess.TimeoutExpired):
        return False


def runtime_present(executable):
    """Detect desktop installs even when their folders are absent from PATH."""
    if shutil.which(executable + ".exe"):
        return True
    for name in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
        if not os.environ.get(name):
            continue
        base = Path(os.environ[name])
        roots = (base / "Programs", base) if name == "LOCALAPPDATA" else (base,)
        for root in roots:
            if executable == "Automation.Bot.Agent":
                agent = root / "Automation Anywhere" / "Bot Agent"
                if any((agent / path).is_file() for path in (
                        "Automation.Bot.Agent.exe", "NodeManager.exe", "jre/bin/NodeManager.exe")):
                    return True
            else:
                robot = root / "UiPathPlatform" / "Robot"
                if any(p.is_file() for p in robot.glob("*/" + executable + ".exe")):
                    return True
                if (root / "UiPath" / "Studio" / (executable + ".exe")).is_file():
                    return True
    return False


def readiness(root=ROOT, tests=False, evidence=(), smoke=False, production_only=False):
    root = Path(root)
    checks = []

    def add(name, status, detail):
        checks.append({"check": name, "status": status, "detail": detail})

    add("configuration", "PASS" if check_config(root / "automation.json") else "FAIL",
        "Validate daily limits, schedule hours and persistent provider budgets.")
    missing = [name for name in ("PIL", "imageio_ffmpeg", "keyring")
               if importlib.util.find_spec(name) is None]
    add("dependencies", "FAIL" if missing else "PASS",
        "Missing packages: " + ", ".join(missing) if missing else "Python dependencies found.")
    add("ffmpeg", "PASS" if ffmpeg_check() else "FAIL", "Check local FFmpeg execution.")
    status, detail = database_check(root / "output" / "content.sqlite3")
    add("database", status, detail)
    if tests:
        add("local tests", "PASS" if run_tests(root) else "FAIL",
            "Run the local unittest suite without displaying test output.")
    else:
        add("local tests", "SKIP", "Use --run-tests to execute the local suite.")
    if smoke:
        add("production smoke", "PASS" if production_smoke(root) else "FAIL",
            "Render and validate synthetic media through the shared queue and stop at human review.")
    # These require evidence from an authorized operator or live integration run.
    for name, detail in (
        ("provider account", "Verify free-tier eligibility, billing state and account quotas."),
        ("editorial review", "Verify sources and review each finished video before approval."),
        ("YouTube", "Verify OAuth and an explicitly authorized private upload."),
        ("public scheduling", "Obtain separate authorization and verify scheduling if needed."),
        ("native RPA", "Run UiPath and Automation Anywhere on the target Windows machine."),
        ("independent review", "Record independent code and failure-case review."),
    ):
        if production_only and name in ("YouTube", "public scheduling"):
            continue
        if name in evidence:
            add(name, "RECORDED", "Operator attestation recorded; evidence requires human verification.")
        else:
            add(name, "MANUAL", detail)
    for executable in ("UiRobot", "UiPath.Executor", "Automation.Bot.Agent"):
        add(executable, "PASS" if runtime_present(executable) else "SKIP",
            "Checked PATH and standard install folders. Native execution requires separate evidence.")
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print a machine-readable report")
    parser.add_argument("--run-tests", action="store_true", help="Run the local test suite")
    parser.add_argument("--smoke", action="store_true", help="Run an isolated offline production job")
    parser.add_argument("--production-only", action="store_true",
                        help="Report content production acceptance without deferred publishing")
    parser.add_argument("--strict", action="store_true", help="Exit 2 while manual acceptance remains")
    parser.add_argument("--evidence", type=Path, help="Read a private operator evidence file")
    args = parser.parse_args()
    try:
        evidence = read_evidence(args.evidence) if args.evidence else set()
    except (OSError, ValueError):
        parser.error("Evidence file is missing or invalid")
    checks = readiness(tests=args.run_tests, evidence=evidence, smoke=args.smoke,
                       production_only=args.production_only)
    if args.json:
        print(json.dumps({"checks": checks}, indent=2))
    else:
        for check in checks:
            print(f'{check["status"]:6} {check["check"]}  {check["detail"]}')
    if any(c["status"] == "FAIL" for c in checks):
        return 1
    # PATH lookups are informational. Native execution is covered by the RPA attestation.
    if args.strict and any(c["status"] in ("MANUAL", "SKIP") for c in checks
                           if c["check"] not in ("UiRobot", "UiPath.Executor", "Automation.Bot.Agent")):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
