import io
import unittest
from unittest.mock import patch
import nomo_rejoin_dev as app


class ManualRestock(unittest.TestCase):
    def setUp(self):
        self.row = app.hatcher_entry(
            {"server_link": "roblox://placeId=126884695634066&accessCode=11111111-1111-1111-1111-111111111111"},
            {"username": "Test", "pet_count": 6, "divine_known": True,
             "divine_counts": {"Dragonfly": 2}}, None)

    def menu(self, answers):
        with patch.object(app, "backend_read_hatchers", return_value=({"hatchers": {"a": self.row}}, None)) as fetch, \
                patch("builtins.input", side_effect=answers), patch("sys.stdout", new_callable=io.StringIO) as out:
            app.manual_restock_menu({})
            fetch.assert_called_once()
            return out.getvalue()

    def test_detail_opt_in(self):
        summary = self.menu(["1","0","0"])
        self.assertIn("Test 2", summary)
        self.assertNotIn("Dragonfly", summary)
        self.assertIn("Dragonfly x2", self.menu(["1","4","0","0"]))

    def test_empty_and_unavailable(self):
        self.row["divine_counts"] = []
        self.assertIn("Test 0", self.menu(["0"]))
        self.row.pop("divine_known")
        self.assertIn("Test -", self.menu(["0"]))

    def test_join(self):
        with patch.object(app, "open_roblox", return_value=(True, "")) as launch, patch("builtins.input",return_value="2"):
            app._manual_join({"tabs":[{"package":"A"},{"package":"B"}]},self.row)
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0], "B")
            self.assertTrue(launch.call_args.kwargs["soft"])

    def test_species_change(self):
        other = dict(self.row, divine_counts={"Spinosaurus": 2})
        self.assertNotEqual(app.hatcher_signature({}, self.row), app.hatcher_signature({}, other))

    def test_counter_to_cloud(self):
        with patch.object(app, "is_delta_global_tab", return_value=False), \
             patch.object(app, "delta_mapping_conflict_for_tab", return_value=False), \
             patch.object(app, "is_shared_global_executor_tab", return_value=False), \
             patch.object(app, "resolve_state_path"), \
             patch.object(app, "_read_state_json_stable", return_value=self.row):
            state, err = app.read_state({})
            self.assertIsNotNone(state, err)
            self.assertEqual(app.hatcher_entry({}, state, err)["divine_counts"], {"Dragonfly": 2})

    def test_stale_status(self):
        self.row.update(updated_at=1, status="online")
        self.assertIn("No recent Hatcher reports", self.menu(["0"]))
        self.row.update(updated_at=app.now(), status="stale")
        self.assertNotIn("Test", self.menu(["0"]))

    def test_old_accounts_removed_before_numbering(self):
        reports = {"old": dict(self.row, username="Gone", updated_at=app.now()-139*3600)}
        reports["current"] = dict(self.row, username="spirithatch", updated_at=app.now()-840)
        with patch.object(app, "backend_read_hatchers", return_value=({"hatchers": reports}, None)), \
                patch("builtins.input", side_effect=["1", "1", "0", "0"]), \
                patch("sys.stdout", new_callable=io.StringIO) as out, patch.object(app, "_manual_join") as join:
            app.manual_restock_menu({})
            self.assertNotIn("Gone", out.getvalue())
            self.assertIn("1 spirithatch", out.getvalue())
            join.assert_called_once_with({}, reports["current"])

    def test_market_config_dispatch(self):
        with patch.object(app, "manual_restock_menu") as menu, patch.object(app, "save_config"), patch.object(app, "load_config", return_value={}), patch.object(app, "clear"), patch.object(app, "drain_stdin"), patch.object(app, "reset_terminal"), patch("builtins.input", side_effect=["5","5","0","0"]), patch("sys.stdout", new_callable=io.StringIO):
            app.mode_menu({})
            menu.assert_called_once()
