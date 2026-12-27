from unittest import TestCase
from unittest.mock import patch
import nomo_rejoin_dev as app


class Routes(TestCase):
    tab = dict(package="free.nokaC", user_name="Cora", user_id="8")
    profile = dict(package="free.nokaC", hatcher_name="Cora", private_server_owner_id="8",
                   private_server_access_code="local-test", private_server_place_id="126884695634066")

    def test_private_by_package(self):
        route = app._rotation_route(self.tab, [dict(self.profile, package="free.nokaA"), self.profile],
                                    {"use_su": True})
        self.assertEqual(route, "roblox://placeId=126884695634066&accessCode=local-test")

    def test_no_private_link(self):
        self.assertEqual(app._rotation_route(self.tab, [dict(self.profile, package="free.nokaA")], {}),
                         app.DEFAULT_RESTOCK_LINK)

    def test_bad_private_does_not_fall_back(self):
        for change in [dict(private_server_place_id="999"), dict(private_server_owner_id="2"),
                       dict(hatcher_name="Alice"), dict(private_server_id="42", private_server_access_code="")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                app._rotation_route(self.tab, [dict(self.profile, **change)], {"use_su": True})

    def test_launch_in_both_modes(self):
        for test in [True, False]:
            link = app._rotation_route(self.tab, [self.profile], {"use_su":True})
            with patch.object(app, "package_alive_status", return_value=("DEAD","")), patch.object(
                    app, "open_roblox", return_value=(False, "offline")) as launch:
                app._rotation_visit(dict(self.tab, _rotation_link=link), {}, {}, None, testing=test)
                self.assertEqual(launch.call_args.args[1], link)


class Replacement(TestCase):
    pkg = "free.nokaC"
    report = dict(ts=1800000000, user_id="8", username="Cora", job_id="garden", write_seq=7)
    windows = "Window #0 Window{abc u0 com.android.launcher/.Home}"

    def setUp(self):
        self.cfg = {"_rotation_tabs": {self.pkg: Routes.tab}}
        def replace(name, **kw):
            hook = patch.object(app, name, **kw)
            self.addCleanup(hook.stop)
            return hook.start()
        self.snapshot = replace("_rotation_snapshot", return_value={self.pkg: ({"8265"}, set())})
        self.dump = replace("_window_dump", return_value=self.windows)
        self.reporter = replace("read_state", return_value=(self.report, None))
        replace("now", return_value=1800000040)
        replace("_rejoin_only_sleep", return_value=True)

    def test_confirm_then_recheck(self):
        self.assertTrue(app._rotation_background(self.pkg, self.cfg, {"8265"}))
        self.assertTrue(app._rotation_available(self.pkg, self.cfg))
        self.reporter.return_value = dict(self.report, write_seq=8), None
        with self.assertRaisesRegex(ValueError, "Background state changed"):
            app._rotation_available(self.pkg, self.cfg)

    def test_block_task_unreadable_or_different_process(self):
        for ids, tasks in [({"8265"}, {"12"}), ({"8265"}, None), (None, None), ({"1"}, set())]:
            self.snapshot.return_value = {self.pkg: (ids, tasks)}
            self.assertFalse(app._rotation_background(self.pkg, self.cfg, {"8265"}))

    def test_block_window_or_unknown(self):
        for dump in ["", self.windows + "\nWindow #1 Window{123 u0 free.nokaC/.Home}"]:
            self.dump.return_value = dump
            self.assertFalse(app._rotation_background(self.pkg, self.cfg, {"8265"}))

    def test_block_active_counter(self):
        self.reporter.side_effect = [(self.report, None), (dict(self.report, ts=1800000040), None)]
        self.assertFalse(app._rotation_background(self.pkg, self.cfg, {"8265"}))

    def test_rotation_continues_without_signalling_replacement(self):
        with patch.object(app, "_configured_clone_packages", return_value=[]), patch.object(
                app, "package_pids_checked", side_effect=[(True,[7459],""), (True,[7459],""),
                                                        (True,[8265],"")]), patch.object(
                app, "_kill_exact_package_pids") as kill, patch.object(app.time, "sleep"), patch.object(
                app, "log_activity"):
            app._rotation_close(self.pkg, self.cfg)
            self.assertIn(self.pkg, self.cfg["_rotation_idle"])
            self.assertEqual(kill.call_count, 1)
            self.assertEqual(kill.call_args.args[1], [7459])


class SharedStop(TestCase):
    def test_regular_stop_refocuses_unchanged_peer(self):
        cfg = {"tabs": [{"package": "free.nokaA"}, {"package": "free.nokaC"}]}
        snapshot = {"free.nokaA": ({"11"}, {"316"}), "free.nokaC": ({"12"}, {"330"})}
        with patch.object(app, "_sibling_pid_snapshot", return_value=({"free.nokaA": [11]}, [])), patch.object(
                app, "_sibling_activity_snapshot", return_value=({}, [])), patch.object(
                app, "_verify_sibling_pid_snapshot", return_value=(True, "")), patch.object(
                app, "_verify_sibling_activity_snapshot", return_value=(True, "", [])), patch.object(
                app, "_rotation_snapshot", return_value=snapshot), patch.object(
                app, "package_pids_checked", side_effect=[(True, ids, "") for ids in [[12], [12], [], []]]), patch.object(
                app, "_kill_exact_package_pids"), patch.object(app.time, "sleep"), patch.object(
                app, "log_activity"), patch.object(app, "_rotation_restore_window", return_value="OK") as restore:
            self.assertTrue(app.force_stop_package("free.nokaC", cfg)[0])
            self.assertEqual(restore.call_count, 1)
            self.assertEqual(restore.call_args.args[1], "free.nokaA")
            self.assertEqual(restore.call_args.kwargs["expected"], snapshot["free.nokaA"])
