from unittest import TestCase
from unittest.mock import patch
import nomo_rejoin_dev as app


class LocalCloudSetup(TestCase):
    def setUp(self):
        def stub(name, value=None):
            return self.enterContext(patch.object(app, name, return_value=value))
        self.main = dict(local_rejoin_only=True, jsonbin_hatchers_enabled=False)
        self.hatcher = dict(enabled=False, jsonbin_hatchers_enabled=False)
        stub("load_config", self.main)
        stub("load_hatcher_config", self.hatcher)
        self.save = stub("save_config")
        self.save_h = stub("save_hatcher_config")
        stub("clear")
        stub("banner")
        self.ask = stub("_setup_secret", "test-secret")
        self.worker = stub("cloudflare_request", ({"accounts": []}, None))

    def configure(self):
        return app._setup_configure_cloudflare({}, automatic=True, reporting=False)[2]

    def test_downloads_without_reporting(self):
        self.assertTrue(self.configure())
        self.save.assert_called_once_with(self.main)
        self.save_h.assert_called_once_with(self.hatcher)
        for cfg in (self.main, self.hatcher):
            self.assertFalse(cfg["jsonbin_hatchers_enabled"])
            self.assertEqual(cfg["cloudflare_secret"], "test-secret")
        self.assertFalse(self.hatcher["enabled"])
        self.assertTrue(self.main["local_rejoin_only"])
        self.assertTrue(self.configure())
        self.ask.assert_called_once()
        self.assertTrue(all(call.args[1] == "GET" for call in self.worker.call_args_list))

    def test_rejected_secret_removed(self):
        self.worker.return_value = None, "http 403: denied"
        self.assertFalse(self.configure())
        self.assertFalse(self.main["cloudflare_secret"])
        self.assertFalse(self.hatcher["cloudflare_secret"])

    def test_offline_retains_secret(self):
        self.worker.return_value = None, "timed out"
        self.assertFalse(self.configure())
        self.assertEqual(self.main["cloudflare_secret"], "test-secret")
