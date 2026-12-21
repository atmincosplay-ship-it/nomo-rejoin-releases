import unittest
from unittest.mock import patch

import nomo_rejoin_dev as app


class ManualVerificationTests(unittest.TestCase):
    def test_legacy_gesture_options_removed(self):
        for enabled in (True, False):
            cfg = {"verification_press_hold_enabled": True,
                   "verification_press_hold_duration_ms": 18000,
                   "verification_press_hold_stale_recovery_enabled": True,
                   "solver_enabled": enabled}
            app.apply_update_migrations(cfg)
            self.assertFalse(any(k.startswith("verification_press_hold_") for k in cfg))
            self.assertIs(cfg["solver_enabled"], enabled)

    def test_press_hold_cancels_only_affected_package(self):
        for detail in ({"visual_kind": "press_and_hold"},
                       {"action_location": {"kind": "press_and_hold"}},
                       {"hits": ["press and hold"]}, {"text": "Hold the button to confirm"}):
            with self.subTest(detail=detail):
                tab = {"package": "a"}
                other = {"tab": {"package": "b"}}
                queue = [{"tab": tab}, other]
                rt_tab = {"manual_login_needed": True}
                cfg = {"verification_press_hold_enabled": True}
                health = {"bad": "ui_challenge", "ui_challenge_detail": detail}
                with patch.object(app, "save_runtime"), patch.object(app, "shell_timeout") as shell, \
                        patch.object(app, "start_solver_job") as provider, \
                        patch.object(app.threading, "Thread") as thread:
                    status, _, handled = app.apply_visible_captcha_ui_action(
                        queue, tab, "market", rt_tab, cfg, {}, health)
                self.assertEqual(status, "Manual")
                self.assertTrue(handled)
                self.assertTrue(rt_tab["manual_login_needed"])
                self.assertEqual(queue, [other])
                shell.assert_not_called()
                thread.assert_not_called()
                provider.assert_not_called()

    def test_detector_menu_only_observes(self):
        with patch.object(app, "choose_packages_common", return_value=["a"]), \
                patch.object(app, "verification_action_location",
                             return_value={"kind": "press_and_hold", "center": [1, 2]}) as detect, \
                patch.object(app, "shell_timeout") as shell, patch.object(app, "pause"), \
                patch("builtins.print"):
            app.noka_verification_detector_test_menu({})
        detect.assert_called_once()
        shell.assert_not_called()
