import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import nomo_rejoin_dev as app


class PandoraImport(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.plan = []
        self.files = {}
        for user in ("A", "B"):
            folder = self.root / user
            self.plan.append(dict(folder=folder, username=user))
            for name, rel in app._PANDORA_FILES.items():
                path = folder / rel
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_text(json.dumps(dict(userKey=user, teams={"core": {"selectedPets": [user]}})))
                self.files[name] = dict(userKey="source", teams={"core": {"delay": 1}}, enabled=True)

    def test_preserve_and_backup(self):
        backup = self.root / "backup"
        self.assertEqual(app._pandora_apply(self.plan, self.files, backup), 16)
        for user in ("A", "B"):
            data = json.loads((self.root / user / "config.json").read_text())
            self.assertEqual(data["userKey"], user)
            self.assertEqual(data["teams"]["core"], {"selectedPets": [user], "delay": 1})
            self.assertNotIn("enabled", json.loads((backup / user / "config.json").read_text()))
        self.assertEqual(app._pandora_apply(self.plan, self.files, backup), 0)

    def test_rollback(self):
        write = app._exo_atomic_write_bytes
        def fail(path, data):
            if path.name == "config.json":
                raise OSError("failed")
            write(path, data)
        with patch.object(app, "_exo_atomic_write_bytes", side_effect=fail), self.assertRaises(OSError):
            app._pandora_apply(self.plan, self.files, self.root / "backup")
        path = self.root / "A" / app._PANDORA_FILES["ui_lib.json"]
        self.assertNotIn("enabled", json.loads(path.read_text()))

    def test_reject_extra_path(self):
        self.files["../other.json"] = {"x": 1}
        path = self.root / "export"
        path.write_text(json.dumps(dict(format="pandora-hatch-config", v=1, files=self.files)))
        with self.assertRaises(ValueError):
            app._pandora_export(path)

    def test_pull_version(self):
        doc = dict(format="pandora-hatch-config", v=1, files=self.files)
        response = dict(ok=True, version=2, archive=json.dumps(doc))
        with patch.object(app, "cloudflare_base_url", return_value="https://test.invalid"), \
                patch.object(app, "cloudflare_request", return_value=(response, None)) as request:
            self.assertEqual(app._pull_pandora_config({}, "")[1], self.files)
            request.assert_called_with({}, "GET", "/pandora/config")
            with self.assertRaises(ValueError):
                app._pull_pandora_config({}, "1")
