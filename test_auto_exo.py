import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import nomo_rejoin_dev as app


class AutoExo(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        folder = root / "exotichub99"
        folder.mkdir()
        self.file = folder / "123file1.json"
        self.file.write_text('{"idle_team":["mine"]}')
        self.tab = dict(package="a", user_name="user", stat_file=str(root/app.STATE_FOLDER_NAME/"user_state.json"))
        self.state = dict(username="user", user_id="123")
        manifest = dict(parsed={"file1_hatching.json":{"event":True},"file2.json":{"value":1}})
        for k, v in dict(BASE_DIR=root, DELTA_WORKSPACE_BACKUP_DIR=root).items():
            self.enterContext(patch.object(app,k,v))
        for k,v in dict(_pull_exo_config=(3,manifest),_exo_registry={"123":{"role":"hatcher"}},
                        _load_exo_uid_groups={},is_on_hold=False,log_activity=None,
                        package_alive_status=("DEAD","")).items():
            self.enterContext(patch.object(app,k,return_value=v))

    def run_update(self):
        app._auto_exo_before_open({}, {}, self.tab, self.state)

    def test_verify_and_skip_same_version(self):
        self.run_update()
        self.assertEqual(json.loads(self.file.read_text()), {"idle_team":["mine"],"event":True})
        self.assertEqual(app._dashboard_metadata()["versions"]["a"]["123"],3)
        with patch.object(app,"install_exotic_master_plan") as install:
            self.run_update()
            install.assert_not_called()

    def test_rollback(self):
        original = self.file.read_bytes()
        with patch.object(app,"_verify_exotic_install_plan",return_value=[]):
            with self.assertRaises(ValueError):
                self.run_update()
        self.assertEqual(self.file.read_bytes(),original)
        self.assertFalse(self.file.with_name("123file2.json").exists())

    def test_skip_running(self):
        with patch.object(app,"package_alive_status",return_value=("ALIVE","")):
            self.run_update()
        self.assertNotIn("event", self.file.read_text())
