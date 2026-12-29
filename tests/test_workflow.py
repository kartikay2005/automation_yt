import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from datetime import datetime, timedelta, timezone

from rpa import automation_anywhere
from video_worker import app, backlog, crosscheck, planning, production, research, workflow, youtube
from video_worker.briefs import editorial_story
from video_worker.milestones import EPISODES, FLIGHT
from video_worker.queue import Store, now


class WorkflowTests(unittest.TestCase):
    def test_news_preserves_last_two_monthly_calls_for_voice(self):
        a, _ = self.feeds()
        usage = [{"provider":"gemini", "day":now()[:7]+"-01", "requests":28, "characters":15000}]
        with patch.dict(os.environ, {"WORLD_IN_CONTEXT_AUTO_NEWS":"1"}), \
             patch.object(workflow.news, "discover", return_value={"leads":[a]}), \
             patch.object(self.store, "usage", return_value=usage), patch.object(app,"_post") as post:
            self.assertEqual(workflow.discover(self.store)["reason"], "preserve_narration_budget")
            post.assert_not_called()

    def test_daily_restarts_resume_once_and_reset_on_utc_day(self):
        from video_worker import daily
        folder = self.root / "rpa"
        with patch.object(daily, "now", return_value="2026-12-28T09:00:00") as clock, \
             patch.object(workflow, "run") as run:
            run.side_effect = [{"status": "research_required"}, OSError("busy")]
            with self.assertRaises(OSError):
                daily.cycle(self.store, folder)
            run.side_effect = None
            run.return_value = {"status": "empty"}
            daily.cycle(self.store, folder)
            daily.cycle(self.store, folder)
            self.assertEqual([c.args[0] for c in run.call_args_list],
                             ["Research", "Generate", "Generate", "Report"])
            clock.return_value = "2026-12-29T00:00:01"
            planning.update_settings(self.store, {"paused": True})
            daily.cycle(self.store, folder)
            self.assertEqual(run.call_count, 4)
            planning.update_settings(self.store, {"paused": False})
            daily.cycle(self.store, folder)
            self.assertEqual(run.call_count, 7)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / "content.sqlite3")
        for p in [patch.object(app, "ROOT", self.root),
                  patch("video_worker.credentials.active_key", return_value=None),
                  patch.dict(os.environ, {"WORLD_IN_CONTEXT_AUTO_NEWS": "0",
                                          "VOICE_PROVIDER": "gemini", "WIKIMEDIA_USER_AGENT": ""})]:
            p.start()
            self.addCleanup(p.stop)

    def test_new_scripts_render_and_cite_sources(self):
        for topic in EPISODES:
            script = editorial_story(topic)
            self.assertGreaterEqual(len({s["source"] for s in script["scenes"]}), 2)
            for i, scene in enumerate(script["scenes"], 1):
                frame = app.draw_editorial_frame(scene, .6, i, len(script["scenes"]), script)
                self.assertEqual(frame.size, (720, 1280))

    def test_offline_skips_kore_editions_without_using_a_slot(self):
        edition = self.store.add("Voice edition", brief={**editorial_story(FLIGHT), "required_voice": "Kore"})
        self.assertIsNone(self.store.claim(offline=True))
        self.assertEqual(planning.remaining(self.store, 3), 3)
        self.assertEqual(self.store.claim(), edition)

    def test_news_budget_keeps_narration_pending_for_next_day(self):
        script = editorial_story(FLIGHT)
        ident = self.store.add("Waiting for narration", brief=script)
        model = "gemini-3.5-flash-lite"
        self.store.quota("gemini", model, 5999, production.config()["providers"]["gemini"][model])
        with patch.object(production, "process_locked", side_effect=AssertionError("claim")):
            self.assertEqual(workflow.generate(self.store)["reason"], "narration_budget")
        self.assertEqual(self.store.get(ident)["status"], "PENDING")
        self.assertEqual(planning.remaining(self.store, 3), 3)

    def test_batch_respects_remaining_claims_and_stops_at_review(self):
        def fake_render(store):
            ident = store.claim()
            for state in ("RENDERING", "VALIDATING", "READY_FOR_REVIEW"):
                store.transition(ident, state)
            return store.get(ident)
        with patch.object(production, "process_locked", side_effect=fake_render):
            result = workflow.generate(self.store)
            self.assertEqual(result["ready"], 3)
            self.assertEqual(workflow.generate(Store(self.store.path))["status"], "daily_limit")
        self.assertEqual(len(self.store.list()), len(EPISODES) + 2)
        self.assertFalse(any(r["approved"] for r in self.store.list()))
        tomorrow = (datetime.now(timezone.utc).date() + timedelta(days=1)).isoformat()
        self.assertEqual(planning.forecast(self.store)[0]["date"], tomorrow)

    def test_pause_manual_assisted_and_lock(self):
        with patch.object(production, "process_locked", return_value=None) as process:
            for updates, status in [({"paused": True}, "paused"),
                                    ({"paused": False, "mode": "manual"}, "manual"),
                                    ({"mode": "assisted"}, "empty")]:
                planning.update_settings(self.store, updates)
                self.assertEqual(workflow.generate(self.store)["status"], status)
            process.assert_called_once()
            self.assertFalse(self.store.list())
        with production.exclusive(), self.assertRaises(OSError):
            workflow.generate(self.store)

    def test_offline_skips_source_notes_without_consuming_claim(self):
        ident = self.store.add("New proposal", brief={"facts": [1]})
        self.assertIsNone(self.store.claim(offline=True))
        self.assertEqual(planning.remaining(self.store, 3), 3)
        self.assertEqual(self.store.claim(), ident)

    def test_inbox_requires_checked_multisource_script_and_deduplicates(self):
        inbox = self.root / "inbox"
        inbox.mkdir()
        data = {"topic": "Airmail history and early experiments", "brief": editorial_story(FLIGHT)}
        path = inbox / "episode.json"
        path.write_text(json.dumps(data))
        rejected = []
        self.assertEqual(len(research.refill(1, self.store, rejected)), 1)
        self.assertEqual(rejected, [path.name])
        data["sources_checked"] = True
        path.write_text(json.dumps(data))
        self.assertEqual(len(research.refill(2, self.store)), 1)
        self.assertEqual(self.store.list()[1]["topic"], data["topic"])
        self.assertEqual(research.refill(2, self.store), [])

    def feeds(self):
        a = {"title": "Historic national railway bridge opens today",
             "source": "BBC World", "url": "https://www.bbc.com/news/articles/example",
             "published_utc": now()}
        b = {**a, "source": "Al Jazeera", "url": "https://www.aljazeera.com/news/example"}
        return a, b

    def test_discovery_saves_leads_without_auto_queueing(self):
        first, _ = self.feeds()
        with patch.object(workflow.news, "discover", return_value={"leads": [first]}):
            self.assertEqual(workflow.discover(self.store)["discovered"], 1)
            self.assertEqual(workflow.discover(self.store)["discovered"], 0)
        self.assertFalse(self.store.list())
        self.assertEqual(backlog.list_leads(self.store)[0]["status"], "RESEARCH_REQUIRED")

    def test_crosscheck_rejects_untrusted_urls_and_stale_matches(self):
        a, b = self.feeds()
        self.assertTrue(crosscheck.allowed_article("https://www.bbc.co.uk/news/articles/example", 0))
        self.assertIsNone(crosscheck.PublisherRedirect(0).redirect_request(
            None, None, 302, None, None, "https://www.aljazeera.com/news/example"))
        for url in ["https://www.bbc.com.example.org/news/articles/x", "http://127.0.0.1/",
                    "https://user@www.bbc.com/news/articles/x"]:
            with self.assertRaises(ValueError):
                crosscheck.article({**a, "url": url}, 0)
        b["published_utc"] = "2020-01-01T12:34:00+00:00"
        self.assertIsNone(crosscheck.match([a], [b]))

    def test_news_prefers_two_fresh_reports_and_needs_one_in_last_day(self):
        a, b = self.feeds()
        old = (datetime.now(timezone.utc) - timedelta(hours=30)).isoformat()
        earlier = {**b, "published_utc": old}
        recent = {**b, "title": "Historic national railway bridge opens to commuters"}
        self.assertEqual(crosscheck.match([a], [earlier, recent])[2], recent)
        self.assertIsNone(crosscheck.match([{**a, "published_utc": old}], [earlier]))
        self.assertIsNotNone(crosscheck.match([a], [earlier]))

    def test_related_headline_forms_only_count_once(self):
        a, b = self.feeds()
        a["title"] = "Island holds presidential election"
        b["title"] = "Island elects president"
        self.assertIsNotNone(crosscheck.match([a], [b]))
        b["title"] = "Island election elects governor"
        self.assertIsNone(crosscheck.match([a], [b]))

    def test_history_excerpt_preserves_lead_and_bounded_background(self):
        lead = "The new crossing opened to passengers on Monday."
        history = "The previous bridge was closed for structural repairs in 1992."
        sample = crosscheck.excerpt([lead] + ["More reporting. " * 20] * 6 + [history])
        self.assertTrue(sample.startswith(lead))
        self.assertTrue(sample.endswith(history))
        self.assertLessEqual(len(sample), 1650)

    def test_automatic_drafting_is_budgeted_checked_and_once_daily(self):
        a, b = self.feeds()
        evidence = ["Historic national railway bridge opens today after ten years",
                    "National railway bridge opens today after ten years of construction"]
        candidate = {"title": "A new bridge", "scenes": [
            {"headline": "The crossing", "body": "A bridge opens today", "marker": "Report",
             "evidence": evidence, "points": ["Railway", "Bridge", "Opening"],
             "narration": f"Scene {i} describes the national railway bridge that opened today after ten years of construction to connect two cities."}
            for i in range(4)]}
        def response(data):
            return json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(data)}]}}]})
        other = {**a, "title": "Rare trees in a coastal forest", "url": a["url"]+"2"}
        with patch.dict(os.environ, {"WORLD_IN_CONTEXT_AUTO_NEWS": "1"}), \
             patch.object(workflow.news, "discover", side_effect=[{"leads": [a]}, {"leads": [b]}, {"leads": [other]}]), \
             patch.object(crosscheck, "get_secret", return_value="fixture"), \
             patch.object(crosscheck, "article", side_effect=evidence), \
             patch("video_worker.budget.default_store", return_value=self.store), \
             patch.object(app, "_post", side_effect=[response(candidate), response(
                 {"supported": True, "context": True, "payoff": True})]):
            self.assertEqual(workflow.discover(self.store)["status"], "draft_queued")
            self.assertEqual(workflow.discover(self.store)["reason"], "pending_production")
        self.assertEqual(self.store.usage()[0]["requests"], 2)
        self.assertEqual(len(self.store.list()), 1)
        item = self.store.list()[0]
        self.assertEqual(item["status"], "PENDING")
        script = json.loads(item["brief"])
        self.assertTrue(script["source_comparison"]["review_required"])
        self.assertEqual([s["marker"] for s in script["scenes"]],
                         ["IN THE NEWS", "THE BACKSTORY", "WHAT CHANGED", "WHY IT MATTERS"])
        self.assertEqual(script["scenes"][2]["visual"], "compare")
        with patch("video_worker.free_text.router_json", return_value=candidate) as writer, \
             patch("video_worker.free_text.secondary_json", return_value={
                 "supported":True, "context":True, "payoff":True}) as audit_call, \
             patch.object(app, "_post") as primary:
            routed = crosscheck.draft([a,b], evidence, "fixture", "test",
                                      router_key="router", audit_key="second")
            self.assertEqual(routed["scenes"],script["scenes"])
            self.assertEqual(writer.call_args.args[1], "router")
            self.assertEqual(audit_call.call_args.args[1], "second")
            primary.assert_not_called()
            audit_call.return_value = {"supported":False}
            with self.assertRaisesRegex(ValueError,"research"):
                crosscheck.draft([a,b], evidence, "fixture", "test",
                                 router_key="router", audit_key="second")
        for missing in ("context", "payoff"):
            audit = {"supported": True, "context": True, "payoff": True, missing: False}
            with patch("video_worker.storyboard.request_json", side_effect=[candidate, audit]):
                with self.assertRaisesRegex(ValueError, "historical link or answer"):
                    crosscheck.draft([a, b], evidence, "fixture", "test")
        self.assertNotIn(evidence[0], item["brief"])
        with patch("video_worker.storyboard.request_json", side_effect=[candidate, {"supported": False}]):
            with self.assertRaisesRegex(ValueError, "research"):
                crosscheck.draft([a, b], evidence, "fixture", "test")
        with patch("video_worker.storyboard.request_json", return_value=candidate):
            with self.assertRaisesRegex(ValueError, "Evidence"):
                crosscheck.draft([a, b], ["unrelated", "text"], "fixture", "test")

    def test_rejected_draft_explains_stop_without_revealing_content_or_retrying(self):
        a, b = self.feeds()
        texts = ["one national railway railway bridge opens today after ten years",
                 "national railway bridge opens today after ten years of effort"]
        with patch.dict(os.environ, {"WORLD_IN_CONTEXT_AUTO_NEWS": "1", "VOICE_PROVIDER": "gemini"}), \
             patch.object(workflow.news, "discover", side_effect=[{"leads": [a]}, {"leads": [b]}, {"leads": [a]}]), \
             patch.object(crosscheck, "get_secret", return_value="fixture"), \
             patch.object(crosscheck, "article", side_effect=texts), \
             patch.object(crosscheck, "draft", side_effect=ValueError("Evidence not found")) as draft:
            result = workflow.discover(self.store)
            self.assertEqual(result, {"status": "research_required", "reason": "evidence_mismatch", "discovered": 1})
            self.assertEqual(workflow.discover(self.store)["status"], "research_limit")
        draft.assert_called_once()
        self.assertFalse(self.store.list())

    def test_bot_adapter_fails_closed_and_returns_json(self):
        with patch("rpa.automation_anywhere.subprocess.run") as command:
            with self.assertRaises(ValueError):
                automation_anywhere.run("Approve")
            command.assert_not_called()
            command.return_value = MagicMock(returncode=0, stdout=b'{"status":"review_required"}')
            self.assertEqual(json.loads(automation_anywhere.run("Offline"))["status"], "review_required")
            self.assertIn("-Offline", command.call_args.args[0])
            command.return_value = MagicMock(returncode=1, stdout=b'{"status":"failed"}')
            with self.assertRaises(RuntimeError):
                automation_anywhere.run("Generate")

    def test_youtube_opt_in_still_requires_permission(self):
        ident = self.store.add("Video pending human review")
        with patch.dict(os.environ, {"WORLD_IN_CONTEXT_YOUTUBE": "1"}), \
             patch.object(youtube, "access_token", side_effect=AssertionError("network")):
            with self.assertRaisesRegex(ValueError, "explicit authorization"):
                youtube.upload(self.store, ident, True)
            self.assertTrue(youtube.publishing_enabled())
            self.assertEqual(self.store.get(ident)["status"], "PENDING")

    def test_news_cannot_be_scheduled_beyond_the_source_check(self):
        ident = self.store.add("Dated news fixture", "news")
        for state in ("GENERATING", "RENDERING", "VALIDATING"):
            self.store.transition(ident, state)
        path = self.root / "script.json"
        path.write_text(json.dumps({**editorial_story(FLIGHT), "category": "news", "as_of": now()[:10]}))
        self.store.transition(ident, "READY_FOR_REVIEW", video_path=str(path),
                              thumbnail_path=str(path), script_path=str(path))
        self.store.approve(ident)
        self.store.schedule(ident, "2099-01-01T12:00:00+00:00")
        with self.assertRaisesRegex(ValueError, "stale"):
            youtube.reviewed_script(self.store, self.store.get(ident), scheduled=True)

    def test_missing_package_cannot_be_approved(self):
        ident = self.store.add("Missing package fixture")
        for state in ("GENERATING", "RENDERING", "VALIDATING"):
            self.store.transition(ident, state)
        self.store.record_stage(ident, "PACKAGING")
        path = self.root / "fixture"
        path.write_bytes(b"fixture")
        self.store.transition(ident, "READY_FOR_REVIEW", video_path=str(path),
                              thumbnail_path=str(path), script_path=str(path))
        with self.assertRaisesRegex(ValueError, "manifest"):
            self.store.approve(ident)
