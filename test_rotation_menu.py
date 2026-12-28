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
