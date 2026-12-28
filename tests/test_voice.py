import unittest
import array
import base64
import io
import json
import os
import tempfile
import wave
from pathlib import Path
from unittest.mock import patch

from video_worker.app import _speech_chunks, make_voice, scene_boundaries


class SpeechChunkTest(unittest.TestCase):
    def test_chunks_fit_provider_limit_and_preserve_words(self):
        text = "one two three four five six seven eight nine ten"
        chunks = _speech_chunks(text, limit=18)
        self.assertTrue(all(len(chunk) <= 18 for chunk in chunks))
        self.assertEqual(" ".join(chunks), text)

    def test_gemini_audio_response_is_saved_as_wav(self):
        raw = io.BytesIO()
        with wave.open(raw, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            wav.writeframes(b"\0\0" * 160)
        response = {"steps": [{"type": "model_output", "content": [
            {"type": "audio", "data": base64.b64encode(raw.getvalue()).decode()}]}]}
        script = {"scenes": [{"narration": "A short test."}]}
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"GEMINI_API_KEY": "test", "VOICE_PROVIDER": "gemini"}), \
             patch("video_worker.app._post", return_value=json.dumps(response).encode()) as post:
            path = Path(folder) / "speech.wav"
            make_voice(script, path, 10)
            self.assertEqual(path.read_bytes(), raw.getvalue())
            self.assertEqual(post.call_count, 1)
            metadata = json.loads(path.with_suffix(".provider.json").read_text())
            self.assertEqual(metadata["voice"], post.call_args.args[1]["generation_config"]["speech_config"][0]["voice"])

    def test_channel_voice_never_silently_switches(self):
        script = {"scenes": [{"narration": "An example."}]}
        with patch.dict(os.environ, {"GEMINI_API_KEY":"fixture", "SPEECHIFY_API_KEY":"fixture"}, clear=True), patch("video_worker.app._make_voice_for_provider",
                side_effect=RuntimeError("Unavailable")) as call:
            for required in (False, True):
                if required:
                    self.assertEqual(call.call_count, 1)
                    script["required_voice"] = "Kore"
                    os.environ["VOICE_FALLBACK_PROVIDER"] = "speechify"
                with self.assertRaisesRegex(RuntimeError, "Unavailable"):
                    make_voice(script, Path("unused.wav"), 10)
            self.assertEqual([c.args[0] for c in call.call_args_list], ["gemini", "gemini"])
            os.environ["VOICE_PROVIDER"] = "windows"
            with self.assertRaisesRegex(ValueError, "specified Gemini"):
                make_voice(script, Path("unused.wav"), 10)

    def test_scene_cuts_use_spoken_pauses(self):
        script = {"scenes": [{"narration": "one two three"}] * 3}
        rate = 16000
        samples = array.array("h")
        for seconds, level in ((2.8, 4000), (0.4, 0), (2.6, 4000),
                               (0.4, 0), (2.8, 4000)):
            samples.extend([level] * round(seconds * rate))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "speech.wav"
            with wave.open(str(path), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(rate)
                wav.writeframes(samples.tobytes())
            cuts = scene_boundaries(script, path)
        self.assertEqual(len(cuts), 4)
        self.assertAlmostEqual(cuts[1], 3.0, delta=0.1)
        self.assertAlmostEqual(cuts[2], 6.0, delta=0.1)

    def test_plain_script_requires_kore_and_has_no_fallback(self):
        script = {"scenes": [{"narration": "A short test."}]}
        with patch.dict(os.environ, {"VOICE_FALLBACK_PROVIDER":"speechify"}, clear=True), patch(
                "video_worker.app._make_voice_for_provider", side_effect=RuntimeError("Unavailable")) as call:
            with self.assertRaisesRegex(RuntimeError, "Unavailable"):
                make_voice(script, Path("unused.wav"), 10)
            for settings in ({"VOICE_PROVIDER":"windows"}, {"VOICE_PROVIDER":"speechify"},
                             {"VOICE_PROVIDER":"groq"}, {"GEMINI_TTS_VOICE":"Other"}):
                with patch.dict(os.environ, settings), self.assertRaisesRegex(ValueError, "Kore"):
                    make_voice(script, Path("unused.wav"), 10)
            call.assert_called_once_with("gemini", "A short test.", Path("unused.wav"))

    def test_cache_requires_positive_kore_metadata(self):
        from video_worker.app import check_kore_cache
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "narration.wav"
            for meta in (None, {"provider":"windows"}, {"provider":"gemini","voice":"Other"}):
                if meta:
                    path.with_suffix(".provider.json").write_text(json.dumps(meta))
                with self.assertRaisesRegex(ValueError, "Kore"):
                    check_kore_cache(path)
            path.with_suffix(".provider.json").write_text(json.dumps({"provider":"gemini","voice":"Kore"}))
            check_kore_cache(path)


if __name__ == "__main__":
    unittest.main()
