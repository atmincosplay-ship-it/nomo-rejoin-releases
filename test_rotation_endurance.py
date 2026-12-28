"""Accelerated option 24 runs. No Android, network, or real account data."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import nomo_rejoin_dev as app


class Endurance(TestCase):
    def test_rotation_to_completion(self):
        for count in (3, 10, 15):
            with self.subTest(count=count), TemporaryDirectory() as folder:
                self.simulate(count, Path(folder))

    def simulate(self, count, root):
        link = "roblox://placeId=126884695634066&linkCode=123"
        tabs = [dict(package=f"free.noka{chr(65+i)}", user_name=f"Player{i}",
                     user_id=str(i+1), _rotation_link=link) for i in range(count)]
        reports = {t["package"]: dict(user_id=t["user_id"], username=t["user_name"],
                   ts=1799999999, garden_coins=0, total_rebirths=0, job_id="test",
                   place_id="126884695634066", ascension_cooldown=0) for t in tabs}
        start = clock = 1800000000
        active = None
        launches = []
        earliest = {}
        failures = []
        blocked = []
        stop_at = start + 12 * 3600

        def sleep(seconds):
            nonlocal clock
            clock += seconds
            self.assertLess(clock - start, 9 * 86400)
            return True

        def launch(pkg, route, cfg, **kwargs):
            nonlocal active
            self.assertIsNone(active)
            self.assertEqual(route, link)
            self.assertGreaterEqual(clock, earliest.get(pkg, 0))
            self.assertLess(reports[pkg]["garden_coins"], 400)
            launches.append(pkg)
            self.assertLessEqual(len(launches), count * 40 + 3)
            if pkg == "free.nokaB" and launches.count(pkg) <= 2:
                failures.append(clock)
                earliest[pkg] = clock + 300
                return False, "offline"
            active = pkg
            return True, "opened"

        def read(tab):
            pkg = tab["package"]
            r = reports[pkg]
            if active == pkg:
                r["ts"] = clock
                if pkg == "free.nokaC" and launches.count(pkg) == 1:
                    r["garden_funded"] = False
                    earliest[pkg] = clock + 86400
                else:
                    r.update(garden_funded=True, ascension_cooldown=14400)
                    r["garden_coins"] += 10
                    r["total_rebirths"] += 1
                    earliest[pkg] = clock + 14460
            return dict(r, age=clock-r["ts"]), None

        def close(pkg, cfg, peers):
            nonlocal active
            self.assertEqual(active, pkg)
            active = None

        def alive(pkg, *args, **kwargs):
            if pkg == "free.nokaB" and len(blocked) < 4:
                blocked.append(clock)
                earliest[pkg] = clock + 300
                return "UNKNOWN", "transient process query failure"
            return ("ALIVE" if active == pkg else "DEAD", "")

        with patch.multiple(app, now=lambda: clock, read_state=read, open_roblox=launch,
                            _rotation_prepare=lambda *_: None, _rotation_close=close,
                            package_alive_status=alive, _rejoin_only_sleep=sleep,
                            _rejoin_only_poll_stop=lambda: clock >= stop_at), patch.object(
                app.time, "monotonic", lambda: clock), patch.object(app.sys.stdout, "isatty", lambda: False), patch(
                "builtins.print", lambda *a, **kw: None), patch("builtins.input", lambda _: "y"):
            app._run_garden_rotation({}, tabs, root)
            self.assertEqual([t - blocked[0] for t in blocked], [0, 5, 20, 50])
            self.assertLess(launches.index("free.nokaC"), launches.index("free.nokaB"))
            self.assertEqual(len(failures), 2)
            self.assertGreaterEqual(clock, stop_at)
            self.assertEqual(reports["free.nokaC"]["garden_coins"], 0)
            stop_at = start + 9 * 86400
            app._run_garden_rotation({}, tabs, root)
            self.assertEqual(len(launches), count * 40 + 3)
            self.assertIsNone(active)
            log = (root / "garden-activity.jsonl").read_text()
            self.assertNotIn(link, log)
            events = [json.loads(line) for line in log.splitlines()]
            self.assertEqual({e["package"] for e in events if e["status"] == "Done"}, set(reports))
            self.assertEqual([e["failures"] for e in events if e["status"] == "Launch failed"], [1, 2])
            self.assertTrue(any(e["status"] == "Verified +10" and e["coins"] == 10 for e in events))
            self.assertEqual(json.loads((root / "garden-400.json").read_text()),
                             {t["user_id"]: True for t in tabs})
            for r in reports.values():
                self.assertEqual(r["garden_coins"], 400)
                r["garden_coins"] = 0
            app._run_garden_rotation({}, tabs, root)
            self.assertEqual(len(launches), count * 40 + 3)

    @patch.object(app, "now", return_value=1000)
    def test_per_account_retry_schedule(self, clock):
        for reason in ("Deferred", "No fresh data", "Launch failed", "EXO key missing",
                       "EXO runtime failed", "Check private server", "Unconfirmed"):
            record = {}
            for count in range(1, 11):
                record = app._rotation_retry_record(json.loads(json.dumps(record)), reason, 4600)
                self.assertEqual(record["due"], 1300)
                self.assertEqual(record["failures"], count)
            changed = "Deferred" if reason == "Launch failed" else "Launch failed"
            self.assertEqual(app._rotation_retry_record(record, changed, 1900)["failures"], 1)
            for status, due in (("Verified +10", 15000), ("Low funds", 87400),
                                ("Cooldown", 1234), ("Done", 0), ("Check account", 0)):
                self.assertEqual(app._rotation_retry_record(record, status, due),
                                 dict(status=status, due=due))

    def test_saved_backoff_shortened_once(self):
        with TemporaryDirectory() as folder, patch.object(app, "_rotation_prepare"), patch.object(
                app, "_setup_yes_no", return_value=True), patch.object(app, "_rejoin_only_poll_stop",
                return_value=True), patch.object(app, "read_state", return_value=(None, "missing")), patch.object(
                app, "now", return_value=1000) as clock:
            root = Path(folder)
            schedule = root / "garden-rotation.json"
            tabs = [dict(package=p, user_name=p) for p in "ABCDE"]
            schedule.write_text(json.dumps({
                "A/a": dict(status="No fresh data", failures=6, due=4600),
                "B/b": dict(status="Cooldown", due=14500),
                "C/c": dict(status="Low funds", due=87000),
                "D/d": dict(status="Launch failed", due=1100),
                "E/e": dict(status="Verified +10", due=14900)}))
            app._run_garden_rotation({}, tabs, root)
            clock.return_value = 1050
            app._run_garden_rotation({}, tabs, root)
            saved = json.loads(schedule.read_text())
            self.assertEqual([saved[k]["due"] for k in sorted(saved)], [1300,14500,87000,1100,14900])
            self.assertEqual(saved["A/a"]["failures"], 6)
