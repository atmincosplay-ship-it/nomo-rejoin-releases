import unittest
from unittest.mock import patch

import nomo_rejoin_dev as app


class WatchdogTests(unittest.TestCase):
    def test_forced_checks_ignore_cached_and_live_pixels(self):
        cfg = {"tabs": [{"package": "a"}], "visual_layout_cells": {"a": [0, 0, 120, 120]}}
        with patch.object(app, "shell_timeout") as shell, patch.object(app.subprocess, "run") as run, \
                patch.object(app, "_LOADING_VISUAL_FRAME_CACHE", {"frame": "old", "ts": app.now()}), \
                patch.object(app, "_ANDROID_UI_SNAPSHOT_CACHE", {"all_text": ["old"], "ts": app.now()}):
            @app._without_watchdog_scans
            def check():
                for force in (False, True):
                    self.assertFalse(app.capture_android_ui_snapshot(cfg, force)["all_text"])
                    self.assertIsNone(app._capture_loading_visual_frame(cfg, force)["frame"])
                    self.assertIsNone(app.verification_action_location("a", cfg, force=force))
                    for scan in (app.capture_visual_captcha_snapshot,
                                 app.capture_visual_face_lock_snapshot,
                                 app.capture_visual_join_error_snapshot):
                        self.assertFalse(scan(cfg, force)["metrics"])
                self.assertIsNone(app._capture_screencap_raw(cfg)[0])
            check()
            shell.assert_not_called()
            run.assert_not_called()
            run.return_value.returncode = 1
            app._capture_screencap_raw(cfg)
            run.assert_called_once()

    def test_nested_modes_restore_manual_checks_after_error(self):
        @app._without_watchdog_scans
        def outer():
            with patch.object(app, "load_config", side_effect=RuntimeError("stop")):
                with self.assertRaises(RuntimeError):
                    app.start_hatcher_safe_rejoiner()
            self.assertTrue(app._watchdog_active)
        outer()
        self.assertFalse(app._watchdog_active)

    def test_hatcher_heartbeat_without_android_ui(self):
        @app._without_watchdog_scans
        def evaluate():
            return app.evaluate_package_health(
                {"package": "a"}, {}, {}, mode="hatcher", hcfg={}, prof={},
                raw_alive=True, process_status="ALIVE",
                state={"ts": app.now() - 1, "age": 1, "job_id": "server"})
        with patch.object(app, "shell_timeout") as shell, patch.object(app.subprocess, "run") as run:
            health = evaluate()
            self.assertEqual(health["status"], "Ingame")
            shell.assert_not_called()
            run.assert_not_called()

    def test_rejoin_only_checks_pid_again_before_reopening(self):
        from unittest.mock import DEFAULT
        for initial, second, opens in [
            ("DEAD", "DEAD", 1), ("DEAD", "UNKNOWN", 0),
            ("DEAD", "ALIVE", 0), ("UNKNOWN", None, 0),
        ]:
            cfg = {"tabs": [{"package": "a", "server_link": "local"}],
                   "active_rejoin_mode": "rejoin_only", "rejoin_only_mode_enabled": True}
            app._ensure_rejoin_only_defaults(cfg)
            with self.subTest(initial=initial, second=second), patch.multiple(
                app, load_config=DEFAULT, save_config=DEFAULT, package_alive_status=DEFAULT,
                _rejoin_only_load_runtime=DEFAULT, _rejoin_only_save_runtime=DEFAULT,
                _rejoin_only_print_dashboard=DEFAULT, _rejoin_only_sleep=DEFAULT,
                _rejoin_only_open=DEFAULT, exotic_key_manager_tick=DEFAULT,
                delta_key_auto_monitor_tick=DEFAULT, delta_key_auto_should_pause_rejoin=DEFAULT,
            ) as mocks, patch("builtins.print"):
                mocks["load_config"].return_value = cfg
                mocks["_rejoin_only_load_runtime"].return_value = {}
                mocks["package_alive_status"].side_effect = [(initial, ""), (second, "")]
                mocks["delta_key_auto_should_pause_rejoin"].return_value = False
                mocks["_rejoin_only_sleep"].return_value = False
                mocks["_rejoin_only_open"].return_value = (True, "")
                app.start_rejoin_only(cfg)
                self.assertEqual(mocks["package_alive_status"].call_count, 2 if second else 1)
                self.assertEqual(mocks["_rejoin_only_open"].call_count, opens)

    def test_expiry_does_not_start_visual_renewal_or_pause_queue(self):
        runtime = {"expires_at": app.now() - 10}
        with patch.object(app, "_DELTA_KEY_AUTO_LAST_TICK", 0), \
                patch.object(app, "load_delta_key_runtime", return_value=runtime), \
                patch.object(app, "_protected_json_health", return_value={}), \
                patch.object(app, "save_delta_key_runtime"), \
                patch.object(app, "_delta_key_auto_log"), \
                patch.object(app, "load_delta_key_panel_template") as template:
            result = app._without_watchdog_scans(app.delta_key_auto_monitor_tick)({})
            self.assertEqual(result, "manual_renewal_required")
            self.assertFalse(app.delta_key_auto_should_pause_rejoin(result))
            template.assert_not_called()
