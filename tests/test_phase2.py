import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import MagicMock, patch
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.request import Request, urlopen
from video_worker.queue import Store
from video_worker.youtube import schedule_utc, display_ist, upload
from video_worker import quality, youtube
from video_worker.phase2 import API, action
from video_worker.storyboard import validate_notes

class QueueTests(unittest.TestCase):
    def setUp(self):
        self.youtube_guard = patch("video_worker.youtube.publishing_disabled")
        self.youtube_guard.start()
        self.addCleanup(self.youtube_guard.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name)/"queue.db")
    def tearDown(self):
        self.tmp.cleanup()
    def test_persistence_duplicates_and_claim(self):
        ident = self.store.add("The Berlin Wall opens")
        with self.assertRaises(ValueError):
            self.store.add("the berlin wall opens")
        self.store.add("The history of ocean navigation")
        with ThreadPoolExecutor(max_workers=8) as pool:
            claims = list(pool.map(lambda _: self.store.claim(), range(8)))
        self.assertEqual([c for c in claims if c], [ident])
        reopened = Store(self.store.path)
        reopened.recover()
        self.assertEqual(reopened.get(ident)["status"], "PENDING")

    def test_concurrent_retry_only_requeues_once(self):
        ident = self.store.add("Concurrent retry test topic")
        self.store.transition(ident, "GENERATING")
        self.store.transition(ident, "FAILED", error="test")
        def retry(_):
            try:
                self.store.retry(ident)
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(retry, range(4)))
        self.assertEqual(results.count(True), 1)
        self.assertEqual(self.store.get(ident)["retries"], 1)
    def test_state_and_upload_guard(self):
        ident = self.store.add("A historical topic")
        with self.assertRaises(ValueError):
            self.store.transition(ident, "APPROVED")
        with self.assertRaises(ValueError):
            upload(self.store, ident, authorize_upload=True)
    def test_quota_persists(self):
        limits = dict(day_requests=1, month_requests=2, day_characters=20, month_characters=40)
        self.store.quota("test","free",10,limits)
        with self.assertRaises(ValueError):
            Store(self.store.path).quota("test","free",1,limits)
        self.store.provider_failure("test","HTTP 401")
        self.assertTrue(self.store.health()[0]["blocked_until"])
    def test_ist_conversion(self):
        stamp = schedule_utc("2027-01-01T18:00:00")
        self.assertEqual(stamp, "2027-01-01T12:30:00+00:00")
        self.assertEqual(display_ist(stamp), "2027-01-01T18:00:00+05:30")
    def test_incomplete_video_rejected(self):
        path = Path(self.tmp.name)/"video.mp4"
        path.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            quality.validate(path, {})
    def test_script_repetition_rejected(self):
        with self.assertRaises(ValueError):
            quality.script_checks({"scenes":[{"narration":"Repeat the same words"}]*2})
    def test_http_queue_and_review_guard(self):
        with patch("video_worker.phase2.default_store", return_value=self.store):
            server = ThreadingHTTPServer(("127.0.0.1", 0), API)
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                req = Request(base+"/jobs", data=json.dumps({"topic":"A unique test topic"}).encode(),
                              headers={"Content-Type":"application/json"}, method="POST")
                with urlopen(req) as response:
                    ident = json.load(response)["id"]
                with urlopen(base+"/jobs/"+ident) as response:
                    row = json.load(response)
                self.assertEqual(row["status"], "PENDING")
                self.assertNotIn("upload_session", row)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()
    def test_auth_failure_opens_circuit(self):
        self.store.provider_failure("gemini", "Provider returned HTTP 401")
        limits = dict(day_requests=3, month_requests=5, day_characters=100, month_characters=200)
        with self.assertRaisesRegex(ValueError, "circuit"):
            self.store.quota("gemini", "free", 1, limits)
    def test_source_notes_require_valid_references(self):
        notes = json.loads(Path("example-notes.json").read_text(encoding="utf-8"))["brief"]
        validate_notes(notes)
        notes["facts"][0]["source"] = 99
        with self.assertRaisesRegex(ValueError, "source index"):
            validate_notes(notes)

    def approved_job(self):
        ident = self.store.add("A test of publishing controls")
        for state in ("GENERATING", "RENDERING", "VALIDATING", "READY_FOR_REVIEW"):
            self.store.transition(ident, state)
        self.store.transition(ident, "APPROVED", approved=1)
        return ident

    def test_schedule_change_revokes_authorization(self):
        ident = self.approved_job()
        self.store.schedule(ident, "2099-01-01T12:00:00+00:00")
        self.store.authorize_schedule(ident)
        self.store.schedule(ident, "2099-01-02T12:00:00+00:00")
        with self.assertRaisesRegex(ValueError, "authorization"):
            self.store.begin_upload(ident, False, "2099-01-02T12:00:00+00:00")
        self.store.authorize_schedule(ident)
        with self.assertRaisesRegex(ValueError, "authorization"):
            self.store.begin_upload(ident, False, "2099-01-01T12:00:00+00:00")
        self.store.begin_upload(ident, False, "2099-01-02T12:00:00+00:00")
        with self.assertRaises(ValueError):
            self.store.schedule(ident, "2099-01-03T12:00:00+00:00")

    def test_confirmation_for_stale_schedule_is_rejected(self):
        ident = self.approved_job()
        current = "2099-01-02T12:00:00+00:00"
        self.store.schedule(ident, current)
        with patch("video_worker.phase2.default_store", return_value=self.store):
            with self.assertRaisesRegex(ValueError, "schedule changed"):
                action(ident, "authorize-schedule", {
                    "authorize_publication": True, "time": "2099-01-01T12:00:00+00:00"})
            with self.assertRaisesRegex(ValueError, "authorization"):
                self.store.begin_upload(ident, False, current)
            action(ident, "authorize-schedule", {"authorize_publication": True, "time": current})
        self.store.begin_upload(ident, False, current)

    def test_upload_recovery_waits_for_an_active_upload(self):
        ident = self.approved_job()
        with youtube.upload_lock(self.store):
            self.store.begin_upload(ident, True, None)
            self.store.recover()
            youtube.recover_interrupted_uploads(self.store)
            self.assertEqual(self.store.get(ident)["status"], "UPLOADING")
        youtube.recover_interrupted_uploads(self.store)
        self.assertEqual(self.store.get(ident)["status"], "FAILED")

    def test_scheduled_upload_requires_separate_authorization(self):
        ident = self.approved_job()
        self.store.schedule(ident, "2099-01-01T12:00:00+00:00")
        with patch("video_worker.youtube.access_token", side_effect=AssertionError("Network called")):
            # Supply a script so the upload guard can be tested without network access.
            script = Path(self.tmp.name) / "script.json"
            script.write_text("{}", encoding="utf-8")
            with self.store.db() as db:
                db.execute("UPDATE content SET script_path=? WHERE id=?", (str(script), ident))
            with patch("video_worker.quality.validate"):
                with self.assertRaisesRegex(ValueError, "authorization"):
                    upload(self.store, ident, authorize_upload=True, private_test=False)

    def test_source_note_generation_mocked(self):
        from video_worker import storyboard
        notes = json.loads(Path("example-notes.json").read_text(encoding="utf-8"))["brief"]
        scenes = [
            {"visual": "document", "headline": "A historical event", "body": "Source context",
             "marker": "CONTEXT", "narration": f"Source note {i}.", "source": 0}
            for i in range(4)
        ]
        response = {"candidates": [{"content": {"parts": [{"text": json.dumps({"scenes": scenes})}]}}]}
        with patch("video_worker.credentials.get_secret", return_value="test"), \
             patch("video_worker.budget.reserve") as reserve, \
             patch("video_worker.app._post", return_value=json.dumps(response)) as post:
            result = storyboard.generate(notes)
        self.assertEqual(result["scenes"], scenes)
        self.assertEqual(result["sources"], notes["sources"])
        reserve.assert_called_once()
        post.assert_called_once()

    def test_review_is_bound_to_artifacts_and_metadata(self):
        ident = self.store.add("Review artifact verification")
        for state in ("GENERATING", "RENDERING", "VALIDATING", "READY_FOR_REVIEW"):
            self.store.transition(ident, state)
        paths = {}
        for field in ("script_path", "video_path", "thumbnail_path"):
            path = Path(self.tmp.name) / field
            path.write_bytes(b"original")
            paths[field] = str(path)
        with self.store.db() as db:
            db.execute("UPDATE content SET script_path=?,video_path=?,thumbnail_path=? WHERE id=?",
                       (*paths.values(), ident))
        with self.assertRaises(ValueError):
            self.store.verify_review(ident)
        self.store.approve(ident)
        self.store.verify_review(ident)
        Path(paths["video_path"]).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "human review"):
            self.store.verify_review(ident)
        self.store.approve(ident)
        with self.store.db() as db:
            db.execute("UPDATE content SET title='Changed' WHERE id=?", (ident,))
        with self.assertRaisesRegex(ValueError, "human review"):
            self.store.verify_review(ident)

    def reviewed_upload_fixture(self, topic, approve=True):
        ident = self.store.add(topic)
        for state in ("GENERATING", "RENDERING", "VALIDATING"):
            self.store.transition(ident, state)
        paths = {}
        for field, contents in (("script_path", b"{}"), ("video_path", b"video"),
                                ("thumbnail_path", b"thumbnail")):
            path = Path(self.tmp.name) / field
            path.write_bytes(contents)
            paths[field] = str(path)
        self.store.transition(ident, "READY_FOR_REVIEW", **paths, title="Test")
        if approve:
            self.store.approve(ident)
        return ident

    def test_publish_now_needs_specific_confirmation(self):
        ident = self.reviewed_upload_fixture("Immediate release", approve=False)
        self.store.schedule(ident, "2099-01-01T12:00:00+00:00")
        with patch("video_worker.phase2.default_store", return_value=self.store), \
             patch("video_worker.quality.validate"), patch("video_worker.youtube.access_token", return_value="test"), \
             patch("video_worker.youtube.request") as request, patch("video_worker.youtube.send_chunks") as send:
            preview = action(ident, "preview-now", {})
            data = dict(preview, reviewed=True, authorize_upload=True, authorize_publication=True, publish_now=True)
            for change in ({"reviewed":False}, {"authorize_upload":False}, {"authorize_publication":False},
                           {"publish_now":False}, {"fingerprint":"changed"}, {"time":"wrong"}):
                with self.assertRaises(ValueError):
                    action(ident, "publish-now", {**data, **change})
            with self.assertRaises(ValueError):
                action(ident, "approve-schedule", data)
            request.assert_not_called()
            self.assertEqual(self.store.get(ident)["status"], "READY_FOR_REVIEW")
            request.return_value.__enter__.return_value.headers = {"Location":"https://example.invalid/session"}
            send.return_value = {"id":"example","status":{"privacyStatus":"public"}}
            row = action(ident, "publish-now", data)
            self.assertEqual(row["status"], "PUBLISHED")
            self.assertIsNone(row["publish_at"])
            status = json.loads(request.call_args.args[1])["status"]
            self.assertEqual(status["privacyStatus"], "public")
            self.assertNotIn("publishAt", status)
            with self.assertRaises(ValueError):
                action(ident, "publish-now", data)
            send.assert_called_once()

    def test_immediate_requires_public_response(self):
        for status in ({}, {"privacyStatus":"private"}, {"privacyStatus":"unlisted"}):
            state, warning = youtube.release_status({"status":status}, None, immediate=True)
            self.assertEqual(state, "UPLOAD_UNVERIFIED")
            self.assertTrue(warning)

    def test_mixed_audience_slots(self):
        from datetime import datetime
        ident = self.reviewed_upload_fixture("Future edition")
        current = datetime.fromisoformat("2099-01-01T12:01:00+05:30")
        def slot():
            return display_ist(youtube.release_preview(self.store, ident, current)["time"])
        self.assertEqual(slot(), "2099-01-01T19:00:00+05:30")
        self.store.schedule(self.store.add("Evening story"), schedule_utc(slot()))
        self.assertEqual(slot(), "2099-01-01T22:30:00+05:30")
        self.store.schedule(self.store.add("Midnight news"), schedule_utc(slot()))
        self.assertEqual(slot(), "2099-01-02T13:00:00+05:30")

    def test_combined_approval(self):
        ident = self.reviewed_upload_fixture("One confirmation")
        with patch("video_worker.phase2.default_store", return_value=self.store), \
             patch("video_worker.quality.validate"), patch("video_worker.youtube.access_token", return_value="test"), \
             patch("video_worker.youtube.request") as request, patch("video_worker.youtube.send_chunks") as send:
            preview = action(ident, "suggest-release", {})
            data = dict(preview, reviewed=True, authorize_upload=True, authorize_publication=True)
            for change in ({"reviewed":False}, {"authorize_upload":False}, {"authorize_publication":False},
                           {"fingerprint":"changed"}, {"time":"wrong"}):
                with self.assertRaises(ValueError):
                    action(ident, "approve-schedule", {**data, **change})
            request.assert_not_called()
            request.return_value.__enter__.return_value.headers = {"Location":"https://example.invalid/session"}
            send.return_value = {"id":"example","status":{"privacyStatus":"private","publishAt":preview["time"]}}
            self.assertEqual(action(ident, "approve-schedule", data)["status"], "SCHEDULED")
            with self.assertRaises(ValueError):
                action(ident, "approve-schedule", data)
            send.assert_called_once()

    def test_missing_or_wrong_release_not_confirmed(self):
        for status in ({}, {"privacyStatus":"private","publishAt":"2099-01-01T13:00:00Z"}):
            state, warning = youtube.release_status({"status":status}, "2099-01-01T12:00:00+00:00")
            self.assertEqual(state, "UPLOAD_UNVERIFIED")
            self.assertTrue(warning)

    def test_authorized_scheduled_upload_mocked(self):
        ident = self.reviewed_upload_fixture("Scheduled upload integration test")
        self.store.schedule(ident, "2099-01-01T12:00:00+00:00")
        self.store.authorize_schedule(ident)
        response = MagicMock()
        response.__enter__.return_value.headers = {"Location": "https://example.invalid/session"}
        with patch("video_worker.quality.validate"), \
             patch("video_worker.youtube.access_token", return_value="test"), \
             patch("video_worker.youtube.request", return_value=response) as request, \
             patch("video_worker.youtube.send_chunks", return_value={"id":"test-id", "status":{
                 "privacyStatus":"private", "publishAt":"2099-01-01T12:00:00Z"}}):
            self.assertEqual(upload(self.store, ident, True, False), "test-id")
        metadata = json.loads(request.call_args.args[1])
        self.assertEqual(metadata["status"]["publishAt"], "2099-01-01T12:00:00+00:00")
        self.assertEqual(self.store.get(ident)["status"], "SCHEDULED")

    def test_authorized_upload_defaults_to_private_mocked(self):
        ident = self.reviewed_upload_fixture("Private video integration test")
        self.store.schedule(ident, "2099-01-01T12:00:00+00:00")
        response = MagicMock()
        response.__enter__.return_value.headers = {"Location": "https://example.invalid/session"}
        with patch("video_worker.quality.validate"), \
             patch("video_worker.youtube.access_token", return_value="test"), \
             patch("video_worker.youtube.request", return_value=response) as request, \
             patch("video_worker.youtube.send_chunks", return_value={"id":"test-id"}):
            self.assertEqual(upload(self.store, ident, authorize_upload=True), "test-id")
        metadata = json.loads(request.call_args.args[1])
        self.assertEqual(metadata["status"]["privacyStatus"], "private")
        self.assertNotIn("publishAt", metadata["status"])
        self.assertEqual(self.store.get(ident)["status"], "PRIVATE_UPLOADED")

if __name__ == "__main__":
    unittest.main()
