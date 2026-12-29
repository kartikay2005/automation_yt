import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from video_worker import daily


class BackgroundTests(unittest.TestCase):
    def test_idle_poll_stops_before_importing_production_or_launching_children(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "rpa"
            folder.mkdir()
            for mode in daily.STAGES:
                (folder / f"scheduled-{mode}.json").write_text(json.dumps({"cycle_utc":"2026-12-29"}))
            code = """
import sys
def audit(event, args):
    if event == 'subprocess.Popen':
        raise AssertionError('Unexpected program during idle check')
sys.addaudithook(audit)
from video_worker import daily
daily.now = lambda: '2026-12-29T12:00:00'
daily.main()
assert 'video_worker.app' not in sys.modules
"""
            subprocess.run([sys.executable, "-c", code], check=True, timeout=20,
                           env={**os.environ, "VIDEO_OUTPUT_DIR":tmp},
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    @unittest.skipUnless(sys.platform == "win32", "Windows console flags")
    def test_pythonw_startup_and_ffmpeg(self):
        code = """
import subprocess
original = subprocess.check_output
class Traced(subprocess.Popen):
    def __init__(self, command, *args, **kw):
        assert kw.get('creationflags',0) & subprocess.CREATE_NO_WINDOW or (
            kw.get('startupinfo') and kw['startupinfo'].dwFlags & subprocess.STARTF_USESHOWWINDOW
            and kw['startupinfo'].wShowWindow == subprocess.SW_HIDE), 'Unexpected console'
        super().__init__(command,*args,**kw)
subprocess.Popen = Traced
from video_worker import phase3, workflow, quality
assert subprocess.check_output is original
subprocess.run([quality.ffmpeg(), '-version'], capture_output=True, check=True,
               creationflags=quality.NO_CONSOLE)
"""
        subprocess.run([str(Path(sys.executable).with_name("pythonw.exe")), "-c", code],
                       check=True, capture_output=True, timeout=30,
                       creationflags=subprocess.CREATE_NO_WINDOW)
