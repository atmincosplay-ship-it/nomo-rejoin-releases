from unittest import TestCase
from unittest.mock import patch
import nomo_rejoin_dev as app


class ExoDownloads(TestCase):
    def test_local_install(self):
        original = {}
        with patch.object(app.getpass, "getpass", return_value="temporary"):
            cfg = app._interactive_exo_registry(original)
        self.assertEqual(original, {})
        self.assertEqual(cfg["cloudflare_secret"], "temporary")
        self.assertEqual(cfg["cloudflare_worker_url"], app.DEFAULT_CLOUDFLARE_WORKER_URL)

    def test_cancel(self):
        with patch.object(app.getpass, "getpass", return_value=""):
            with self.assertRaisesRegex(ValueError, "cancelled"):
                app._interactive_exo_registry({})

    def test_worker_errors(self):
        cfg = dict(cloudflare_worker_url="https://test.invalid")
        for error, version, expected in [
            ("missing Cloudflare secret", "", "NOMO secret"),
            ("http 403: denied", "", "denied"),
            ("http 404: Version unavailable", "", "No latest"),
            ("http 404: Version unavailable", "72", "version 72"),
            ("http 404: missing", "", "endpoint missing"),
            ("http 429: busy", "", "rate limit"),
            ("cloudflare cooldown active 35s", "", "35s"),
            ("timed out", "", "timed out"),
            ("http 502: failed", "", "502"),
        ]:
            with self.subTest(error=error), patch.object(app.getpass, "getpass") as prompt, \
                    patch.object(app, "cloudflare_request", return_value=(None, error+" PRIVATE")) as req:
                with self.assertRaisesRegex(ValueError, expected) as exc:
                    app._pull_exo_config(cfg, version)
                self.assertNotIn("PRIVATE", str(exc.exception))
                prompt.assert_not_called()
                req.assert_called_once_with(cfg, "GET", "/exo/config" + ("?version=72" if version else ""))
