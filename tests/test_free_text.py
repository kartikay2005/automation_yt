import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from video_worker import credentials, free_text as ft
from video_worker.queue import Store


class FreeTextTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name)/"fixture.db")
        self.vault = {ft.SECOND:"secondary", ft.OPENROUTER:"router",
                      ft.OPENROUTER+"_ACTIVE":"no", ft.SECOND+"_ACTIVE":"no"}
        for p in (patch("video_worker.budget.default_store", return_value=self.store),
                  patch.object(ft, "default_store", return_value=self.store),
                  patch.object(credentials, "get_secret", side_effect=self.vault.get),
                  patch.object(credentials.keyring, "get_password",
                               side_effect=lambda _, name: self.vault.get(name)),
                  patch.object(credentials.keyring, "set_password",
                               side_effect=lambda _, name, val: self.vault.update({name:val}))):
            p.start()
            self.addCleanup(p.stop)

    @staticmethod
    def response(cost=0):
        return {"model":ft.ROUTER, "usage":{"cost":cost}, "choices":[{
            "finish_reason":"stop", "message":{"content":json.dumps(
                {"count":7, "evidence":"Seven boats left the port."})}}]}

    def test_only_verified_credentials_activate_once(self):
        sample = {"supported":False, "corrected_count":7}
        with patch.object(ft, "fetch", side_effect=[self.response(),
                {"supportedGenerationMethods":["generateContent"]},
                {"candidates":[{"content":{"parts":[{"text":json.dumps(sample)}]}}]}]) as call:
            self.assertFalse(credentials.active_key(ft.OPENROUTER))
            self.assertEqual(set(ft.check_all(pending_only=True).values()), {"verified and enabled"})
            self.assertEqual(ft.check_all(pending_only=True), {})
            self.assertEqual(call.call_count, 1)
            with patch("video_worker.projects.is_second", return_value=True):
                self.assertEqual(ft.check_all(pending_only=True), {ft.SECOND:"verified and enabled"})
                self.assertEqual(ft.check_all(pending_only=True), {})
            payload = call.call_args_list[0].args[2]
            self.assertTrue(payload["model"].endswith(":free"))
            self.assertFalse(payload["provider"]["allow_fallbacks"])
            self.assertEqual(set(payload["provider"]["max_price"].values()), {0})
            self.assertEqual(call.call_count, 3)
        self.assertEqual({r["provider"] for r in self.store.usage()}, {"gemini","openrouter"})
        self.assertEqual(credentials.active_key(ft.SECOND), "secondary")
        self.vault[ft.SECOND] = "replaced"
        self.assertIsNone(credentials.active_key(ft.SECOND))

    def test_nonzero_missing_price_or_unexpected_model_fails_closed(self):
        cases = [self.response(.01), dict(self.response(), usage={}), dict(self.response(), model="other")]
        with patch.object(ft, "fetch", side_effect=cases) as call:
            for _ in cases:
                with self.assertRaises(RuntimeError):
                    ft.router_json("public test", "router")
            with self.assertRaisesRegex(RuntimeError,"quota"):
                ft.router_json("one over", "router")
            self.assertEqual(call.call_count,3)

    def test_diagnostic_cannot_reset_its_project_budget(self):
        from video_worker import budget
        for _ in range(3):
            budget.reserve("gemini", ft.GEMINI, "first")
        with patch.object(ft,"fetch") as call, self.assertRaisesRegex(RuntimeError,"quota"):
            ft.secondary_json("other", "secondary")
        call.assert_not_called()

    def test_failed_auth_no_unattended_retry(self):
        with patch.object(ft,"fetch",side_effect=RuntimeError("Provider returned HTTP 401")) as call:
            ft.check_all(pending_only=True)
            self.assertEqual(ft.check_all(pending_only=True), {})
            with patch("video_worker.projects.is_second", return_value=True):
                ft.check_all(pending_only=True)
                self.assertEqual(ft.check_all(pending_only=True), {})
            self.assertEqual(call.call_count,2)
        self.assertFalse(credentials.active_key(ft.SECOND))
        self.assertFalse(credentials.active_key(ft.OPENROUTER))
