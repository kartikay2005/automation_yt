import tempfile
import unittest
import json
import sqlite3
import wave
from pathlib import Path
from unittest.mock import patch, MagicMock

from video_worker import backlog, planning, publishing, youtube
from video_worker.queue import Store


class Phase2BTests(unittest.TestCase):
    def test_rss_leads_persist_without_entering_production(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / "test.db")
            lead = {"title": "A discovery in science", "url": "https://example.org/item",
                    "published_utc": "2026-01-01T00:00:00+00:00"}
            self.assertEqual(len(backlog.add_leads(store, [lead, lead], "science")), 1)
            self.assertEqual(len(backlog.list_leads(Store(store.path))), 1)
            self.assertEqual(backlog.list_leads(store)[0]["status"], "RESEARCH_REQUIRED")
            self.assertEqual(store.list(), [])
            self.assertEqual(backlog.add_leads(store, [lead]), [])

    def test_queue_notes_once_with_transaction(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / "test.db")
            lead = {"title": "A discovery in science", "url": "https://example.org/item",
                    "published_utc": "2026-01-01T00:00:00+00:00"}
            lead_id = backlog.add_leads(store, [lead], "science")[0]
            notes = json.loads(Path("example-notes.json").read_text(encoding="utf-8"))["brief"]
            notes["category"] = "science"
            ident = backlog.queue_with_notes(store, lead_id, notes)
            self.assertEqual(json.loads(store.get(ident)["brief"]), notes)
            self.assertEqual(backlog.list_leads(store)[0]["status"], "QUEUED")
            with self.assertRaises(ValueError):
                backlog.queue_with_notes(store, lead_id, notes)
            self.assertEqual(len(store.list()), 1)

    def test_package_has_scene_captions_and_manifest(self):
        from video_worker.package import write_package, verify_package
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for name in ("video.mp4", "script.json", "thumbnail.png", "quality.json"):
                (folder / name).write_text("fixture", encoding="utf-8")
            with wave.open(str(folder / "narration.wav"), "wb") as audio:
                audio.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
                audio.writeframes(b"\0\0" * 8000 * 4)
            script = {"title": "Test", "scenes": [
                {"caption": "First caption", "narration": "First spoken test sentence."},
                {"caption": "Second caption", "narration": "Second spoken test sentence."}]}
            write_package(folder, script, {"technical_pass": True}, "test")
            self.assertIn("First caption", (folder / "captions.srt").read_text(encoding="utf-8"))
            manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
            self.assertTrue(manifest["review_required"])
            self.assertEqual(manifest["artifacts"]["video.mp4"], "video.mp4")
            storyboard = json.loads((folder / "storyboard.json").read_text(encoding="utf-8"))
            self.assertEqual(len(storyboard["scenes"]), 2)
            self.assertEqual(storyboard["scenes"][0]["start_seconds"], 0)
            verify_package(folder)
            (folder / "production.json").write_text("changed", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "integrity"):
                verify_package(folder)

    @patch.dict("os.environ", {"WORLD_IN_CONTEXT_YOUTUBE": "0"})
    def test_youtube_entry_points_are_disabled(self):
        with patch("video_worker.youtube.access_token", side_effect=AssertionError("network")):
            for operation in (lambda: youtube.authorize("unused"),
                              lambda: youtube.upload(None, "unused", True),
                              lambda: youtube.reconcile(None, "unused", True),
                              lambda: youtube.statistics(None),
                              publishing.publish_authorized):
                with self.assertRaisesRegex(RuntimeError, "disabled"):
                    operation()

    def test_production_settings_persist_and_limit_forecast(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / "test.db")
            for topic in ("Origins of the telescope", "Volcanic eruptions", "Ancient ocean trade",
                          "The mathematics of music"):
                store.add(topic)
            planning.update_settings(store, {"mode": "assisted", "daily_videos": 2,
                                             "niches": ["Science", "science"]})
            self.assertEqual(planning.settings(Store(store.path))["niches"], ["science"])
            plan = planning.forecast(store)
            self.assertEqual(len(plan), 4)
            self.assertEqual(plan[0]["date"], plan[1]["date"])
            self.assertNotEqual(plan[1]["date"], plan[2]["date"])
            with self.assertRaises(ValueError):
                planning.update_settings(store, {"daily_videos": 4})

    def test_assisted_mode_does_not_refill_and_pause_stops_claims(self):
        from video_worker import production, research
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / "test.db")
            ident = store.add("A queued production topic")
            planning.update_settings(store, {"mode": "assisted", "paused": True})
            with patch("video_worker.research.default_store", return_value=store):
                self.assertEqual(research.refill(), [])
            with patch("video_worker.production.default_store", return_value=store), \
                 patch("video_worker.production.exclusive") as lock:
                lock.return_value.__enter__.return_value = None
                self.assertIsNone(production.process_one())
            self.assertEqual(store.get(ident)["status"], "PENDING")

    def test_usage_attribution_persists_without_affecting_limits(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / "test.db")
            limits = dict(day_requests=2, month_requests=5, day_characters=100, month_characters=200)
            store.quota("test", "free", 10, limits, content_id="first")
            store.quota("test", "free", 20, limits, content_id="second")
            self.assertEqual(Store(store.path).job_usage("first")[0]["characters"], 10)
            with self.assertRaisesRegex(ValueError, "quota"):
                store.quota("test", "free", 1, limits, content_id="first")

    def test_existing_usage_ledger_migrates_without_losing_records(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.db"
            db = sqlite3.connect(path)
            with db:
                db.execute("CREATE TABLE usage (id INTEGER PRIMARY KEY, provider TEXT, model TEXT, at TEXT, characters INTEGER)")
                db.execute("INSERT INTO usage VALUES (1, 'test', 'free', '2026-01-01', 5)")
            db.close()
            store = Store(path)
            self.assertEqual(store.usage()[0]["characters"], 5)
            self.assertEqual(store.job_usage("unknown"), [])

    def test_source_search_is_persisted_without_verifying_claims(self):
        from video_worker import sources
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / "test.db")
            lead = {"title": "A discovery in science", "url": "https://example.org/item",
                    "published_utc": "2026-01-01T00:00:00+00:00"}
            ident = backlog.add_leads(store, [lead], "science")[0]
            payload = {"query": {"pages": {"123": {"title": "Science",
                       "fullurl": "https://en.wikipedia.org/wiki/Science"}}}}
            response = MagicMock()
            response.__enter__.return_value.read.return_value = json.dumps(payload).encode()
            with patch.dict("os.environ", {"WIKIMEDIA_USER_AGENT": "Example/1.0 (contact@example.org)"}), \
                 patch("video_worker.sources.urlopen", return_value=response):
                found = sources.collect(store, ident)
            self.assertEqual(found[0]["title"], "Science")
            self.assertEqual(sources.list_candidates(Store(store.path), ident), found)
            self.assertEqual(backlog.list_leads(store)[0]["status"], "RESEARCH_REQUIRED")
            self.assertEqual(store.list(), [])

    def test_stage_is_persistent_and_recovery_keeps_cache_state(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / "test.db")
            ident = store.add("A unique stage recovery subject")
            self.assertEqual(store.claim(), ident)
            store.record_stage(ident, "SCRIPTING")
            store.record_stage(ident, "GENERATING_AUDIO")
            self.assertEqual(Store(store.path).get(ident)["stage"], "GENERATING_AUDIO")
            self.assertEqual(store.logs(ident)[0]["detail"], "GENERATING_AUDIO")
            store.recover()
            self.assertEqual(store.get(ident)["status"], "PENDING")
            self.assertEqual(store.get(ident)["stage"], "GENERATING_AUDIO")
            with self.assertRaises(ValueError):
                store.record_stage(ident, "RENDERING")

    def test_active_cancellation_survives_restart_and_stops_at_stage_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / "test.db")
            ident = store.add("A unique cancellation subject")
            store.claim()
            store.record_stage(ident, "SCRIPTING")
            store.request_cancel(ident)
            store.request_cancel(ident)
            self.assertEqual(sum(e["event"] == "CANCEL_REQUESTED" for e in store.logs(ident)), 1)
            self.assertTrue(store.get(ident)["cancel_requested"])
            with self.assertRaisesRegex(RuntimeError, "Cancellation"):
                store.record_stage(ident, "GENERATING_AUDIO")
            Store(store.path).recover()
            self.assertEqual(store.get(ident)["status"], "CANCELLED")
            self.assertIsNone(store.claim())

    def test_cancellation_wins_over_ready_transition(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / "test.db")
            ident = store.add("A unique packaging cancellation subject")
            for state in ("GENERATING", "RENDERING", "VALIDATING"):
                store.transition(ident, state)
            store.request_cancel(ident)
            store.transition(ident, "READY_FOR_REVIEW", title="Not ready")
            self.assertEqual(store.get(ident)["status"], "CANCELLED")
            self.assertIsNone(store.get(ident)["title"])

    def test_cancel_during_script_stops_production_before_narration(self):
        from video_worker import app, production
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = Store(root / "test.db")
            ident = store.add("A production cancellation scenario")
            def create_script(topic, seconds, demo):
                store.request_cancel(ident)
                return {"title": "test", "character_name": "Narrator", "scenes": [
                    {"beat": "hook", "setting": "bedroom", "action": "wake", "expression": "tired",
                     "prop": "clock", "caption": "Test", "narration": "This is a test sentence."}]}
            with patch("video_worker.production.default_store", return_value=store), \
                 patch("video_worker.production.config", return_value={"daily_videos": 3}), \
                 patch.object(app, "ROOT", root), \
                 patch.object(app, "make_script", side_effect=create_script), \
                 patch.object(app, "validate_script"), \
                 patch.object(app, "make_voice", side_effect=AssertionError("Narration was called")):
                result = production.process_one(demo=True)
            self.assertEqual(result["status"], "CANCELLED")
            self.assertTrue((root / ident / "script.json").exists())
            self.assertFalse((root / ident / "narration.wav").exists())
            app.JOBS.pop(ident, None)

    def test_daily_summary_counts_events_and_storage(self):
        from video_worker.summary import daily_summary
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = Store(root / "queue.db")
            ident = store.add("A production report test")
            for state in ("GENERATING", "RENDERING", "VALIDATING", "READY_FOR_REVIEW"):
                store.transition(ident, state)
            report = daily_summary(store, root)
            self.assertEqual(report["videos_ready_today"], 1)
            self.assertEqual(report["awaiting_review"], 1)
            self.assertGreater(report["output_bytes"], 0)
