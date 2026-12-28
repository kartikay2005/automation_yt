import json
import os
import tempfile
import time
import unittest
import wave
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from http.server import ThreadingHTTPServer
from video_worker import app


class JobApiTest(unittest.TestCase):
    def test_interrupted_voice_generation_does_not_cache_partial_audio(self):
        with tempfile.TemporaryDirectory() as folder:
            ident = "a" * 32
            def interrupted(script, path, seconds, demo):
                path.write_bytes(b"partial")
                raise RuntimeError("Interrupted")
            def valid_voice(script, path, seconds, demo):
                with wave.open(str(path), "wb") as audio:
                    audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                    audio.writeframes(b"\0\0" * 16000)
            def render(script, voice, output, seconds):
                output.write_bytes(b"v" * 2000)
            with patch.object(app, "ROOT", Path(folder)), \
                 patch.object(app, "make_voice", side_effect=interrupted):
                app.JOBS[ident] = {"job_id": ident, "status": "running"}
                app.run_job(ident, "test", 10, demo=True)
                self.assertEqual(app.JOBS[ident]["status"], "failed")
                self.assertFalse((Path(folder) / ident / "narration.wav").exists())
                self.assertTrue((Path(folder) / ident / "script.json").exists())
            with patch.object(app, "ROOT", Path(folder)), \
                 patch.object(app, "make_script", side_effect=AssertionError("script regenerated")), \
                 patch.object(app, "make_voice", side_effect=valid_voice), \
                 patch.object(app, "render", side_effect=render):
                app.run_job(ident, "test", 10, demo=True)
                self.assertEqual(app.JOBS[ident]["status"], "ready")
                self.assertTrue((Path(folder) / ident / "narration.wav").exists())
            app.JOBS.pop(ident, None)

    def test_demo_job_and_download(self):
        with tempfile.TemporaryDirectory() as folder:
            previous_root = app.ROOT
            previous_demo = os.environ.get("VIDEO_DEMO_MODE")
            app.ROOT = Path(folder)
            os.environ["VIDEO_DEMO_MODE"] = "1"
            server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                request = Request(base + "/jobs", data=b'{"topic":"How habits form","seconds":10}',
                                  headers={"Content-Type": "application/json"}, method="POST")
                with urlopen(request, timeout=5) as response:
                    self.assertEqual(response.status, 202)
                    job_id = json.load(response)["job_id"]
                deadline = time.monotonic() + 40
                while True:
                    with urlopen(base + "/jobs/" + job_id, timeout=5) as response:
                        status = json.load(response)
                    if status["status"] != "running" or time.monotonic() > deadline:
                        break
                    time.sleep(0.2)
                self.assertEqual(status["status"], "ready", status)
                with urlopen(base + status["video_url"], timeout=5) as response:
                    self.assertEqual(response.headers["Content-Type"], "video/mp4")
                    self.assertGreater(len(response.read()), 1000)
                with patch("video_worker.app.make_script", side_effect=AssertionError("script request repeated")), \
                     patch("video_worker.app.make_voice", side_effect=AssertionError("voice request repeated")), \
                     patch("video_worker.app.render", side_effect=AssertionError("render repeated")):
                    app.run_job(job_id, "How habits form", 10, demo=True)
                self.assertEqual(app.JOBS[job_id]["status"], "ready")
                with self.assertRaises(HTTPError) as invalid:
                    urlopen(base + "/jobs/../../README.md", timeout=5)
                self.assertEqual(invalid.exception.code, 404)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)
                app.ROOT = previous_root
                if previous_demo is None:
                    os.environ.pop("VIDEO_DEMO_MODE", None)
                else:
                    os.environ["VIDEO_DEMO_MODE"] = previous_demo


if __name__ == "__main__":
    unittest.main()
