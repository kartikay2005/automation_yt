import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from video_worker import app, briefs, quality
from video_worker.editorial import phrases
from video_worker.milestones import CHARTER, FLIGHT


class LocalQualityTests(unittest.TestCase):
    def test_all_curated_stories_have_short_openings_and_complete_captions(self):
        for topic in (briefs.HISTORY_TOPIC, briefs.BERLIN_TOPIC, *briefs.EPISODES):
            with self.subTest(topic=topic):
                script = briefs.editorial_story(topic)
                with io.BytesIO() as stream:
                    report = quality.preview(script, stream=stream)
                    self.assertLessEqual(report["opening_words"], 10)
                    with Image.open(stream) as sheet:
                        self.assertEqual(sheet.size, (864,1024))
                for scene in script["scenes"]:
                    spans = phrases(scene["narration"])
                    self.assertEqual(" ".join(line for _, _, line in spans), scene["narration"])
                    self.assertEqual(spans[0][0], 0)
                    self.assertEqual(spans[-1][1], 1)

    def test_unreadable_frame_never_requests_voice(self):
        script = briefs.editorial_story(FLIGHT)
        script["scenes"][0]["value"] = "W"*40
        with tempfile.TemporaryDirectory() as tmp, patch.object(app, "ROOT", Path(tmp)), \
             patch.object(app, "JOBS", {"test":{}}), patch.object(app, "make_voice") as voice:
            app.run_job("test", script, 45)
            voice.assert_not_called()
            self.assertIn("Scene 1", app.JOBS["test"]["error"])

    def test_missing_visual_values_are_rejected_early(self):
        for fields in ({"left":""}, {"visual":"timeline","points":[]}, {"visual":"stat"}):
            script = briefs.editorial_story(CHARTER)
            script["scenes"][0].update(fields)
            with self.assertRaisesRegex(ValueError, "Scene 1"):
                quality.preview(script)

    def test_caption_track_uses_nearby_pause_and_covers_whole_scene(self):
        script = {"scenes":[{"narration":"The first story ends here. The other story starts here."}]}
        first = phrases(script["scenes"][0]["narration"])[0][1]*5
        def audio(script, path, pauses):
            pauses.append(first+.1)
            return [0, 5]
        with patch.object(app, "scene_boundaries", side_effect=audio):
            _, cues = app.caption_track(script, Path("fixture.wav"))
        self.assertEqual(cues[0][0], 0)
        self.assertAlmostEqual(cues[0][1], first+.1)
        self.assertEqual(cues[0][1], cues[1][0])
        self.assertEqual(cues[-1][1], 5)

    def test_spoken_copy_controls_cache_reuse(self):
        script = briefs.editorial_story(CHARTER)
        with tempfile.TemporaryDirectory() as folder, patch.dict("os.environ", {"GEMINI_TTS_MODEL":"fixture"}):
            path = Path(folder) / "voice.wav"
            path.with_suffix(".provider.json").write_text(json.dumps({
                "provider":"gemini", "voice":"Kore", "model":"fixture",
                "speech_sha256":app.speech_key(script)}))
            script["scenes"][0]["headline"] = "A new title"
            app.check_kore_cache(path, script)
            script["scenes"][0]["narration"] += " Additional words."
            with self.assertRaisesRegex(ValueError,"matched"):
                app.check_kore_cache(path, script)
