import json
import importlib
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from video_worker.phase3 import DashboardAPI
from video_worker.queue import Store


class DashboardTests(unittest.TestCase):
    def test_pending_story_preview_is_read_only(self):
        from video_worker.briefs import HISTORY_SCRIPT
        ident = self.store.add("A preview", brief=HISTORY_SCRIPT)
        before = self.store.get(ident)
        with patch("video_worker.phase3.default_store", return_value=self.store), \
             patch("video_worker.app._post") as request, urlopen(self.base + "/jobs/" + ident + "/preview") as response:
            self.assertEqual(response.headers["Content-Type"], "image/jpeg")
            self.assertTrue(response.read().startswith(b"\xff\xd8"))
        request.assert_not_called()
        self.assertEqual(self.store.get(ident), before)

    def test_archived_voice_cut_is_hidden_and_cannot_be_approved(self):
        ident = self.store.add("Old narration")
        self.store.transition(ident, "CANCELLED", error="Archived Windows narration")
        keep = self.store.add("New edition")
        with urlopen(self.base + "/jobs") as response:
            self.assertEqual([row["id"] for row in json.load(response)], [keep])
        with self.assertRaises(ValueError):
            self.store.approve(ident)
        with self.assertRaises(ValueError):
            self.store.retry(ident)

    def test_logon_worker_without_console(self):
        with patch("sys.stderr", None), urlopen(self.base + "/dashboard/") as response:
            self.assertEqual(response.status, 200)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "test.db")
        self.patch = patch("video_worker.phase2.default_store", return_value=self.store)
        self.patch.start()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), DashboardAPI)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.patch.stop()
        self.tmp.cleanup()

    def test_assets_and_shared_queue(self):
        for path, content_type in (("/dashboard/", "text/html"), ("/dashboard/style.css", "text/css"),
                                   ("/dashboard/app.js", "text/javascript")):
            with urlopen(self.base + path) as response:
                self.assertEqual(response.headers.get_content_type(), content_type)
                self.assertIn("default-src", response.headers["Content-Security-Policy"])
                self.assertTrue(response.read())
        with urlopen(self.base + "/favicon.ico") as response:
            self.assertEqual(response.status, 204)
        ident = self.store.add("Synthetic dashboard test")
        with urlopen(self.base + "/jobs") as response:
            rows = json.load(response)
        self.assertEqual(rows[0]["id"], ident)
        self.assertNotIn("upload_session", rows[0])
        self.assertFalse(rows[0]["upload_pending"])

    def test_cross_origin_and_non_json_posts_rejected(self):
        for headers, code in (({"Origin": "https://example.com", "Content-Type": "application/json"}, 403),
                              ({"Content-Type": "text/plain"}, 415),
                              ({"Host": "example.com", "Content-Type": "application/json"}, 403)):
            req = Request(self.base + "/jobs", data=b'{"topic":"Synthetic test"}', headers=headers)
            with self.assertRaises(HTTPError) as error:
                urlopen(req)
            self.assertEqual(error.exception.code, code)
        self.assertEqual(self.store.list(), [])

    def test_json_post_uses_shared_api(self):
        req = Request(self.base + "/jobs", data=b'{"topic":"Synthetic test story"}',
                      headers={"Content-Type": "application/json", "Origin": self.base})
        with urlopen(req) as response:
            ident = json.load(response)["id"]
        self.assertEqual(self.store.get(ident)["status"], "PENDING")

    def test_research_uses_curated_suggestions(self):
        research = importlib.import_module("video_worker.research")
        with patch.object(research, "default_store", return_value=self.store):
            with urlopen(self.base + "/research") as response:
                rows = json.load(response)
        self.assertTrue(rows)
        self.assertTrue(all(row["source"] == "curated" for row in rows))

    def test_package_artifacts_available_only_inside_output_root(self):
        root = Path(self.tmp.name)
        ident = self.store.add("Synthetic package test")
        folder = root / ident
        folder.mkdir()
        (folder / "manifest.json").write_text('{"title":"test"}', encoding="utf-8")
        (folder / "captions.srt").write_text("test caption", encoding="utf-8")
        with self.store.db() as db:
            db.execute("UPDATE content SET video_path=? WHERE id=?", (str(folder / "video.mp4"), ident))
        with patch("video_worker.phase3.default_store", return_value=self.store), \
             patch("video_worker.app.ROOT", root):
            with urlopen(self.base + "/jobs/" + ident + "/manifest") as response:
                self.assertEqual(json.load(response)["title"], "test")
            with urlopen(self.base + "/jobs/" + ident + "/captions") as response:
                self.assertEqual(response.read().decode(), "test caption")
