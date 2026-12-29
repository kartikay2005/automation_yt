"""Automation 360 Python Script > Execute function. Uses only stdlib in the bot."""
import json
import os
import subprocess
from pathlib import Path


def run(mode="Preflight"):
    configured = os.getenv("WORLD_IN_CONTEXT_ROOT")
    root = Path(configured).resolve() if configured else Path(__file__).resolve().parent.parent
    if mode not in ("Preflight", "Generate", "Offline", "Research", "Report", "Maintain", "Publish"):
        raise ValueError("Unsupported workflow mode")
    runner = root / "rpa" / "Invoke-Workflow.ps1"
    command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(runner),
               "-Mode", "Generate" if mode == "Offline" else mode]
    if mode == "Offline":
        command.append("-Offline")
    process = subprocess.run(command, cwd=str(root), stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, timeout=7200,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        result = json.loads(process.stdout.decode("utf-8-sig"))
    except (ValueError, UnicodeError):
        raise RuntimeError("The local runner did not return a JSON report") from None
    if not isinstance(result, dict) or process.returncode or result.get("status") in ("failed", "quota_exhausted"):
        raise RuntimeError("Local workflow failed. Check the worker's review queue.")
    return json.dumps(result, separators=(",", ":"))
