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

    def test_speechify_fallback_saves_word_timing(self):
        raw = io.BytesIO()
        with wave.open(raw, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            wav.writeframes(b"\x10\x00" * 32000)
        streaming_header = bytearray(raw.getvalue())
        streaming_header[40:44] = (0xFFFFFFFE).to_bytes(4, "little")
        response = {"audio_format": "wav", "audio_data": base64.b64encode(streaming_header).decode(),
                    "speech_marks": {"chunks": [{"start": 0, "start_time": 0.0},
                                                {"start": 14, "start_time": 1000}]}}
        script = {"scenes": [{"narration": "A short test."}, {"narration": "Another scene."}]}
        settings = {"GEMINI_API_KEY": "test", "SPEECHIFY_API_KEY": "test", "VOICE_PROVIDER": "gemini",
                    "VOICE_FALLBACK_PROVIDER": "speechify"}
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, settings), \
             patch("video_worker.app._post", side_effect=[RuntimeError("Provider returned HTTP 503"),
                                                          json.dumps(response).encode()]) as post:
            path = Path(folder) / "narration.wav"
            self.assertEqual(make_voice(script, path, 10), "speechify")
            self.assertEqual(post.call_count, 2)
            self.assertEqual(path.read_bytes(), raw.getvalue())
            self.assertEqual(scene_boundaries(script, path), [0.0, 1.0, 2.0])
            self.assertEqual(json.loads(path.with_suffix(".provider.json").read_text())["provider"], "speechify")


if __name__ == "__main__":
    unittest.main()
