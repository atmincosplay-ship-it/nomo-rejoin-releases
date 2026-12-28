import os
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import nomo_rejoin_dev as app


class Rotation(unittest.TestCase):
    tab = dict(package="free.nokaA", user_name="Alice", _rotation_link="roblox://placeId=126884695634066&linkCode=123")
    state = dict(username="Alice", user_id="1", place_id="126884695634066", job_id="garden",
                 ts=1001, age=1, garden_coins=330, total_rebirths=33, ascension_cooldown=0)

    def test_tracker_estimates_only(self):
        for age, expected in [(60, "00:59:00"), (61, "~00:58:59"), (3600, "~Clear"),
                              (86400, "~Clear"), (-1, "Stale"), (None, "Stale")]:
            state = dict(ascension_cooldown=3600, age=age)
            self.assertEqual(app.garden_cooldown(state, estimate=True), expected)
            self.assertEqual(app.garden_cooldown(state), expected if age == 60 else "Stale")

    def test_result(self):
        with patch.object(app, "now", return_value=1000):
            self.assertIsNone(app._rotation_result(self.state, None, {}))
            self.assertEqual(app._rotation_result(dict(self.state, garden_funded=False), None, {}),
                             ("Low funds", 87400))
            post = dict(self.state, ascension_cooldown=500)
            self.assertEqual(app._rotation_result(post, (32, 320), {}), ("Verified +10", 1561))
            self.assertEqual(app._rotation_result(post, (32, 310), {}), ("Cooldown", 1561))
            self.assertIsNone(app._rotation_result(dict(post, garden_coins=None), None, {}))

    def visit(self, states, stopped=True, testing=False, shopping=False):
        events = []
        def launch(pkg, link, cfg, **kw):
            self.assertEqual(link, self.tab["_rotation_link"])
            events.append(("open", pkg))
            return True, ""
        def stop(pkg, cfg, *, rotation_stop):
            events.append(("close", pkg))
            return stopped, "test"
        with patch.object(app, "now", return_value=1000), patch.object(app, "open_roblox", launch), \
                patch.object(app, "force_stop_package", stop), \
                patch.object(app, "package_alive_status", side_effect=[("DEAD",""),("ALIVE",""),("DEAD","")]), \
                patch.object(app, "_rejoin_only_sleep", side_effect=[True]*(len(states)+int(shopping))+[False]) as sleep, \
                patch.object(app, "read_state", side_effect=[(s,None) for s in states]):
            try:
                return app._rotation_visit(self.tab, {}, {}, None, testing=testing)
            finally:
                self.assertEqual(60 in [c.args[0] for c in sleep.call_args_list], shopping)
                self.assertEqual(events, [("open","free.nokaA"),("close","free.nokaA")])

    def test_fresh_only(self):
        states = [dict(self.state, ts=990, garden_coins=410),
                  dict(self.state, place_id="other", garden_coins=410),
                  self.state, dict(self.state, total_rebirths=34, garden_coins=340, ascension_cooldown=14400)]
        self.assertEqual(self.visit(states, shopping=True), ("Verified +10", 15461))
        self.assertEqual(self.visit([dict(self.state, username="Other")]), ("Check account", 0))
        self.assertEqual(self.visit([]), ("Stopped", 0))
        with self.assertRaisesRegex(ValueError, "halted"):
            self.visit([], False)

    def test_shopping_on_final_ascension_only_with_evidence(self):
        post = dict(self.state, total_rebirths=40, garden_coins=400, ascension_cooldown=14400)
        pre = dict(self.state, total_rebirths=39, garden_coins=390)
        self.assertEqual(self.visit([pre, post], shopping=True), ("Done", 0))
        self.assertEqual(self.visit([post]), ("Done", 0))
        self.assertEqual(self.visit([dict(post, garden_coins=390)]), ("Cooldown", 15461))

    def test_close_recheck(self):
        for statuses, stops, error in [
            (["UNKNOWN", "DEAD"], 1, None),
            (["ALIVE"] * 3 + ["DEAD"], 2, None),
            (["UNKNOWN"] * 3, 1, "UNKNOWN"),
            (["ALIVE"] * 6, 2, "still running"),
        ]:
            with patch.object(app.time, "sleep"), patch.object(
                app, "force_stop_package", return_value=(True, "stopped")
            ) as stop, patch.object(app, "package_alive_status",
                                    side_effect=[(x, "query") for x in statuses]):
                if error:
                    with self.assertRaisesRegex(ValueError, error):
                        app._rotation_close("free.nokaA", {})
                else:
                    app._rotation_close("free.nokaA", {})
                self.assertEqual(stop.call_count, stops)

    def test_queue_and_restart(self):
        with TemporaryDirectory() as folder, patch("builtins.input",return_value="y"), \
                patch.object(app, "package_alive_status", return_value=("DEAD","")), \
                patch.object(app, "now",return_value=1002), patch.object(app,"_rejoin_only_poll_stop",return_value=False), \
                patch.object(app,"_rejoin_only_sleep",return_value=False) as sleep, \
                patch.object(app,"read_state",return_value=(None,"missing")), \
                patch.object(app,"_rotation_visit",side_effect=[("Cooldown",3000),("Low funds",9999)]) as visit:
            root = Path(folder)
            tabs=[self.tab,dict(package="free.nokaB",user_name="Bob")]
            for _ in range(2):
                app._run_garden_rotation({},tabs,root)
            self.assertEqual([c.args[0] for c in visit.call_args_list], tabs)
            sleep.assert_called_with(1998)

    def test_busy_b_retries_and_c_still_launches(self):
        tabs = [dict(self.tab, package="free.nokaB", user_name="Bob"),
                dict(self.tab, package="free.nokaC", user_name="Cora")]
        with TemporaryDirectory() as folder, patch("builtins.input", return_value="y"), patch.object(
                app, "_rotation_prepare"), patch.object(app, "read_state", return_value=(None, "missing")), patch.object(
                app, "_rejoin_only_poll_stop", side_effect=[False, False, True]), patch.object(
                app, "now", return_value=1000), patch.object(app, "_rotation_snapshot",
                return_value={"free.nokaB": ({"23"}, {"32"})}), patch.object(
                app, "package_alive_status", side_effect=[("ALIVE", "")]*4 + [("DEAD", "")]*2), patch.object(
                app, "_rejoin_only_sleep", return_value=True) as wait, patch.object(
                app, "open_roblox", return_value=(False, "offline")) as launch, patch.object(
                app, "force_stop_package") as stop:
            app._run_garden_rotation({}, tabs, Path(folder))
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0], "free.nokaC")
            stop.assert_not_called()
            saved = json.loads((Path(folder) / "garden-rotation.json").read_text())
            self.assertEqual(saved["free.nokaB/bob"], {"status":"Deferred", "due":1300, "failures":1})
            self.assertEqual([c.args[0] for c in wait.call_args_list], [5, 15, 30])

    def test_completion_and_cooldown_skip(self):
        with TemporaryDirectory() as folder, patch("builtins.input",return_value="y"), \
                patch.object(app,"package_alive_status",return_value=("DEAD","")), \
                patch.object(app,"now",return_value=1002), patch.object(app,"_rejoin_only_poll_stop",return_value=False), \
                patch.object(app,"_rejoin_only_sleep",return_value=False) as sleep, \
                patch.object(app,"read_state",side_effect=[(dict(self.state,garden_coins=400),None),
                    (dict(self.state,username="Bob",user_id="2",ascension_cooldown=500),None)]), \
                patch.object(app,"_rotation_visit") as visit:
            root = Path(folder)
            app._run_garden_rotation({},[self.tab,dict(package="free.nokaB",user_name="Bob")],root)
            visit.assert_not_called()
            sleep.assert_called_with(559)
            self.assertEqual(json.loads((root/"garden-400.json").read_text()),{"1":True})

    def test_prepare_only_c_with_live_peers(self):
        snap = {"A": ({"11"}, {"1"}), "B": ({"22"}, {"2"}), "C": ({"33"}, {"3"})}
        cfg = {"_rotation_peers": list(snap)}
        with patch.object(app, "_rotation_snapshot", return_value=snap), patch.object(
                app, "package_alive_status", side_effect=[("ALIVE", ""), ("DEAD", "")]), patch.object(
                app, "force_stop_package", return_value=(True, "")) as stop:
            app._rotation_prepare(cfg, [{"package": "C"}])
            stop.assert_called_once_with("C", cfg, rotation_stop={})

    def test_peer_loss_blocks_retry(self):
        snap = {"A": ({"11"}, {"1"}), "C": ({"33"}, {"3"})}
        for changed, msg in [((set(), set()), "lost PID"), (({"11"}, set()), "lost task"),
                             ((None, None), "Cannot verify")]:
            with patch.object(app, "_rotation_snapshot", side_effect=[snap, dict(snap, A=changed)]), patch.object(
                    app, "force_stop_package", return_value=(True, "")) as stop:
                with self.assertRaisesRegex(ValueError, msg):
                    app._rotation_close("C", {"_rotation_peers": list(snap)})
                self.assertEqual(stop.call_count, 1)

    def test_shared_task_blocks_stop(self):
        snap = {"A": ({"11"}, {"3"}), "C": ({"33"}, {"3"})}
        with patch.object(app, "_rotation_snapshot", return_value=snap), patch.object(
                app, "force_stop_package") as stop:
            with self.assertRaisesRegex(ValueError, "shares"):
                app._rotation_close("C", {"_rotation_peers": list(snap)})
            stop.assert_not_called()

    def test_prepare_while_running(self):
        tabs = [self.tab, {"package":"free.nokaB"}, {"package":"free.nokaC"}]
        dead, alive = ("DEAD",""), ("ALIVE","")
        with patch.object(app,"package_alive_status",side_effect=[alive,dead,alive,dead,dead,dead,dead,dead]), \
                patch.object(app,"force_stop_package",return_value=(True,"")) as stop:
            app._rotation_prepare({},tabs)
            self.assertEqual([c.args[0] for c in stop.call_args_list], ["free.nokaA","free.nokaC"])

    def test_prepare_retries_selected_package(self):
        alive, dead = ("ALIVE", ""), ("DEAD", "")
        with patch.object(app.time, "sleep"), patch.object(
                app, "package_alive_status", side_effect=[alive]*4 + [dead]), patch.object(
                app, "force_stop_package", return_value=(True, "")) as stop:
            app._rotation_prepare({}, [{"package": "free.nokaC"}])
            self.assertEqual([c.args[0] for c in stop.call_args_list], ["free.nokaC"] * 2)

    @patch.object(app.time, "sleep", lambda _: None)
    def test_prepare_unknown_or_respawn(self):
        with patch.object(app,"package_alive_status",side_effect=[("ALIVE",""),("UNKNOWN","")]), \
                patch.object(app,"force_stop_package") as stop:
            with self.assertRaisesRegex(ValueError,"process access"):
                app._rotation_prepare({},[self.tab,{"package":"free.nokaB"}])
            stop.assert_not_called()
        with patch.object(app,"package_alive_status",return_value=("ALIVE","")), \
                patch.object(app,"force_stop_package",return_value=(True,"")):
            with self.assertRaisesRegex(ValueError,"still running"):
                app._rotation_prepare({},[self.tab])

    def test_immediate_report(self):
        for seconds in (0, 14400):
            status, due = self.visit([dict(self.state, ts=990), dict(self.state, ascension_cooldown=seconds)], testing=True)
            self.assertIn("Report OK", status)
            self.assertEqual(due, 0)
        self.assertEqual(self.visit([dict(self.state, username="Other")], testing=True), ("Check account", 0))

    def test_single_pass_ignores_waits(self):
        tabs = [self.tab, dict(package="free.nokaB", user_name="Bob")]
        with patch("builtins.input",return_value="y"), patch.object(app,"_rotation_prepare") as prep, \
                patch.object(app,"_rejoin_only_poll_stop",return_value=False), \
                patch.object(app,"read_state",return_value=(dict(self.state, garden_coins=400, ascension_cooldown=14400), None)), \
                patch.object(app,"_rotation_visit",side_effect=[("Launch failed",9999),("Report OK",0)]) as visit, \
                patch.object(app,"_protected_json_atomic_write") as write, patch.object(app,"_rejoin_only_sleep") as sleep:
            app._test_garden_rotation({}, tabs)
            prep.assert_called_once_with({}, tabs)
            self.assertEqual([c.args[0] for c in visit.call_args_list], tabs)
            self.assertTrue(all(c.kwargs["testing"] for c in visit.call_args_list))
            write.assert_not_called()
            sleep.assert_not_called()

    def test_cancel_test_run(self):
        with patch("builtins.input", return_value=""), patch.object(app,"_rotation_prepare") as prepare:
            app._test_garden_rotation({}, [self.tab])
            prepare.assert_not_called()


class CloneDiagnostics(unittest.TestCase):
    def test_tasks_and_unknown(self):
        cfg = {"_rotation_peers": ["free.nokaA", "free.nokaB"]}
        dump = "ActivityRecord{abc u0 free.nokaA/.Main t42}\nActivityRecord{def u0 free.nokaB/.Main t42}"
        with patch.object(app, "shell_timeout", return_value=(0, dump)), patch.object(
                app, "package_pids_checked", side_effect=[(True, [123], ""), (False, [], "")]):
            self.assertEqual(app._rotation_snapshot(cfg), {
                "free.nokaA": ({"123"}, {"42"}), "free.nokaB": (None, {"42"})})

    def test_read_only_compare(self):
        from io import StringIO
        samples = [{"A": ({pid}, {"42"}), "B": (set(), {"42"})} for pid in ("11", "22")]
        with patch.object(app, "_rotation_snapshot", side_effect=samples), patch(
                "builtins.input", side_effect=["r", ""]), patch("sys.stdout", new_callable=StringIO) as out, patch.object(
                app, "force_stop_package") as stop, patch.object(app, "open_roblox") as launch:
            app._rotation_diagnostics({}, [])
            self.assertIn("PID 11 -> 22", out.getvalue())
            self.assertIn("Shared task with A", out.getvalue())
            stop.assert_not_called()
            launch.assert_not_called()


class RotationPidSafety(unittest.TestCase):
    def test_replacements_never_signalled(self):
        # Before TERM, between TERM and KILL, and after a successful first stop.
        for samples, signals in [([[11], [22]], []),
                                 ([[11], [11], [11, 22]], ["TERM"]),
                                 ([[11], [11], [], [], [22]], ["TERM"])]:
            with self.subTest(samples=samples), patch.object(app.time, "sleep"), patch.object(
                    app, "package_pids_checked", side_effect=[(True, ids, "") for ids in samples]), patch.object(
                    app, "package_alive_status", return_value=("ALIVE", "")), patch.object(
                    app, "_configured_clone_packages", return_value=[]), patch.object(
                    app, "log_activity"), patch.object(app, "_kill_exact_package_pids") as kill:
                with self.assertRaisesRegex(ValueError, "New PID.*22"):
                    app._rotation_close("free.nokaB", {})
                self.assertEqual([(c.args[1], c.args[2]) for c in kill.call_args_list],
                                 [([11], signal) for signal in signals])


class WindowRestore(unittest.TestCase):
    def test_existing_task_only(self):
        snapshot = {"free.nokaA": ({"12042"}, {"316"}), "free.nokaB": ({"29182"}, {"322"})}
        for line, expected in [("mCurrentFocus=Window{abc u0 free.nokaA/.Main}", "Android focused"),
                               ("Window{abc u0 free.nokaA/.Main}", "did not confirm visibility")]:
            with patch.object(app, "_rotation_snapshot", return_value=snapshot), patch.object(
                    app.time, "sleep"), patch.object(app, "shell_timeout", side_effect=[(0, ""), (0, line)]) as cmd:
                self.assertIn(expected, app._rotation_restore_window({}, "free.nokaA"))
                self.assertEqual([c.args[0] for c in cmd.call_args_list],
                                 ["am task focus 316", "dumpsys window windows"])

    def test_missing_or_shared_task(self):
        for tasks in (None, set(), {"1", "2"}, {"2"}):
            with patch.object(app, "_rotation_snapshot", return_value={
                    "A": ({"11"}, tasks), "B": ({"22"}, {"2"})}), patch.object(app, "shell_timeout") as cmd:
                self.assertIn("No action", app._rotation_restore_window({}, "A"))
                cmd.assert_not_called()

class RotationDashboard(unittest.TestCase):
    def test_wait_precision(self):
        self.assertEqual(app._rotation_wait_text(3*3600 + 47*60), "3h 47m")
        self.assertEqual(app._rotation_wait_text(3600), "1h 00m")
        self.assertEqual(app._rotation_wait_text(62), "1m 02s")
        self.assertEqual(app._rotation_wait_text(0), "Now")

    def test_shopping_clock_and_stop(self):
        frames = []
        with patch.object(app.time, "monotonic", side_effect=[0, 0, 1, 60]), patch.object(
                app, "_rejoin_only_sleep", return_value=True):
            self.assertTrue(app._rotation_shopping(lambda s, r, t: frames.append(t), {}, None))
        self.assertEqual(frames, [60, 59])
        with patch.object(app, "_rejoin_only_sleep", return_value=False):
            self.assertFalse(app._rotation_shopping(lambda *_: None, {}, None))

    def test_coin_and_schedule_display(self):
        with patch("shutil.get_terminal_size", return_value=os.terminal_size((110, 24))), patch.object(app, "now", return_value=100), patch.object(app, "draw_table") as draw, patch("builtins.print"):
            app._rotation_dashboard({}, {"a": ["pkg", "Alice", 340, "Verified +10", 12100]}, [], "Next")
            self.assertEqual([v for v, _ in draw.call_args.args[1][0]][2:], ["340", "60", "Verified +10", "3h 20m", "6", "23h 25m"])

    def test_live_rotation_handoff(self):
        tabs = [Rotation.tab, dict(Rotation.tab, package="free.nokaB", user_name="Bob")]
        def visit(tab, cfg, completed, previous, progress):
            if tab == tabs[0]:
                progress({"garden_coins": 340}, ("Verified +10", 13000), 59)
                return "Verified +10", 13000
            return "Cooldown", 15000

        with TemporaryDirectory() as folder, patch("builtins.input", return_value="y"), patch.object(
                app, "_rotation_prepare"), patch.object(app, "read_state", return_value=(None, "missing")), patch.object(
                app, "_rejoin_only_poll_stop", return_value=False), patch.object(app, "now", return_value=1000), patch.object(
                app, "_rotation_visit", side_effect=visit), patch.object(app.sys.stdout, "isatty", return_value=True), patch.object(
                app, "_rejoin_only_sleep", return_value=False) as sleep, patch("builtins.print") as output:
            app._run_garden_rotation({}, tabs, Path(folder))
            lines = [str(c.args[0]) for c in output.call_args_list if c.args]
            self.assertTrue(any("Shopping 59s" in line and "Next: Bob queued" in line for line in lines))
            self.assertIn("Next: Alice in 3h 20m", lines)
            sleep.assert_called_with(2)
            saved = json.loads((Path(folder) / "garden-rotation.json").read_text())
            self.assertEqual(saved["free.nokaA/alice"]["due"], 13000)

    def test_eta_uses_first_wait_once(self):
        self.assertEqual(app._rotation_eta(350, "Cooldown", 13980, 0), ("50", "5", "19h 57m"))
        self.assertEqual(app._rotation_eta(399, "Verified +10", 160, 100), ("1", "1", "1m 00s"))
        self.assertEqual(app._rotation_eta(390, "Awaiting ascension", 0, 100), ("10", "1", "Now"))

    def test_eta_uncertain_or_already_spent(self):
        self.assertEqual(app._rotation_eta(0, "Done", 0, 100), ("0", "0", "Done"))
        self.assertEqual(app._rotation_eta(None, "Check", 0, 100), ("-", "-", "-"))
        self.assertEqual(app._rotation_eta(310, "Low funds", 9999, 100), ("90", "9", "-"))
