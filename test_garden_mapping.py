from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import nomo_rejoin_dev as app


class Mapping(TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.home / ".nomo/garden-accounts.json"
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.enterContext(patch.object(app, "pause"))
        self.enterContext(patch.object(app, "now", return_value=1000))
        self.enterContext(patch.object(app, "load_hatcher_config", return_value={}))
        self.enterContext(patch.object(app, "hatcher_profiles", return_value=[]))
        self.tab = dict(package="free.nokaA", user_name="Old", user_id="1",
                        server_link="roblox://placeId=126884695634066&linkCode=abc")
        self.state = dict(username="New", user_id="2", ts=999, place_id="126884695634066", job_id="g")
        self.cfg = dict(tabs=[self.tab])

    def change(self, name="New", confirm="y"):
        with patch.object(app, "read_state", return_value=(self.state, None)), patch(
                "builtins.input", side_effect=[name, confirm]):
            app._garden_refresh([self.tab], self.cfg["tabs"], self.path)

    def test_assign_and_restore(self):
        self.path.parent.mkdir()
        history = self.path.parent / "garden-400.json"
        history.write_text('{"1":true}')
        self.change()
        mapped, = app.garden_tracker_tabs(self.cfg)
        self.assertEqual(app._rotation_identity(mapped, self.state), "2")
        self.assertEqual(app._rotation_route(mapped, [], {}), "")
        self.assertEqual(self.tab["user_name"], "Old")
        self.change("-")
        self.assertEqual(app.garden_tracker_tabs(self.cfg), [self.tab])
        self.assertEqual(history.read_text(), '{"1":true}')

    def test_reject_unverified(self):
        for diff in (dict(ts=960), dict(username="Old"), dict(user_id=""), dict(disconnected=True)):
            with patch.dict(self.state, diff), self.assertRaises(ValueError):
                self.change()
        self.assertFalse(self.path.exists())

    def test_cancel_and_duplicate(self):
        self.change(confirm="n")
        self.cfg["tabs"].append(dict(package="free.nokaB", user_name="NEW"))
        with self.assertRaises(ValueError):
            self.change()
        self.assertFalse(self.path.exists())

    def test_isolated_counter_replaces_old_account(self):
        self.tab["stat_file"] = "/storage/emulated/0/RobloxClone001/Workspace/Old_state.json"
        with patch.object(app, "read_state", return_value=(self.state, None)):
            mapped, = app.garden_tracker_tabs(self.cfg)
            self.assertEqual(mapped["user_id"], "2")
            self.assertEqual(mapped["user_name"], "New")
            self.assertEqual(self.tab["user_name"], "Old")
            self.assertTrue(mapped["_garden_reassigned"])

    def test_no_shared_or_stale_auto_assignment(self):
        self.tab["stat_file"] = "/storage/emulated/0/shared/Old_state.json"
        with patch.object(app, "read_state", return_value=(self.state, None)) as read:
            self.assertEqual(app.garden_tracker_tabs(self.cfg), [self.tab])
            read.assert_not_called()
            self.tab["stat_file"] = "/storage/emulated/0/RobloxClone001/Workspace/Old_state.json"
            self.state["ts"] = 940
            self.assertEqual(app.garden_tracker_tabs(self.cfg), [self.tab])
            self.state["ts"] = 999
            self.cfg["tabs"].append(dict(self.tab, package="free.nokaB"))
            self.assertFalse(app._garden_sync_accounts(self.cfg["tabs"]))

    def test_refresh_supersedes_manual_mapping(self):
        self.change()
        with patch.object(app, "get_username_from_package_api", return_value=("Third", 3)), patch.object(
                app, "save_config"), patch.object(app, "normalize_delta_global_mappings", return_value=False):
            app.refresh_usernames_for_packages(self.cfg, ["free.nokaA"])
        mapped, = app.garden_tracker_tabs(self.cfg)
        self.assertEqual((mapped["user_name"], mapped["user_id"]), ("Third", "3"))

    def test_skip_locked_rotation_and_duplicate_candidates(self):
        import fcntl
        self.path.parent.mkdir()
        with (self.path.parent / "rotation.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertFalse(app._garden_sync_accounts([self.tab], {"free.nokaA": ("New", "2")}))
        tabs = [self.tab, dict(package="free.nokaB", user_name="Bob")]
        self.assertFalse(app._garden_sync_accounts(tabs, {t["package"]: ("New", "2") for t in tabs}))

    def test_report_before_refresh_cannot_undo_mapping(self):
        self.tab["stat_file"] = "/storage/emulated/0/RobloxClone001/Workspace/Old_state.json"
        app._garden_sync_accounts([self.tab], {"free.nokaA": ("Third", "3")})
        with patch.object(app, "read_state", return_value=(self.state, None)):
            self.assertEqual(app.garden_tracker_tabs(self.cfg)[0]["user_name"], "Third")
