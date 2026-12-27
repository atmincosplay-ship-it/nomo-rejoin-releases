import unittest
from unittest.mock import patch, Mock

import nomo_rejoin_dev as app


class WindowRecovery(unittest.TestCase):
    pkg = "free.nokaA"
    hidden = "  Window #2 Window{abc u0 free.nokaA/.Main}:\n    isVisible=false"
    visible = hidden.replace("false", "true")

    def test_exact_window_only(self):
        self.assertFalse(app._window_visibility(self.hidden, self.pkg))
        self.assertTrue(app._window_visibility(self.hidden + "\n" + self.visible, self.pkg))
        self.assertIsNone(app._window_visibility(self.visible, "free.noka"))
        self.assertFalse(app._window_hidden("Permission Denial", self.pkg))
        self.assertFalse(app._window_hidden("mLastFocus=Window{abc u0 free.nokaA/.Main}", self.pkg))

    def test_restore_running_peers_even_when_visible(self):
        pair = ({"17"}, {"316"})
        with patch.object(app, "_configured_clone_packages", return_value=[]), patch.object(
                app, "_window_dump", return_value=self.visible), patch.object(
                app, "_rotation_restore_window", return_value="restored") as restore, patch.object(app, "log_activity"):
            app._restore_lost_windows("free.nokaC", {}, {self.pkg: pair, "free.nokaB": pair})
            self.assertEqual(restore.call_count, 2)
            self.assertEqual(restore.call_args_list[-1].args[1], "free.nokaB")
            self.assertEqual(restore.call_args.kwargs["expected"], pair)

    def test_changed_task_never_focused(self):
        with patch.object(app, "_rotation_snapshot", return_value={self.pkg: ({"17"}, {"317"})}), patch.object(
                app, "shell_timeout") as cmd:
            app._rotation_restore_window({}, self.pkg, expected=({"17"}, {"316"}))
            cmd.assert_not_called()

    def test_recovery_requires_new_matching_session(self):
        state = dict(ts=1800000002, username="Alice", user_id="7", place_id="126884695634066",
                     session_signal="linked", job_id="garden")
        tab = dict(package=self.pkg, user_name="Alice")
        for change in ({}, {"ts": 1800000000}, {"username":"Bob"}, {"place_id":"1"},
                       {"job_id":""}, {"session_signal":"no_game"}, {"disconnected":True}):
            with self.subTest(change=change), patch.object(app, "now", side_effect=[1800000000]*3 + [1800000003]*50), patch.object(
                    app, "is_on_hold", return_value=False), patch.object(app, "_window_dump", return_value=self.hidden), patch.object(
                    app, "_configured_clone_packages", return_value=[]), patch.object(app, "log_activity"), patch.object(
                    app, "_focus_existing_task", return_value=(True, "PID unchanged")), patch.object(
                    app.time, "sleep"), patch.object(app, "read_state", return_value=(dict(state, **change), None)):
                self.assertEqual(app._wake_session(tab, {}, "hatcher", {}), not change)

    def test_manual_and_automatic_recovery_skip_rejoin(self):
        for item in ({"manual_option6": True}, {"stalled_ts": 55, "confirmed_closed_only": True}):
            core = Mock(closed_only=bool(item.get("confirmed_closed_only")))
            with patch.object(app, "recovery_manual_hold_active", return_value=(False, "")), patch.object(
                    app, "_wake_session", return_value=True), patch.object(app, "open_roblox") as launch:
                result = app._do_open_cycle([], item, {}, {}, self.pkg, "hatcher", "retry", "route", False, {}, {}, core)
                self.assertTrue(result[0])
                launch.assert_not_called()

    def test_replacement_pid_does_not_skip_sibling_restore(self):
        before = {self.pkg: ({"17"}, {"316"})}
        target = "free.nokaC"
        with patch.object(app, "_configured_clone_packages", return_value=[]), patch.object(
                app, "_running_peer_tasks", return_value=before), patch.object(
                app, "_restore_lost_windows") as restore, patch.object(app, "log_activity"), patch.object(
                app.time, "sleep"), patch.object(app, "package_pids_checked", side_effect=[
                    (True, [11], ""), (True, [11], ""), (True, [22], "")]), patch.object(
                app, "_kill_exact_package_pids") as signal:
            ok, note = app.force_stop_package(target, {}, rotation_stop={})
            self.assertFalse(ok)
            self.assertIn("New PID", note)
            signal.assert_called_once_with(target, [11], "TERM", {})
            restore.assert_called_once_with(target, {}, before)

    def test_rotation_refocuses_both_on_replacement_without_visibility_flags(self):
        target = "free.nokaC"
        peers = {"free.nokaA": ({"11"}, {"316"}), "free.nokaB": ({"12"}, {"330"}),
                 "free.nokaD": ({"14"}, {"331"}), "free.nokaE": (set(), set())}
        cfg = {"_rotation_selected": [target, "free.nokaD"]}
        with patch.object(app, "_rotation_check_peers", return_value=peers), patch.object(
                app, "_configured_clone_packages", return_value=[]), patch.object(
                app, "_window_dump", return_value=""), patch.object(app, "log_activity"), patch.object(
                app.time, "sleep"), patch.object(app, "package_pids_checked", side_effect=[
                    (True, [4570], ""), (True, [4570], ""), (True, [6140], "")]), patch.object(
                app, "_kill_exact_package_pids") as signal, patch.object(
                app, "_rotation_restore_window", side_effect=[ValueError(), "focused"]) as restore:
            with self.assertRaisesRegex(ValueError, "New PID"):
                app._rotation_close(target, cfg)
            signal.assert_called_once_with(target, [4570], "TERM", cfg)
            self.assertEqual([c.args[1] for c in restore.call_args_list], ["free.nokaA", "free.nokaB"])
            self.assertEqual(restore.call_args.kwargs["expected"], peers["free.nokaB"])
