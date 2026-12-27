import unittest
from pathlib import Path
import nomo_rejoin_dev as app


class CoinTracker(unittest.TestCase):
    def test_auto_refresh_and_enter(self):
        from unittest.mock import patch
        from io import StringIO
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as home, patch.object(Path, "home", return_value=Path(home)), \
                patch.object(app, "garden_tracker_tabs", return_value=[dict(user_name="Noka")]), \
                patch.object(app, "read_state", return_value=(None, "missing")) as read, \
                patch.object(app, "draw_table"), patch.object(app.sys, "stdout", StringIO()), \
                patch.object(app.sys, "stdin", StringIO("r\n\n")), \
                patch.object(app.select, "select", side_effect=[([], [], []), ([1], [], []), ([1], [], [])]):
            app.garden_coin_tracker({})
            self.assertEqual(read.call_count, 3)

    def test_progress(self):
        done = {}
        state = dict(username="Noka", user_id="123", age=3, ts=1)
        def row(value):
            return app.garden_coin_row({}, dict(state, garden_coins=value), done)[1:4]
        for invalid in (None, False, -1, 1.2):
            self.assertEqual(row(invalid), ("-", "-", "No data"))
        self.assertEqual(row(0), (0, 400, "Recent"))
        self.assertEqual(row(390), (390, 10, "Recent"))
        self.assertEqual(row(400), (400, 0, "Done"))
        self.assertEqual(row(20), (20, 0, "Done"))
        state.update(user_id="124", age=300)
        self.assertEqual(row(10), (10, 390, "Last seen"))
        state.update(garden_coins=500)
        self.assertEqual(app.garden_coin_row({"user_name":"Another"}, state, done)[3], "Mismatch")
        self.assertNotIn("124", done)

    def test_embedded_counter(self):
        self.assertIn(Path("nomo_pet_counter.lua").read_text().rstrip(), Path(app.__file__).read_text())

    def test_lifetime_vs_balance(self):
        for n in (None, -1, False, 2.5):
            self.assertEqual(app.ascension_progress({"total_rebirths": n}), ("-", "-", "-"))
        self.assertEqual(app.ascension_progress({"total_rebirths": 0}), (0, 0, "1T"))
        state = dict(total_rebirths=40, garden_coins=200, username="A", user_id="1", age=5)
        self.assertEqual(app.ascension_progress(state), (40, 400, "41T"))
        self.assertEqual(app.garden_coin_row({}, state, {})[1:4], (200, 200, "Recent"))

    def test_tracker_ignores_examples_before_deduplication(self):
        from unittest.mock import patch
        profiles = [dict(package="free.noka" + suffix, hatcher_name="spirithatch" + suffix)
                    for suffix in "ABC"]
        cfg = dict(tabs=[])
        with patch.object(app, "load_hatcher_config", return_value={}), \
                patch.object(app, "hatcher_profiles", return_value=profiles):
            self.assertEqual([t["user_name"] for t in app.garden_tracker_tabs(cfg)],
                             ["spirithatchA", "spirithatchB", "spirithatchC"])
            profiles[0]["package"] = "premium.nokaA"
            self.assertEqual(app.garden_tracker_tabs(cfg)[0]["user_name"], "spirithatchA")
            cfg["tabs"].append(dict(package="premium.nokaB", user_name="MySeller"))
            self.assertEqual(app.garden_tracker_tabs(cfg)[0]["user_name"], "MySeller")
            self.assertEqual(len(cfg["tabs"]), 1)

    def test_cooldown_refresh(self):
        for seconds, age, expected in [(14400, 5, "03:59:55"), (3, 3, "Clear"),
                                       (0, 0, "Clear"), (0, 61, "Stale"),
                                       (0, -1, "Stale"), (None, 3, "-"), (False, 3, "-")]:
            self.assertEqual(app.garden_cooldown(dict(ascension_cooldown=seconds, age=age)), expected)
