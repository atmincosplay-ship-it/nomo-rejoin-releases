import unittest
from unittest.mock import patch

import nomo_rejoin_dev as app


class ClosedRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tab = {"package": "a", "server_link": "test"}
        self.core = app.RejoinCore([], {}, {})
        self.core.set_hatcher_tabs([self.tab, {"package": "b"}, {"package": "c"}])
        self.rt = self.core.runtime_tab("a")
        self.core.save = self.enterContext(patch.object(self.core, "save"))
        self.enterContext(patch.object(self.core, "target_link", return_value="test"))
        self.enterContext(patch.object(app, "log_activity"))
        self.enterContext(patch.object(app, "is_on_hold", return_value=False))
        self.enterContext(patch.object(app, "recovery_manual_hold_active", return_value=(False, "")))
        self.pid = self.enterContext(patch.object(app, "package_alive_status", return_value=("DEAD", "")))
        self.read = self.enterContext(patch.object(app, "read_state", return_value=(None, "missing")))
        self.launch = self.enterContext(patch.object(app, "core_rejoin_package", return_value=(True, "opened")))
        self.fresh = {"age": 0, "ts": app.now(), "job_id": "game"}

    def observe(self, process, state=None, **health):
        return app._hatcher_recovery_status(self.core, self.tab, process, state, health)

    def test_zero_age(self):
        self.assertEqual(app.state_age_seconds(self.fresh), 0)
        for value in (None, "", "broken"):
            self.assertEqual(app.state_age_seconds({"age": value}), 999999)
        self.read.return_value = self.fresh, None
        self.assertTrue(app.state_recent_enough_for_alive(self.tab, {}))

    def test_live_or_uncertain_cancels_pending_work(self):
        for process, state in [("ALIVE", {"age": 617}), ("ALIVE", None),
                               ("ALIVE", self.fresh), ("UNKNOWN", None), ("DEAD", self.fresh)]:
            self.observe("DEAD")
            self.assertTrue(self.core.has("a"))
            self.observe(process, state)
            self.assertFalse(self.core.has("a"))
        self.launch.assert_not_called()

    def test_holds_cancel_even_when_closed(self):
        for bad in ("account_banned", "face_lock", "ui_challenge", "manual"):
            self.observe("DEAD")
            self.assertEqual(self.observe("DEAD", bad=bad)[0], "Manual")
            self.assertFalse(self.core.has("a"))
        self.assertEqual(self.observe("DEAD", {"login_challenge": True})[0], "Manual")

    def test_final_recheck_blocks_races(self):
        for status, state in [("ALIVE", None), ("UNKNOWN", None), ("DEAD", self.fresh)]:
            self.pid.return_value = status, ""
            self.read.return_value = state, None
            self.assertFalse(app._open_closed_hatcher(self.core, self.tab, self.rt)[0])
        self.launch.assert_not_called()

    def test_attempt_limit_survives_watchdog_restart(self):
        for _ in range(3):
            self.rt["last_open"] = 0
            self.assertTrue(app._open_closed_hatcher(self.core, self.tab, self.rt)[0])
            self.assertFalse(self.launch.call_args.kwargs["require_stop"])
            self.assertTrue(self.launch.call_args.kwargs["skip_force_stop"])
            self.assertFalse(self.launch.call_args.args[2]["clear_cache_enabled"])
        self.assertEqual(self.core.waiting_package, "a")
        self.core = app.RejoinCore([], {}, self.core.rt)
        self.assertEqual(self.observe("DEAD")[0], "Paused")
        self.assertFalse(self.core.has("a"))
        self.assertEqual(self.launch.call_count, 3)

    def test_queue_to_launch(self):
        self.observe("DEAD")
        with patch.object(self.core, "poll_solver_jobs"), \
                patch.object(app, "direct_moderation_guard_before_open", return_value=(False, "")), \
                patch.object(app, "api_precheck_before_rejoin", return_value=(False, "")), \
                patch.object(self.core, "solver_preflight_before_open", return_value=("ready", None)), \
                patch.object(app, "shell_timeout", return_value=(1, "")), \
                patch.object(app, "save_runtime"), patch.object(app, "_watchdog_active", True):
            self.core.process()
        self.assertEqual(self.launch.call_count, 1, self.rt.get("note"))

    def test_brief_heartbeat_cannot_reset_attempts(self):
        self.rt["automatic_open_attempts"] = 2
        t = app.now()
        with patch.object(app, "now", return_value=t) as clock:
            self.observe("ALIVE", self.fresh)
            self.assertEqual(self.rt["automatic_open_attempts"], 2)
            self.observe("UNKNOWN")
            clock.return_value = t + 301
            self.observe("ALIVE", dict(self.fresh, ts=t+301))
            self.assertEqual(self.rt["automatic_open_attempts"], 2)
            clock.return_value = t + 601
            self.observe("ALIVE", dict(self.fresh, ts=t+601))
            self.assertNotIn("automatic_open_attempts", self.rt)

    def test_moderation_block_stops_retries(self):
        self.observe("DEAD")
        with patch.object(self.core, "poll_solver_jobs"), \
                patch.object(app, "direct_moderation_guard_before_open", return_value=(True, "hold")):
            self.core.process()
        self.launch.assert_not_called()
        self.assertEqual(self.observe("DEAD")[0], "Paused")

    def missing_window(self):
        self.pid.return_value = "ALIVE", ""
        dump = "ACTIVITY MANAGER ACTIVITIES (dumpsys activity activities)\n" \
               "  * Hist #0: ActivityRecord{abc u0 launcher/.Main t1}"
        query = self.enterContext(patch.object(app, "shell_timeout", return_value=(0, dump)))
        clock = self.enterContext(patch.object(app.time, "monotonic"))
        for t in [0, 30, 59, 60]:
            clock.return_value = t
            self.core.set_hatcher_tabs([self.tab, {"package": "b"}, {"package": "c"}])
            self.observe("ALIVE", {"age": 480})
            self.assertEqual(self.core.has("a"), t == 60)
        return query, dump

    def test_missing_activity_soft_open(self):
        self.missing_window()
        self.assertEqual(self.core.latest("a")["mode"], "soft")
        with patch.object(self.core, "poll_solver_jobs"), \
                patch.object(app, "direct_moderation_guard_before_open", return_value=(False, "")), \
                patch.object(app, "api_precheck_before_rejoin", return_value=(False, "")), \
                patch.object(app, "manual_login_blocked", return_value=False):
            self.core.process()
        self.launch.assert_called_once()
        self.assertEqual(self.launch.call_args.args[0], "a")
        self.assertTrue(self.launch.call_args.kwargs["soft"])
        self.assertTrue(self.launch.call_args.kwargs["skip_force_stop"])
        self.assertEqual(self.core.waiting_package, "a")

    def test_background_activity_or_unknown_cancels(self):
        query, dump = self.missing_window()
        query.return_value = (0, dump + "\nHist #1: ActivityRecord{123 u0 a/.Game t2}")
        self.assertFalse(app._open_closed_hatcher(self.core, self.tab, self.rt, shell=True)[0])
        for output in ["Permission Denial", "", dump + " timed out"]:
            query.return_value = (0, output)
            self.assertFalse(app._hatcher_activity_packages({}))
        self.launch.assert_not_called()

    def test_fresh_report_cancels_missing_activity(self):
        self.missing_window()
        self.read.return_value = self.fresh, None
        self.assertFalse(app._open_closed_hatcher(self.core, self.tab, self.rt, shell=True)[0])
        self.launch.assert_not_called()
        self.assertFalse(self.core.has("a"))

    def test_five_minute_fallback_and_last_second_guard(self):
        query, dump = self.missing_window()
        ts = app.now() - 240
        clock = self.enterContext(patch.object(app, "now", return_value=ts + 240))
        self.enterContext(patch.object(app, "manual_login_blocked", return_value=False))
        state = {"age": 240, "ts": ts}
        self.read.return_value = state, None
        self.core.cancel("a")
        self.assertTrue(app._open_closed_hatcher(self.core, self.tab, self.rt, shell=True)[0])
        self.assertFalse(self.launch.call_args.kwargs["require_stop"])
        for dt in (10, 40, 60, 70):
            app.time.monotonic.return_value = 60 + dt
            clock.return_value = ts + 240 + dt
            state["age"] = 240 + dt
            self.observe("ALIVE", state)
            self.assertEqual(self.core.has("a"), dt == 70)
        self.assertTrue(app._open_closed_hatcher(self.core, self.tab, self.rt, shell=True)[0])
        call = self.launch.call_args
        self.assertEqual(call.args[0], "a")
        self.assertTrue(call.kwargs["require_stop"])
        self.assertFalse(call.kwargs["skip_force_stop"])
        self.assertFalse(call.args[2]["clear_cache_enabled"])
        guard = call.args[2]["_hatcher_stop_guard"]
        self.assertTrue(guard())
        query.return_value = (0, dump + "\nActivityRecord{abc u0 a/.Game t1}")
        self.assertFalse(guard())
        query.return_value = (0, dump)
        self.read.return_value = self.fresh, None
        self.assertFalse(guard())
        self.assertEqual(self.rt["automatic_open_attempts"], 2)

    def test_stop_aborts_before_signalling_changed_target(self):
        with patch.object(app, "_sibling_pid_snapshot", return_value=({}, [])), \
                patch.object(app, "_sibling_activity_snapshot", return_value=({}, [])), \
                patch.object(app, "package_pids_checked") as pids, \
                patch.object(app, "_kill_exact_package_pids") as signal:
            for current, allowed in [([42], False), ([43], True)]:
                pids.side_effect = [(True, [42], ""), (True, current, "")]
                cfg = {"_hatcher_stop_guard": lambda: allowed}
                self.assertFalse(app.force_stop_package("a", cfg)[0])
            signal.assert_not_called()

    def test_disconnect_soft_once_and_recheck(self):
        self.pid.return_value = "ALIVE", ""
        state = dict(self.fresh, session_signal="no_game")
        self.read.return_value = state, None
        start = app.now()
        for t in range(0, 61, 10):
            with patch.object(app, 'now', return_value=start+t):
                state['ts'] = start+t
                status = self.observe("ALIVE", state)[0]
                self.assertEqual(status, "Queued" if t == 60 else "No game")
        with patch.object(app, 'now', return_value=start+60):
            self.read.return_value = dict(state, session_signal="linked"), None
            self.assertFalse(app._open_closed_hatcher(self.core,self.tab,self.rt,no_game=True)[0])
            self.launch.assert_not_called()
            self.read.return_value = state, None
            self.assertTrue(app._open_closed_hatcher(self.core,self.tab,self.rt,no_game=True)[0])
            self.assertTrue(self.launch.call_args.kwargs['skip_force_stop'])
            self.assertTrue(self.launch.call_args.kwargs['soft'])
            self.assertEqual(self.observe("ALIVE",state)[0], "No game")
            self.launch.assert_called_once()

    def test_stale_with_activity_soft_only_once(self):
        self.pid.return_value = "ALIVE", ""
        self.core.activity_snapshot = {"a", "b", "c"}
        state = dict(self.fresh, ts=app.now()-900, age=900)
        self.read.return_value = state, None
        self.assertEqual(self.observe("ALIVE", state)[0], "Queued")
        with patch.object(app, "_hatcher_activity_packages", return_value={"a", "b", "c"}), \
                patch.object(self.core, "poll_solver_jobs"), \
                patch.object(app, "direct_moderation_guard_before_open", return_value=(False, "")), \
                patch.object(app, "api_precheck_before_rejoin", return_value=(False, "")), \
                patch.object(app, "manual_login_blocked", return_value=False):
            self.core.process()
        self.launch.assert_called_once()
        self.assertEqual(self.launch.call_args.args[0], "a")
        self.assertTrue(self.launch.call_args.kwargs["soft"])
        self.assertTrue(self.launch.call_args.kwargs["skip_force_stop"])
        self.assertFalse(self.launch.call_args.kwargs["require_stop"])
        self.rt["last_open"] = 0
        self.assertEqual(self.observe("ALIVE", state)[0], "Stale")
        self.assertFalse(self.core.has("a"))

    def test_stale_activity_heartbeat_returns(self):
        self.pid.return_value = "ALIVE", ""
        self.read.return_value = self.fresh, None
        self.assertFalse(app._open_closed_hatcher(
            self.core, self.tab, self.rt, stalled_ts=app.now()-900)[0])
        self.launch.assert_not_called()

    def test_scheduled_serial_and_confirmation(self):
        self.pid.return_value = "ALIVE", ""
        self.read.return_value = self.fresh, None
        self.core.hatcher_config = {"restart_hours": 0}
        self.observe("ALIVE", self.fresh)
        self.assertFalse(self.core.has("a"))
        self.core.hatcher_config["restart_hours"] = 4
        self.observe("ALIVE", self.fresh)
        self.assertFalse(self.core.has("a"))
        self.rt["timer_started"] -= 14401
        self.assertEqual(self.observe("ALIVE", self.fresh)[0], "Queued")
        with patch.object(self.core, "poll_solver_jobs"), \
                patch.object(app, "direct_moderation_guard_before_open", return_value=(False, "")), \
                patch.object(app, "api_precheck_before_rejoin", return_value=(False, "")), \
                patch.object(app, "manual_login_blocked", return_value=False):
            self.core.process()
        self.launch.assert_called_once()
        self.assertTrue(self.launch.call_args.kwargs["require_stop"])
        self.assertFalse(app._scheduled_due(self.core,"b",dict(timer_started=1)))
        self.assertNotIn("last_linked_rejoin", self.rt)
        t = self.rt["pending_rejoin_at"] + 10
        with patch.object(app, "now", return_value=t):
            self.observe("ALIVE", dict(self.fresh, ts=t, user_id="12", session_signal="linked"))
        self.assertEqual(self.rt["last_linked_rejoin"], ["12", t])

    def test_second_attempt_is_bounded(self):
        self.pid.return_value = "ALIVE", ""
        state = dict(self.fresh, ts=app.now()-1100, age=1100)
        self.read.return_value = state, None
        self.core.activity_snapshot = {"a"}
        self.rt.update(stalled_attempt_ts=state["ts"], stalled_attempt_at=app.now()-310)
        self.assertEqual(self.observe("ALIVE",state)[0], "Queued")
        with patch.object(app, "_hatcher_activity_packages", return_value={"a"}):
            self.assertTrue(app._open_closed_hatcher(self.core,self.tab,self.rt,stalled_ts=state["ts"])[0])
            self.rt["last_open"] = 0
            self.rt["stalled_attempt_at"] -= 400
            self.assertEqual(self.observe("ALIVE",state)[0], "Stale")
        self.launch.assert_called_once()

    def test_only_present_activity_is_cached(self):
        with patch.object(app, "_hatcher_activity_packages", return_value={"a"}) as query:
            for pkg in ["a", "a", "b"]:
                self.core.activity_snapshot = None
                app._missing_activity_ready(self.core,pkg)
            self.assertEqual(query.call_count,2)
            app._missing_activity_ready(self.core,"a",final=True)
            self.assertEqual(query.call_count,3)
