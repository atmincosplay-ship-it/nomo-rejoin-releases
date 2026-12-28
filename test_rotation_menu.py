from unittest import TestCase
from unittest.mock import patch
import nomo_rejoin_dev as app


class RotationMenu(TestCase):
    def test_actions(self):
        with patch.object(app, "draw_boxed_menu") as menu, patch("builtins.print"):
            for number, key in enumerate(["0", "", "t", "d", "w", "m", "n", "h"]):
                for value in (str(number), key.upper()):
                    with patch("builtins.input", return_value=value):
                        self.assertEqual(app._rotation_action({}, 15), key)
            self.assertEqual([r[0] for r in menu.call_args.args[0]], list("12345670"))
            with patch("builtins.input", side_effect=["9", "0"]):
                self.assertEqual(app._rotation_action({}, 1), "0")

    def test_totals(self):
        accounts = {i: [f"pkg{i}", f"user{i}", coins, status, 0]
                    for i, (coins, status) in enumerate([
                        (400, "Done"), (20, "Verified +10"), (None, "Check"),
                        (0, "Cooldown"), (10, "Low funds"), (None, "Deferred"),
                        (10, "No fresh data"), (10, "Awaiting ascension")])}
        with patch("builtins.print") as out, patch.object(app, "draw_table"):
            app._rotation_dashboard({}, accounts, [], "Next")
            self.assertIn("1/8 reached 400 | Coins 450 (6/8 reported)", str(out.call_args_list))
            self.assertIn("Verified (+10) 1 | Cooldown 1 | Pending 2 | Failed 2 | Low funds 1", str(out.call_args_list))

    def test_large_table_precedes_both_totals(self):
        accounts = {i: [f"pkg{i}", f"user{i}", 10, "Check", 0] for i in range(15)}
        with patch("builtins.print") as out, patch.object(app, "draw_table",
                side_effect=lambda *a, **kw: print("last row")):
            app._rotation_dashboard({}, accounts, [], "Next")
        lines = [c.args[0] for c in out.call_args_list]
        pos = lines.index("last row")
        self.assertIn("0/15 reached 400", lines[pos+1])
        self.assertIn("Pending 15", lines[pos+2])

    def test_retirement_survives_missing_report_and_allows_replacement(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as folder, patch.object(app, "read_state", return_value=(None, "missing")), patch.object(
                app, "_rotation_prepare") as prepare, patch.object(app, "_setup_yes_no", return_value=True), patch.object(
                app, "_rejoin_only_poll_stop", return_value=True):
            root = Path(folder)
            (root / "garden-400.json").write_text('{"1":true}')
            old = dict(package="A", user_name="Alice", user_id="1")
            other = dict(package="B", user_name="Bob", user_id="2")
            cfg = {}
            app._run_garden_rotation(cfg, [old, other], root)
            prepare.assert_called_once_with(cfg, [other])
            self.assertEqual(cfg["_rotation_selected"], ["B"])
            new = dict(package="A", user_name="Cora", user_id="3")
            app._run_garden_rotation(cfg, [new], root)
            self.assertEqual(prepare.call_args.args[1], [new])
