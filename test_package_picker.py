import unittest
from unittest.mock import patch
import nomo_rejoin_dev as app


class PackagePicker(unittest.TestCase):
    def setUp(self):
        for name in ("clear", "banner", "pause", "drain_stdin"):
            self.enterContext(patch.object(app, name))
        self.enterContext(patch.object(app, "cookie_import_mode_entries", return_value=[
            dict(package="free.nokaA", username="ConfiguredA")]))
        self.table = self.enterContext(patch.object(app, "draw_table"))

    def test_configured_account_only(self):
        with patch("builtins.input", return_value="1"), patch.object(app, "_cookie_cache_read") as cache:
            self.assertEqual(app.choose_cookie_package_for_mode({}, "market"), "free.nokaA")
        cache.assert_not_called()
        self.assertEqual(self.table.call_args.args[0], ["No", "Package", "Configured account"])

    def test_cancel_entry_returns_to_menu(self):
        with patch("builtins.input", side_effect=["1", "1", "", "0"]) as prompts:
            app._import_cookie_menu_impl({}, "market")
        self.assertEqual(prompts.call_args_list[0], prompts.call_args_list[-1])
        self.table.assert_called_once()
