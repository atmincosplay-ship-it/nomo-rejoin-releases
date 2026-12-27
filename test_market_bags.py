import unittest
from unittest.mock import patch

import nomo_rejoin_dev as app


class MarketBags(unittest.TestCase):
    def setUp(self):
        self.cfg = dict(restock_below=50, ready_market_at=200, idle_min_pet_to_market=50)

    def route(self, pets, target, age=0, pkg="new"):
        with patch.object(app, "now", return_value=1000):
            return app.market_pet_route_decision(
                pets, target, self.cfg, {"last_gain_ts": 1000-age}, pkg
            )["action"]

    def test_legacy_settings(self):
        self.assertEqual(self.route(9, "market"), "restock")
        self.assertEqual(self.route(10, "market"), "stay")
        self.assertEqual(self.route(54, "restock"), "stay")
        for count in (55, 60):
            self.assertEqual(self.route(count, "restock"), "market")

    def test_idle_no_bounce(self):
        self.assertEqual(self.route(9, "restock", 301), "stay")
        self.assertEqual(self.route(10, "restock", 299), "stay")
        self.assertEqual(self.route(10, "restock", 300), "market")

    def test_mixed_packages(self):
        self.cfg.update(tabs=[{"package": "old"}])
        with patch("builtins.input", side_effect=["1", "235", "0"]), patch.object(app, "save_config"), patch("builtins.print"):
            app.edit_market_bags(self.cfg)
        self.assertEqual(app.market_bag_rules(self.cfg, "old"), (45, 200, 45))
        self.assertEqual(self.route(55, "restock", pkg="old"), "stay")
        self.assertEqual(self.route(55, "restock"), "market")

    def test_lower_custom_limits(self):
        self.cfg.update(restock_below=4, ready_market_at=40, idle_min_pet_to_market=6)
        self.assertEqual(app.market_bag_rules(self.cfg), (4, 40, 6))
