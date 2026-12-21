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
