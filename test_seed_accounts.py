import unittest
import nomo_rejoin_dev as app


class SeedAccounts(unittest.TestCase):
    def test_empty_initial_config(self):
        self.assertEqual(app.DEFAULT_CONFIG["tabs"], [])
        self.assertEqual(app.DEFAULT_HATCHER_CONFIG["hatchers"], [])
        self.assertEqual(app.DEFAULT_BOOSTER_CONFIG["boosters"], [])
        self.assertEqual(app._new_tab_for_package("free.nokaB")["user_name"], "free.nokaB")

    def test_upgrade(self):
        data = {}
        for section, (field, key, names) in app._LEGACY_EXAMPLES.items():
            rows = [{"package":"premium.noka"+letter, key:name} for letter,name in zip("ABCD",names)]
            rows.extend([dict(package="free.nokaA", **{key:"spirithatchA"}),
                         dict(package="premium.nokaB", **{key:"MySeller"}),
                         dict(package="premium.nokaC", user_id="42", **{key:names[2]})])
            data[section] = {field:rows}
        self.assertTrue(app._remove_seed_accounts(data))
        self.assertFalse(app._remove_seed_accounts(data))
        for section, (field, key, names) in app._LEGACY_EXAMPLES.items():
            self.assertEqual([r[key] for r in data[section][field]], ["spirithatchA","MySeller",names[2]])
            self.assertEqual(len(data["_retired_seed_profiles"][section]),4)

    def test_restart_and_autoexec(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import json
        with TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "nomo.json"
            path.write_text(json.dumps({"market":{"tabs":[
                {"package":"premium.nokaA","user_name":"nomomarket1"}]},
                "hatcher":{"hatchers":[{"package":"free.nokaA","hatcher_name":"spirithatchA"}]}}))
            with patch.multiple(app, BASE_DIR=root, NOMO_FILE=path, NOMO_LAST_GOOD_FILE=root/"backup",
                                _NOMO_CACHE=dict(app._NOMO_CACHE, data=None)):
                for _ in range(2):
                    app._NOMO_CACHE["data"] = None
                    data = app._nomo_read_all()
                    self.assertEqual(data["market"]["tabs"], [])
                    self.assertEqual(data["hatcher"]["hatchers"][0]["hatcher_name"], "spirithatchA")
                self.assertEqual(json.loads(path.read_text())["market"]["tabs"], [])
        loader = app.pet_counter_autoexec_source()
        self.assertIn(app.NOMO_PET_COUNTER_URL, loader)
        self.assertLess(loader.index("game:HttpGet(COUNTER_URL"), loader.index("local cached = readCachePath"))

    def test_autoexec_and_executor_path_picker(self):
        from unittest.mock import patch
        installed = ["free.noka" + suffix for suffix in "ABC"]
        real = [dict(package=pkg, enabled=True, user_name="spirithatch"+pkg[-1]) for pkg in installed]
        old = [dict(package="premium.noka"+suffix, user_name=name, enabled=False)
               for suffix, name in zip("ABCD", ["nomomarket1", "nomomarket2", "nomostock1", "nomostock2"])]
        cfg = {"tabs": old + real}
        app._remove_seed_accounts({"market": cfg})
        with patch.object(app, "get_installed_packages", return_value=installed):
            for configured in (True, False):
                entries = app.package_registry_entries(cfg, include_discovered=not configured,
                                                       configured_only=configured)
                self.assertEqual([e["package"] for e in entries], installed)
                self.assertEqual([e["username"] for e in entries], [t["user_name"] for t in real])
