import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import nomo_rejoin_dev as app


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.t = 1800000000
        self.enterContext(patch.object(app, "now", return_value=self.t))
        self.enterContext(patch.object(app, "BASE_DIR", Path(self.enterContext(tempfile.TemporaryDirectory()))))
        self.enterContext(patch.object(app, "load_hatcher_config", return_value={}))
        self.enterContext(patch.object(app, "cloudflare_read_hatchers", return_value=({}, "offline")))
        self.enterContext(patch("builtins.print"))
        self.cfg = {"cloudflare_worker_url": "https://example.invalid"}
        self.row = dict(username="Test", role="market", user_id="123", last_online=self.t-30*86400)
        self.remote = None
        self.writes = []
        self.enterContext(patch.object(app, "cloudflare_request", side_effect=self.request))

    def request(self, cfg, method, path, payload=None):
        if method == "POST":
            self.writes.append((path, payload))
            return {"ok": True}, None
        return {"accounts":[self.row] if "role=market" in path else [], "cleanup":self.remote}, None

    def menu(self, *answers):
        with patch("builtins.input", side_effect=answers):
            app._cleanup_menu(self.cfg)

    def test_no_inference_from_registration(self):
        for row in ({}, {"updated_at":self.t-99*86400}, {"last_online":self.t+1},
                    {"ban_status":"banned"}, {"last_online":"broken"}):
            self.assertIsNone(app._account_advice(row)[2])
        self.assertEqual(app._account_advice({"last_online":self.t-7*86400})[1], "review 7d")
        self.assertEqual(app._account_advice({"permanently_banned":True})[2], 0)
        self.assertEqual(app._account_advice({"banned_until":self.t+3600})[2], self.t+3600)

    def test_local_preview_archive_and_restore(self):
        self.menu("s", "n")
        self.assertFalse(app._local_cleanup(self.cfg))
        self.menu("s", "y")
        self.assertEqual(app.cloudflare_read_accounts(self.cfg), ([], None))
        accounts = app._exo_registry(self.cfg)
        self.assertTrue(accounts["123"]["excluded"])
        self.assertIsNone(app._exotic_master_variant_for_uid(
            {"cloud_accounts":accounts}, "123", {"market":{"123"}})[0])
        self.assertFalse(app._local_cleanup({"cloudflare_worker_url":"https://other.invalid"}))
        self.menu("r", "1", "y")
        self.assertEqual(len(app.cloudflare_read_accounts(self.cfg)[0]), 1)
        self.assertFalse(self.writes)

    def test_pause_expires(self):
        self.menu("p", "1", "2", "y")
        self.assertFalse(app.cloudflare_read_accounts(self.cfg)[0])
        with patch.object(app, "now", return_value=self.t+7200):
            self.assertTrue(app.cloudflare_read_accounts(self.cfg)[0])

    def test_shared_revision(self):
        self.remote = {"revision":4, "entries":{}}
        self.menu("a", "1", "y")
        self.assertEqual(self.writes, [("/accounts/cleanup", {"revision":4, "entries":{"123":0}})])
        self.remote["entries"] = {"123":0}
        self.assertFalse(app.cloudflare_read_accounts(self.cfg)[0])

    def test_offline_exclusion_beats_market_fallback(self):
        manifest = dict(hatching=set(), market=set(), excluded={"123"})
        self.assertEqual(app._exotic_master_variant_for_uid(manifest, "123")[2], "excluded")
        self.assertEqual(app._exotic_master_variant_for_uid(manifest, "456")[2], "rest_market")
