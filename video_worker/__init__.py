"""Shared video production worker for RPA clients."""

import subprocess
import sys

NO_CONSOLE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _prime_windows_version():
    """Keep Python's fallback 'cmd /c ver' probe windowless on pythonw startup."""
    import platform
    # keyring consults platform.uname at import time. Warm its cache before
    # any worker threads start, then immediately restore normal subprocess use.
    original = subprocess.check_output

    def quiet_probe(*args, **kwargs):
        kwargs["creationflags"] = kwargs.get("creationflags", 0) | NO_CONSOLE
        return original(*args, **kwargs)

    try:
        subprocess.check_output = quiet_probe
        platform.uname()
    finally:
        subprocess.check_output = original


def prepare_keyring():
    if sys.platform == "win32" and sys.executable.lower().endswith("pythonw.exe"):
        _prime_windows_version()
