import unittest
from unittest.mock import patch

import nomo_rejoin_dev as app


class PrivateLinkPicker(unittest.TestCase):
    def test_installed_profiles_only(self):
        installed = ["free.noka" + letter for letter in "ABC"]
        saved = ["noka" + letter for letter in "ABCD"] + installed
        cfg = {"tabs": [{"package": p, "enabled": p != installed[1]} for p in saved]}
        picker = app.choose_packages_common
        selected = []

        def capture(*args, **kwargs):
            selected.append(picker(*args, **kwargs))
            return []  # Stop before editing any links.

        with patch.multiple(app, clear=lambda: None, drain_stdin=lambda: None,
                            banner=lambda *args: None, load_hatcher_config=dict,
                            choose_packages_common=capture), \
                patch.object(app, "get_installed_packages", return_value=installed) as scan, \
                patch.object(app, "draw_table") as table, patch("builtins.print"), \
                patch("builtins.input", side_effect=["1", "A", "E"]):
            for _ in range(3):
                app.set_hatcher_servers(cfg)
            rows = table.call_args.args[1]
            self.assertEqual([(r[0][0], r[4][0]) for r in rows],
                             list(zip("123", installed)))
            scan.return_value = []
            app.set_hatcher_servers(cfg)
        self.assertEqual(selected, [installed[:1], installed, installed[::2], []])
