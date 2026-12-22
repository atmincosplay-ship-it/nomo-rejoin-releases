import unittest
from unittest.mock import patch

import nomo_rejoin_dev as app


class ExoPicker(unittest.TestCase):
    def test_local_and_cloud_only_offer_installed_profiles(self):
        installed = ["free.noka" + letter for letter in "ABC"]
        saved = ["noka" + letter for letter in "ABCD"] + installed
        cfg = {"tabs": [{"package": p, "enabled": p != installed[1]} for p in saved]}
        picker = app.choose_packages_common
        selections = []

        def capture(*args, **kwargs):
            selections.append(picker(*args, **kwargs))
            return []

        with patch.multiple(app, clear=lambda: None, drain_stdin=lambda: None,
                            banner=lambda *args: None, load_hatcher_config=dict,
                            choose_packages_common=capture), \
                patch.object(app, "get_installed_packages", return_value=installed), \
                patch.object(app, "draw_table") as table, patch("builtins.print"), \
                patch("builtins.input", side_effect=["1", "A", "10", "E", "10", "1", "0"]):
            app.workspace_zip_tools_menu(cfg)
            rows = table.call_args.args[1]
            self.assertEqual([(r[0][0], r[4][0]) for r in rows], list(zip("123", installed)))
        self.assertEqual(selections, [installed, installed[::2], installed[:1]])
