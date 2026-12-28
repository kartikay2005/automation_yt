import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from video_worker import phase4


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.config = json.loads((phase4.ROOT / "automation.json").read_text(encoding="utf-8"))

    def tearDown(self):
        self.tmp.cleanup()

    def write_config(self):
        (self.root / "automation.json").write_text(json.dumps(self.config), encoding="utf-8")

    def test_configuration_limits(self):
        self.write_config()
        self.assertTrue(phase4.check_config(self.root / "automation.json"))
        self.config["daily_videos"] = 4
        self.write_config()
        self.assertFalse(phase4.check_config(self.root / "automation.json"))
        self.config["daily_videos"] = 3
        self.config["providers"]["gemini"]["gemini-3.8-flash-lite-tts"]["day_requests"] = 99999
        self.write_config()
        self.assertFalse(phase4.check_config(self.root / "automation.json"))

    def test_database_check_missing_valid_and_corrupt(self):
        path = self.root / "queue.db"
        self.assertEqual(phase4.database_check(path)[0], "SKIP")
        self.assertFalse(path.exists())
        db = sqlite3.connect(path)
        db.execute("CREATE TABLE example (id INTEGER)")
        db.close()
        self.assertEqual(phase4.database_check(path)[0], "PASS")
        path.write_bytes(b"invalid database")
        self.assertEqual(phase4.database_check(path)[0], "FAIL")

    def test_manual_checks_never_claim_live_acceptance(self):
        self.write_config()
        with patch.object(phase4, "ffmpeg_check", return_value=True), \
             patch.object(phase4, "run_tests", return_value=True) as tests:
            checks = phase4.readiness(self.root, tests=True)
        tests.assert_called_once_with(self.root)
        by_name = {c["check"]: c["status"] for c in checks}
        self.assertEqual(by_name["local tests"], "PASS")
        for name in ("YouTube", "native RPA", "provider account", "independent review"):
            self.assertEqual(by_name[name], "MANUAL")

    def test_user_runtime_detection_ignores_partial_install(self):
        with patch.dict("os.environ", {"LOCALAPPDATA": str(self.root)}, clear=True), \
             patch.object(phase4.shutil, "which", return_value=None):
            folder = self.root / "Programs" / "UiPathPlatform" / "Robot" / "27.0.1"
            folder.mkdir(parents=True)
            self.assertFalse(phase4.runtime_present("UiRobot"))
            (folder / "UiRobot.exe").touch()
            self.assertTrue(phase4.runtime_present("UiRobot"))
            self.assertFalse(phase4.runtime_present("UiPath.Executor"))
            agent = self.root / "Automation Anywhere" / "Bot Agent" / "jre" / "bin"
            agent.mkdir(parents=True)
            self.assertFalse(phase4.runtime_present("Automation.Bot.Agent"))
            (agent / "NodeManager.exe").touch()
            self.assertTrue(phase4.runtime_present("Automation.Bot.Agent"))

    def test_invalid_configuration_fails_closed(self):
        (self.root / "automation.json").write_text("{", encoding="utf-8")
        self.assertFalse(phase4.check_config(self.root / "automation.json"))

    def test_production_report_excludes_deferred_publishing(self):
        self.write_config()
        with patch.object(phase4, "ffmpeg_check", return_value=True):
            names = {item["check"] for item in phase4.readiness(self.root, production_only=True)}
        self.assertNotIn("YouTube", names)
        self.assertNotIn("public scheduling", names)
        self.assertIn("native RPA", names)

    def test_operator_evidence_is_validated_and_not_exposed(self):
        path = self.root / "evidence.json"
        path.write_text(json.dumps({"YouTube": {"checked_at": "2025-01-01",
                                                "reference": "private-local-record"}}), encoding="utf-8")
        evidence = phase4.read_evidence(path)
        self.assertEqual(evidence, {"YouTube"})
        self.write_config()
        with patch.object(phase4, "ffmpeg_check", return_value=True):
            checks = phase4.readiness(self.root, evidence=evidence)
        youtube = next(c for c in checks if c["check"] == "YouTube")
        self.assertEqual(youtube["status"], "RECORDED")
        self.assertNotIn("private-local-record", json.dumps(checks))
        path.write_text('{"YouTube":{"checked_at":"2999-01-01","reference":"x"}}', encoding="utf-8")
        with self.assertRaises(ValueError):
            phase4.read_evidence(path)
