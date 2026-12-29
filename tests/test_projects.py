import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from video_worker import app, credentials, planning, production, projects, quality, research, workflow, youtube
from video_worker.queue import Store


class SeparateProjects(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.first = Store(self.root / "first.db")
        self.second = Store(self.root / "second.db")

    def test_no_credential_fallback(self):
        for second, expected in [(False, "GEMINI_API_KEY"), (True, "GEMINI_SECONDARY_API_KEY")]:
            with patch.object(projects, "is_second", return_value=second), \
                    patch.dict(os.environ, {}, clear=True), \
                    patch.object(credentials.keyring, "get_password", return_value=None) as vault:
                self.assertIsNone(credentials.get_secret("GEMINI_API_KEY"))
                vault.assert_called_once_with(credentials.SERVICE, expected)

    def test_independent_limits_and_pause(self):
        for store in (self.first, self.second):
            for topic in ("Flight", "Water", "Glaciers", "Printing"):
                store.add(topic)
        model = "gemini-3.8-flash-lite-tts"
        for store, folder in ((self.first, projects.ROOT), (self.second, projects.SECOND)):
            cfg = json.loads((folder / "automation.json").read_text())
            limits = cfg["providers"]["gemini"][model]
            self.assertEqual(cfg["daily_videos"], 3)
            self.assertEqual(planning.remaining(store, 3), 3)
            self.assertFalse(planning.settings(store)["paused"])
            for _ in range(3):
                store.quota("gemini", model, 500, limits)
                ident = store.claim()
                self.assertTrue(ident)
                store.transition(ident, "FAILED", error="test failure")
            self.assertIsNone(store.claim())
            with self.assertRaisesRegex(ValueError, "quota"):
                store.quota("gemini", model, 1, limits)
            planning.update_settings(store, {"paused": True})

    def test_separate_stories_and_no_paid_drafting_for_starter_batch(self):
        with patch.object(app, "ROOT", self.root), patch.object(projects, "is_second", return_value=True), \
                patch.object(research, "is_second", return_value=True), \
                patch.object(workflow.news, "discover") as fetch:
            self.assertEqual(workflow.discover(self.second)["reason"], "pending_production")
            fetch.assert_not_called()
            self.assertEqual(research.refill(store=self.second), [])
            self.assertEqual(len(self.second.list()), 3)
            for row in self.second.list():
                self.assertFalse(quality.preview(json.loads(row["brief"]))["review_notes"])
        self.assertFalse(self.first.list())

    def test_same_article_only_belongs_to_one_worker(self):
        for path in ("one", "two", "three"):
            with patch.object(projects, "is_second", return_value=False):
                first = projects.owns_article("https://www.bbc.com/news/articles/" + path)
            with patch.object(projects, "is_second", return_value=True):
                self.assertNotEqual(first, projects.owns_article(
                    "https://www.bbc.co.uk/news/articles/" + path + "/?from=rss"))

    def test_shared_render_lock_and_private_stage_markers(self):
        with patch.object(projects, "ROOT", self.root), patch.object(app, "ROOT", self.root / "output"):
            with production.exclusive():
                with patch.object(projects, "is_second", return_value=True), \
                        patch.object(app, "ROOT", self.root / "project2" / "output"):
                    with self.assertRaises(OSError), production.exclusive():
                        self.fail("second batch overlapped")
                    with production.exclusive(app.ROOT / "daily.lock"):
                        self.assertEqual(projects.machine_lock(app.ROOT, "render.lock"),
                                         self.root / "output" / "render.lock")

    def test_channel_calendar_only_reads_reserved_times(self):
        second = self.root / "project2"
        with patch.object(projects, "ROOT", self.root), patch.object(projects, "SECOND", second):
            a = Store(self.root / "output" / "content.sqlite3")
            b = Store(second / "output" / "content.sqlite3")
            ident = a.add("Calendar")
            with a.db() as db:
                db.execute("UPDATE content SET publish_at=? WHERE id=?", ("2099-01-01T13:00:00+05:30", ident))
            self.assertEqual([slot.hour for slot in youtube.other_release_times(b)], [13])
            self.assertEqual(youtube.other_release_times(a), [])
            self.assertFalse(b.list())
            with a.db() as db:
                db.execute("UPDATE content SET status='CANCELLED' WHERE id=?", (ident,))
            self.assertEqual(youtube.other_release_times(b), [])
            with youtube.upload_lock(a), patch.object(projects, "is_second", return_value=True):
                with self.assertRaises(OSError), youtube.upload_lock(b):
                    self.fail("overlapping channel requests")
