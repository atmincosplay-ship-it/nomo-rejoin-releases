import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import nomo_rejoin_dev as app


class Controller(TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=self.home))

    def test_cross_process_and_crash_release(self):
        lock = self.home / ".nomo/controller.lock"
        lock.parent.mkdir()
        with subprocess.Popen([sys.executable, "-c",
                "import fcntl,sys,time; f=open(sys.argv[1],'a+'); fcntl.flock(f,2); print('held',flush=True); time.sleep(30)",
                str(lock)], stdout=subprocess.PIPE, text=True) as process:
            try:
                self.assertEqual(process.stdout.readline().strip(), "held")
                with app._rejoin_controller("Local") as owned:
                    self.assertFalse(owned)
            finally:
                process.kill()
        with app._rejoin_controller("Ascension") as owned:
            self.assertTrue(owned)

    def test_exception_release(self):
        with self.assertRaises(ValueError):
            with app._rejoin_controller("Market") as owned:
                self.assertTrue(owned)
                raise ValueError()
        with app._rejoin_controller("Hatcher") as owned:
            self.assertTrue(owned)

    def test_busy_rotation_and_read_only_diagnostics(self):
        tab = dict(package="free.nokaA")
        with app._rejoin_controller("Booster"), patch.object(app, "garden_tracker_tabs", return_value=[tab]), patch.object(
                app, "choose_packages_common", return_value=["free.nokaA"]), patch.object(
                app, "detect_installed_noka_packages", return_value=[]), patch.object(
                app, "_rotation_diagnostics") as diag, patch.object(app, "_rotation_private_plan") as plan, patch(
                "builtins.input", side_effect=["", "t", "d"]):
            for _ in range(3):
                app.garden_rotation_menu({})
            plan.assert_not_called()
            diag.assert_called_once()


class Local(TestCase):
    tab = dict(package="free.nokaA", user_name="Alice", user_id="7",
               stat_file="counter", rejoin_link="roblox://placeId=123")

    def test_heartbeat(self):
        with patch.object(app, "now", return_value=1800000000), patch.object(app, "read_state") as read:
            state = dict(ts=1799999990, username="Alice", user_id="7")
            for changes in [dict(username="Bob"), dict(user_id="8"), dict(ts=1800000010), dict(ts=0)]:
                read.return_value = dict(state, **changes), None
                self.assertIsNone(app._rejoin_only_state(self.tab))
            read.return_value = state, None
            self.assertEqual(app._rejoin_only_state(self.tab)["age"], 10)

    def test_hidden_only_and_hold(self):
        with patch.object(app, "_window_dump") as dump, patch.object(app, "is_on_hold") as hold, patch.object(
                app, "package_alive_status") as pid, patch.object(app, "_wake_session", return_value=True) as wake:
            item = {}
            for visible, held, status in [("true",False,"ALIVE"),("false",True,"ALIVE"),("false",False,"UNKNOWN"),("false",False,"ALIVE")]:
                dump.return_value = "Window #2 Window{abc u0 free.nokaA/.Main}:\n isVisible=" + visible
                hold.return_value = held
                pid.return_value = status, ""
                app._local_restore_one([(self.tab, item)], {})
            wake.assert_called_once()
            self.assertEqual(wake.call_args.args[0]["expected_place_id"], "123")


class LocalQueue(TestCase):
    def test_uncertain_recheck_yields_to_other_clone(self):
        from unittest.mock import DEFAULT
        cfg = {"tabs": [{"package": p, "server_link": "local"} for p in ("a", "b")],
               "active_rejoin_mode": "rejoin_only", "rejoin_only_mode_enabled": True,
               "rejoin_only_dead_confirm_seconds": 0}
        app._ensure_rejoin_only_defaults(cfg)
        with patch.multiple(
            app, load_config=DEFAULT, save_config=DEFAULT, package_alive_status=DEFAULT,
            _rejoin_only_load_runtime=DEFAULT, _rejoin_only_save_runtime=DEFAULT,
            _rejoin_only_print_dashboard=DEFAULT, _rejoin_only_sleep=DEFAULT,
            _rejoin_only_open=DEFAULT, exotic_key_manager_tick=DEFAULT,
            delta_key_auto_monitor_tick=DEFAULT, delta_key_auto_should_pause_rejoin=DEFAULT,
        ) as mocks, patch("builtins.print"), patch.object(app, "is_on_hold", return_value=False):
            mocks["load_config"].return_value = cfg
            mocks["_rejoin_only_load_runtime"].return_value = {}
            mocks["package_alive_status"].side_effect = [(s, "") for s in
                ("DEAD", "DEAD", "UNKNOWN", "DEAD", "DEAD", "DEAD")]
            mocks["delta_key_auto_should_pause_rejoin"].return_value = False
            mocks["_rejoin_only_sleep"].side_effect = [True, False]
            mocks["_rejoin_only_open"].return_value = (True, "")
            app.start_rejoin_only(cfg)
            mocks["_rejoin_only_open"].assert_called_once()
            self.assertEqual(mocks["_rejoin_only_open"].call_args.args[0]["package"], "b")
