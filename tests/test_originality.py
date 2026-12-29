import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from project2.stories import STORIES
from video_worker import app, backlog, crosscheck, originality, planning, production, projects
from video_worker.briefs import brief_story
from video_worker.queue import Store, now


class OriginalityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for name, path in (("ROOT", root), ("SECOND", root / "project2")):
            override = patch.object(projects, name, path)
            override.start()
            self.addCleanup(override.stop)
        self.a, self.b = [Store(folder / "output" / "content.sqlite3")
                          for folder in (projects.ROOT, projects.SECOND)]
        self.script = brief_story(dict(STORIES[0], category="history"))

    def test_same_event_reworded_in_both_directions(self):
        self.a.add("Why the Berlin Wall fell in 1989")
        with self.assertRaises(originality.DuplicateStory):
            self.b.add("1989 and the fall of the Berlin Wall")
        self.b.add("How the Wright brothers learned to fly")
        with self.assertRaises(originality.DuplicateStory):
            self.a.add("Flying lessons from the Wright brothers")
        self.a.add("How Berlin built a new airport")

    def test_reused_script_despite_new_title_and_sources(self):
        self.a.add("A winter message", brief=self.script)
        renamed = dict(self.script, title="An ordinary afternoon", sources=STORIES[1]["sources"],
                       scenes=list(reversed(self.script["scenes"])))
        with self.assertRaises(originality.DuplicateStory):
            self.b.add("An unexpected conversation", brief=renamed)
        self.assertFalse(self.b.list())

    def test_matching_sources_survive_cosmetic_changes(self):
        self.b.add("The opening", brief=self.script)
        other = dict(STORIES[2], sources=[dict(s, url=s["url"] + "/?utm_source=rss#start")
                                          for s in reversed(self.script["sources"])])
        with self.assertRaises(originality.DuplicateStory):
            self.a.add("An unrelated title", brief=other)
        self.a.add("A legitimate different topic", brief=STORIES[2])

    def test_news_filter_and_manual_backlog_before_model_calls(self):
        self.a.add("How the railway bridge opened in Glasgow")
        lead = {"title": "Glasgow railway bridge opened after delays", "source": "BBC World",
                "published_utc": now(), "url": "https://www.bbc.com/news/articles/different"}
        ident, = backlog.add_leads(self.b, [lead])
        with patch.object(crosscheck, "get_secret") as key, patch.object(app, "_post") as post:
            self.assertEqual(crosscheck.prepare(self.b, [lead])["reason"], "duplicate_story")
            key.assert_not_called()
            post.assert_not_called()
        with self.assertRaises(originality.DuplicateStory):
            backlog.queue_brief(self.b, ident, dict(self.script, category="news"), "Global English")
        self.assertEqual(backlog.list_leads(self.b)[0]["status"], "RESEARCH_REQUIRED")
        self.assertFalse(self.b.usage())

    def test_concurrent_submissions_only_accept_one(self):
        barrier = Barrier(2)
        def submit(store):
            barrier.wait(timeout=10)
            try:
                store.add("A single new story about the Great Barrier Reef")
                return 1
            except originality.DuplicateStory:
                return 0
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(submit, [self.a, self.b])), 1)

    def test_preexisting_duplicate_skipped_without_spending_a_slot(self):
        self.a.add("The fall of the Berlin Wall")
        with patch.object(originality, "paths", return_value=[]):
            old = self.b.add("Why the Berlin Wall fell")
        good = self.b.add("A new voyage to Jupiter")
        self.assertEqual(self.b.claim(), good)
        self.assertEqual(self.b.get(old)["status"], "CANCELLED")
        self.assertEqual(planning.remaining(self.b, 3), 2)
        self.assertEqual(self.b.usage(), [])

    def test_check_generated_script_before_speech(self):
        self.a.add("Christmas message", brief=self.script)
        ident = self.b.add("New submission")
        with patch.object(app, "ROOT", self.b.path.parent), \
                patch.object(app, "make_script", return_value=self.script), \
                patch.object(app, "make_voice") as voice, patch.object(app, "render") as render:
            result = production.process_locked(self.b)
        self.assertEqual(result["id"], ident)
        self.assertIn("Duplicate or similar", result["error"])
        voice.assert_not_called()
        render.assert_not_called()
        self.assertFalse(self.b.usage())

    def test_alternate_news_article_using_same_url(self):
        self.a.add("A coastal route", brief={"sources": [
            {"url": "https://www.bbc.com/news/articles/one?utm_medium=feed"}]})
        leads = [{"title": "Different wording", "url": "https://bbc.co.uk/news/articles/one#photos"},
                 {"title": "Polar expedition", "url": "https://bbc.com/news/articles/two"}]
        self.assertEqual(list(originality.fresh_leads(originality.history(self.b), leads)), leads[1:])

    def test_reprinted_article_does_not_consume_a_draft_call(self):
        from hashlib import sha256
        first = "Engineers in Scotland opened a railway bridge across the water this morning."
        second = "The railway bridge across the water in Scotland was opened by engineers."
        self.a.add("A new crossing", brief={"source_comparison": {
            "extract_sha256": [sha256(first.encode()).hexdigest()]}})
        lead = {"title": "Glasgow railway bridge opened", "source": "BBC World",
                "published_utc": now(), "url": "https://www.bbc.com/news/articles/different"}
        other = dict(lead, source="Al Jazeera", url="https://www.aljazeera.com/news/other")
        backlog.add_leads(self.b, [lead])
        with patch.object(crosscheck, "get_secret", return_value="fixture"), \
                patch.object(crosscheck.news, "discover", return_value={"leads":[other]}), \
                patch.object(crosscheck, "article", side_effect=[first, second]), \
                patch.object(crosscheck, "draft") as draft:
            self.assertEqual(crosscheck.prepare(self.b, [lead])["reason"], "duplicate_story")
            draft.assert_not_called()
        self.assertFalse(self.b.usage())
