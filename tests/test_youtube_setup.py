import base64
import hashlib
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import urlopen

from video_worker import youtube


class SetupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.json"
        self.path.write_text(json.dumps({"installed": {"client_id": "fixture", "client_secret": "fixture"}}))
        for mock in (patch.dict("os.environ", {"WORLD_IN_CONTEXT_YOUTUBE": "1"}),
                     patch.object(youtube.webbrowser, "open", side_effect=self.browser),
                     patch.object(youtube, "token_exchange", side_effect=self.exchange),
                     patch.object(youtube.keyring, "set_password")):
            self.saved = mock.start()
            self.addCleanup(mock.stop)

    def browser(self, url):
        self.query = parse_qs(urlsplit(url).query)
        self.received = []
        def callback():
            for state in ["ignored", self.query["state"][0]]:
                args = urlencode({"state": state, **getattr(self, "answer", {"code": "fixture"})})
                try:
                    with urlopen(self.query["redirect_uri"][0] + "?" + args, timeout=5) as response:
                        self.received.append(response.status)
                except HTTPError as error:
                    self.received.append(error.code)
                    error.close()
        self.thread = Thread(target=callback, daemon=True)
        self.thread.start()
        return True

    def exchange(self, fields):
        self.assertEqual(self.query["code_challenge_method"], ["S256"])
        self.assertEqual(self.query["redirect_uri"], [fields["redirect_uri"]])
        code = fields["code_verifier"].encode("ascii")
        self.assertEqual(self.query["code_challenge"], [
            base64.urlsafe_b64encode(hashlib.sha256(code).digest()).decode().rstrip("=")])
        return {"refresh_token": "test", "access_token": "test", "scope": youtube.SCOPE}

    @patch.object(youtube, "channel_for_token", return_value=("id", "Test channel"))
    def test_browser_callback_and_channel_confirmation(self, channel):
        self.assertTrue(youtube.authorize(self.path, lambda name, ident: (name, ident) == ("Test channel", "id")))
        self.thread.join(5)
        self.assertEqual(self.received, [400, 200])
        self.saved.assert_called_once()
        with patch.object(youtube.keyring, "get_password", return_value=self.saved.call_args.args[2]):
            self.assertEqual(youtube.credentials()[1]["channel_id"], "id")

    @patch.object(youtube, "channel_for_token", return_value=("id", "Test channel"))
    def test_wrong_channel_leaves_existing_vault_intact(self, channel):
        self.assertFalse(youtube.authorize(self.path, lambda *_: False))
        self.thread.join(5)
        self.saved.assert_not_called()

    def test_upload_token_rechecks_confirmed_channel(self):
        client = {"client_id": "fixture", "client_secret": "fixture"}
        token = {"channel_id": "expected", "refresh_token": "fixture"}
        store = object()
        with patch.object(youtube, "credentials", return_value=(client, token)), \
             patch.object(youtube, "token_exchange", return_value={"access_token": "test"}), \
             patch.object(youtube, "channel_for_token", return_value=("unexpected", "Test")) as check:
            with self.assertRaisesRegex(RuntimeError, "no longer matches"):
                youtube.access_token(upload_store=store)
            check.assert_called_once_with("test", store)
            check.return_value = ("expected", "Test")
            self.assertEqual(youtube.access_token(upload_store=store), "test")

    def test_denied_google_consent_stops_before_token_exchange(self):
        self.answer = {"error": "access_denied"}
        with self.assertRaisesRegex(RuntimeError, "did not complete"):
            youtube.authorize(self.path)
        self.thread.join(5)
        self.assertEqual(self.received, [400, 403])
        youtube.token_exchange.assert_not_called()
        self.saved.assert_not_called()

    def test_web_client_rejected_before_opening_browser(self):
        self.path.write_text('{"web": {}}')
        with self.assertRaisesRegex(ValueError, "Desktop app"):
            youtube.authorize(self.path)
        youtube.webbrowser.open.assert_not_called()
        self.saved.assert_not_called()

    def test_channel_check_is_read_only_and_requires_one_result(self):
        from video_worker.queue import Store
        # Use the actual API adapter with the network boundary mocked.
        store = Store(self.path.parent / "test.db")
        with patch("video_worker.queue.default_store", return_value=store), \
             patch.object(youtube, "request") as request:
            response = request.return_value.__enter__.return_value
            response.read.return_value = b'{"items":[]}'
            with self.assertRaisesRegex(ValueError, "single"):
                youtube.channel_for_token("fixture")
            response.read.return_value = b'{"items":[{"id":"id","snippet":{"title":"Test"}}]}'
            self.assertEqual(youtube.channel_for_token("fixture"), ("id", "Test"))
            self.assertIn("mine=true", request.call_args.args[0])
            self.assertNotIn("data", request.call_args.kwargs)
