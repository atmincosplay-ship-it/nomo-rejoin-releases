import json
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import nomo_rejoin_dev as app


class Alerts(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.file = self.root / "rotation-discord.url"
        self.post = self.enterContext(patch("urllib.request.urlopen"))
        self.clock = self.enterContext(patch.object(app, "now", return_value=100))
        self.alert = app._RotationAlerts(self.root)
        self.alert.url = "https://discord.com/api/webhooks/123/example"
        self.row = ["pkg", "Alice", 350, "Verified +10", 14000]

    def test_disabled_and_invalid(self):
        for url in ("", "https://discord.com.example.org/api/webhooks/123/token"):
            self.file.write_text(url)
            app._RotationAlerts(self.root).result(self.row)
        self.post.assert_not_called()

    def test_settings(self):
        with patch("builtins.input", side_effect=["1", "2"]), patch("getpass.getpass", return_value=self.alert.url), patch.object(app, "pause"):
            app._rotation_discord_settings(self.file)
            self.assertEqual(app._RotationAlerts(self.root).url, self.alert.url)
            self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
            app._rotation_discord_settings(self.file)
            self.assertFalse(self.file.exists())

    def test_results_and_duplicates(self):
        for status in ["Cooldown", "Verified +10", "Verified +10", "Low funds", "Done", "Done"]:
            self.row[3] = status
            self.alert.result(self.row)
        self.assertEqual(self.post.call_count, 3)
        messages = [json.loads(call.args[0].data) for call in self.post.call_args_list]
        self.assertIn("350/400", messages[0]["content"])
        self.assertEqual(messages[0]["allowed_mentions"]["parse"], [])
        self.assertIn("Sheckles", messages[1]["content"])
        self.assertIn("Reached 400", messages[2]["content"])

    def test_failures_summary_and_outage(self):
        self.row[3] = "Deferred"
        self.alert.result(self.row)
        self.post.assert_not_called()
        self.alert.result(self.row)
        self.alert.result(self.row)
        self.post.assert_called_once()
        self.clock.return_value += 21600
        self.post.side_effect = OSError("private")
        with patch("builtins.print") as output:
            self.alert.summary({"key": self.row})
            self.alert.summary({"key": self.row})
            self.assertNotIn("private", str(output.call_args))
        self.assertEqual(self.post.call_count, 2)

    def test_halt_preserves_exception_and_omits_details(self):
        self.file.write_text(self.alert.url)
        with patch.object(app, "_STOP_REQUESTED", False), patch.object(
                app, "_rotation_loop", side_effect=ValueError("sensitive")):
            with self.assertRaises(ValueError):
                app._run_garden_rotation({}, [], self.root)
        self.post.assert_called_once()
        self.assertNotIn(b"sensitive", self.post.call_args.args[0].data)
