import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import nomo_rejoin_dev as app


class FreshInstall(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(app, "DELTA_WORKSPACE_BACKUP_DIR", self.root / "backup"))
        self.source = "12345678-1234-1234-1234-123456789abc"
        self.master = {"parsed": {"file1_hatching.json": {
            "auto_ascend": True, "teams": [self.source], "pet_uuid": self.source,
            "nested": [{"id": self.source, "keyed": {self.source: True}}],
            "giftpets": {"allow_pet_list": ["Bee"]}},
            "file2.json": {"selected_pet_uuids": [self.source]}}}
        self.items = [dict(pkg=f"pkg{i}", username=f"user{i}", uid=str(i),
                           identity_source="live_cookie_api", file1_name="file1_hatching.json",
                           exo_dir=self.root / str(i)) for i in range(1, 16)]

    def test_fifteen_first_launch(self):
        self.assertTrue(app._exo_preflight_existing_file1(self.items, cloud=True)[0])
        self.assertTrue(app.install_exotic_master_plan(self.master, self.items)[0])
        self.assertTrue(all(ok for _, ok, _ in app._verify_exotic_install_plan(self.master, self.items)))
        files = list(self.root.glob("*/*.json"))
        self.assertEqual(len(files), 30)
        for path in files:
            self.assertNotIn(self.source, path.read_text())
        data = json.loads((self.root / "1/1file1.json").read_text())
        self.assertEqual(data["teams"], [])
        self.assertTrue(data["auto_ascend"])
        self.assertEqual(data["giftpets"]["allow_pet_list"], ["Bee"])

    def test_existing_damaged_and_new(self):
        for n, text in [(1, '{"teams":["mine"]}'), (2, "broken")]:
            (self.root / str(n)).mkdir()
            (self.root / str(n) / f"{n}file1.json").write_text(text)
        ok, failures, rows = app._exo_preflight_existing_file1(self.items[:3], cloud=True)
        self.assertFalse(ok)
        self.assertEqual(len(failures), 1)
        plan = [row[0] for row in rows]
        self.assertTrue(app.install_exotic_master_plan(self.master, plan)[0])
        self.assertEqual(json.loads((self.root / "1/1file1.json").read_text())["teams"], ["mine"])
        self.assertEqual((self.root / "2/2file1.json").read_text(), "broken")
        self.assertFalse((self.root / "2/2file2.json").exists())
        self.assertTrue((self.root / "3/3file1.json").exists())

    def test_cloud_only_live_and_recheck(self):
        plan = self.items[:1]
        self.assertFalse(app._exo_preflight_existing_file1(plan)[0])
        with patch.dict(plan[0], identity_source="cached"):
            self.assertFalse(app._exo_preflight_existing_file1(plan, cloud=True)[0])
        self.assertTrue(app._exo_preflight_existing_file1(plan, cloud=True)[0])
        (self.root / "1").mkdir()
        path = self.root / "1/1file1.json"
        path.write_text('{"teams":["mine"]}')
        self.assertFalse(app.install_exotic_master_plan(self.master, plan)[0])
        self.assertTrue(app._exo_preflight_existing_file1(plan, cloud=True)[0])
        path.unlink()
        self.assertFalse(app.install_exotic_master_plan(self.master, plan)[0])
