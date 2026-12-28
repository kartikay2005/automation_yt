import unittest
from copy import deepcopy
from datetime import date

from video_worker.briefs import BERLIN_SCRIPT, HISTORY_SCRIPT, brief_story, validate_editorial
from video_worker.editorial import draw_editorial_frame
from video_worker.app import make_script


class EditorialTest(unittest.TestCase):
    def test_history_story_renders_at_phone_size(self):
        validate_editorial(HISTORY_SCRIPT)
        validate_editorial(BERLIN_SCRIPT)
        frame = draw_editorial_frame(HISTORY_SCRIPT["scenes"][0], .5, 1, 5, HISTORY_SCRIPT)
        self.assertEqual(frame.size, (720, 1280))

    def test_news_brief_needs_two_sources_and_scene_citations(self):
        brief = deepcopy(HISTORY_SCRIPT)
        brief["category"] = "news"
        brief["as_of"] = date.today().isoformat()
        brief["scenes"][0]["visual"] = "timeline"
        self.assertEqual(brief_story(brief)["format"], "editorial")
        self.assertEqual(make_script(brief, 45)["format"], "editorial")
        brief["sources"] = brief["sources"][:1]
        with self.assertRaisesRegex(ValueError, "two named source"):
            brief_story(brief)

    def test_bare_new_headline_does_not_generate_claims(self):
        with self.assertRaisesRegex(ValueError, "sourced editorial brief"):
            make_script("A breaking political headline", 45)


if __name__ == "__main__":
    unittest.main()
