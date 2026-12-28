import unittest
from unittest.mock import patch
import nomo_rejoin_dev as app


class PackagePicker(unittest.TestCase):
    def test_repeat_and_back(self):
        saved = {}
        packages = [dict(package="free.nokaA", username="ConfiguredA"),
                    dict(package="free.nokaB", username="free.nokaB")]
        for name in ("clear", "banner", "pause", "drain_stdin", "clean_cookie"):
            self.enterContext(patch.object(app, name))
        self.enterContext(patch.object(app, "cookie_import_mode_entries", return_value=packages))
        self.enterContext(patch.object(app, "_cookie_cache_read", side_effect=lambda: dict(saved)))
        self.enterContext(patch.object(app, "_cookie_cache_merge_entries", side_effect=lambda rows: saved.update(rows) or True))
        self.enterContext(patch.object(app, "parse_cookie_line", side_effect=[
            ("NewName", None, "dummy"), (None, None, "dummy"), (None, None, "dummy")]))
        submit = self.enterContext(patch.object(app, "inject_and_restart", side_effect=[
            (True, "ok"), (False, "failed"), (True, "ok")]))
        table = self.enterContext(patch.object(app, "draw_table"))
        self.enterContext(patch("builtins.print"))
        with patch("builtins.input", side_effect=["1", "1", "x", "2", "x", "1", "x", "0", "0"]) as prompts:
            app._import_cookie_menu_impl({}, "market")
        self.assertEqual(sum("1/2/0" in call.args[0] for call in prompts.call_args_list), 2)
        self.assertEqual(submit.call_count, 3)
        self.assertEqual([call.args[1][0][-1][0] for call in table.call_args_list],
                         ["-", "NewName", "NewName", "Imported"])
        self.assertEqual(table.call_args.args[1][1][-1][0], "-")
        self.assertNotIn("dummy", str(table.call_args_list))

    def test_display_legacy_names_and_placeholders(self):
        for entry, expected in [(None, "-"), ({"username": "Player_2"}, "Player_2"),
                                ({"username": "free.nokaA", "last_import": 1}, "Imported"),
                                ({"username": "unsafe\nvalue"}, "-")]:
            self.assertEqual(app._package_username_cell("free.nokaA", entry)[0], expected)
