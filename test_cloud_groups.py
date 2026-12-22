import unittest
from unittest.mock import patch
import nomo_rejoin_dev as app


class CloudGroups(unittest.TestCase):
    def setUp(self):
        self.hatch = dict(username="Alice", user_id="11", role="hatcher")
        self.market = dict(username="Bob", user_id="22", role="market")

    def test_conflict_and_incomplete_results(self):
        for bad in (dict(self.market, user_id="11"), dict(self.market, username="alice"),
                    self.hatch, {}, None):
            with patch.object(app, "cloudflare_request", side_effect=[
                    ({"accounts": [self.hatch]}, None), ({"accounts": [bad]}, None)]):
                with self.assertRaises(ValueError):
                    app._exo_registry({})

    def test_local_cloud_and_unknown(self):
        with patch.object(app, "cloudflare_request", side_effect=[
                ({"accounts": [self.hatch]}, None), ({"accounts": [self.market]}, None)]):
            manifest = dict(cloud_accounts=app._exo_registry({}), market={"11"}, hatching=set())
        variant = app._exotic_master_variant_for_uid
        self.assertEqual(variant(manifest, "11")[0], "hatching")
        self.assertEqual(variant(manifest, "22")[0], "market")
        self.assertEqual(variant(manifest, "11", {"market": {"11"}})[0], "market")
        self.assertIsNone(variant(manifest, "33")[0])

    def test_register_verified_only(self):
        rows = [dict(uid=uid, username=name, pkg=uid, identity_source=source)
                for uid, name, source in [("11", "Alice", "live_cookie_api"),
                    ("22", "Bob", "live_cookie_api"), ("33", "Carl", "cookie_cache")]]
        with patch.multiple(app, load_hatcher_config=lambda: {}, get_installed_packages=lambda: ["11","22","33"],
                hatcher_profiles=lambda *a, **k: [{"package": r["pkg"]} for r in rows],
                _resolve_exo_group_identities=lambda *a: (rows, []),
                _load_exo_uid_groups=lambda: {"market": set()}), \
                patch.object(app, "_exo_registry", side_effect=[{"22":self.market},
                    {"11":self.hatch, "22":self.market}]), \
                patch.object(app, "cloudflare_register_accounts", return_value=(True,"",{})) as post, \
                patch("builtins.input", side_effect=AssertionError("Unexpected confirmation")), patch("builtins.print"), \
                patch.object(app, "save_json") as save:
            app._exo_cloud_menu({}, True)
            self.assertEqual([a["user_id"] for a in post.call_args.args[1]], ["11"])
            self.assertEqual(save.call_args.args[1]["accounts"], [self.hatch, self.market])
