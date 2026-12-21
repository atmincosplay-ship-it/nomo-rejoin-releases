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


class PrivateLinkLaunch(unittest.TestCase):
    def setUp(self):
        self.packages = ["free.noka" + letter for letter in "ABC"]
        self.hcfg = {"hatchers": [
            {"package": pkg, "private_server_id": str(i),
             "private_server_link_code": "old" + str(i)}
            for i, pkg in enumerate(self.packages)]}
        self.cfg = {"private_server_allow_share_only_route": True}
        self.enterContext(patch.multiple(
            app, load_hatcher_config=lambda: self.hcfg, load_booster_config=dict,
            save_hatcher_config=lambda cfg: None, save_booster_config=lambda cfg: None,
            choose_packages_common=lambda *a, **kw: self.packages, pause=lambda: None,
            resolve_roblox_server_share_link=lambda raw: ("", "unresolved")))
        self.enterContext(patch("builtins.print"))

    def check_routes(self, raw, expected):
        with patch("builtins.input", return_value=raw):
            app.set_hatcher_servers(self.cfg)
        for profile in self.hcfg["hatchers"]:
            for refresh in (False, True):
                tab = app.hatcher_profile_to_tab(profile, self.hcfg, self.cfg, refresh)
                target = app.target_link(tab, self.cfg, "hatcher")
                self.assertEqual(app.android_launch_roblox_link(target), expected)

    def test_shared_invite_survives_failed_conversion(self):
        self.check_routes("https://www.roblox.com/share?code=same&type=Server",
                          "roblox://navigation/share_links?code=same&type=Server")
        for profile in app.booster_profiles_with_hatcher_routing({}, self.hcfg):
            self.assertFalse(profile["server_link"])

    def test_direct_access_overrides_old_link_codes(self):
        link = "roblox://placeId=123456789&accessCode=firstsecond"
        self.check_routes(link, link)
        for profile in app.booster_profiles_with_hatcher_routing({}, self.hcfg):
            self.assertEqual(profile["server_link"], link)

    def test_previously_saved_share(self):
        link = "roblox://navigation/share_links?code=same&type=Server"
        profile = dict(self.hcfg["hatchers"][0], server_link=link)
        self.assertEqual(app.hatcher_profile_private_link(profile, {}, self.cfg), link)
        self.cfg["private_server_allow_share_only_route"] = False
        self.assertEqual(app.hatcher_profile_private_link(profile, {}, self.cfg), "")
        self.assertEqual(app.target_link(profile, self.cfg, "hatcher"), "")

    def test_direct_link(self):
        self.check_routes("https://www.roblox.com/games/123456789/?privateServerLinkCode=firstsecond",
                          "roblox://placeId=123456789&linkCode=firstsecond")

    def test_session_notes_ignore_stale_reports(self):
        tabs = [{"package": p, "server_link": "same"} for p in self.packages]
        states = {p: ({"age": 1, "job_id": "one"}, None) for p in self.packages}
        states[self.packages[-1]][0].update(age=180, job_id="two")
        for age, note in [(180, "Same server"), (1, "Different servers")]:
            states[self.packages[-1]][0]["age"] = age
            rows = [{"pkg": p, "status": "Ingame", "note": "ok"} for p in self.packages]
            app.annotate_hatcher_sessions(rows, tabs, states)
            self.assertEqual(rows[0]["note"], note)
            self.assertEqual(rows[-1]["note"], "ok" if age == 180 else note)
