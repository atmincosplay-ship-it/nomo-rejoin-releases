import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import nomo_rejoin_dev as app


class HatcherPerformance(unittest.TestCase):
    def setUp(self):
        self.core = app.RejoinCore([], {}, {})
        self.core.set_hatcher_tabs([{"package": p} for p in "abc"])
        self.clock = self.enterContext(patch.object(app, "now", return_value=1800000000))
        self.enterContext(patch.object(app, "_PROC_CACHE", {"ts": 0, "names": set(), "ok": False}))
        self.ps = self.enterContext(patch.object(app, "shell_timeout", return_value=(0, "a b c")))

    def test_healthy_minute(self):
        for tick in range(6):
            self.clock.return_value += 10
            for pkg in "abc":
                state = {"ts": app.now()-1, "age": 1, "job_id": "game"}
                self.assertEqual(app._hatcher_process_status(self.core, pkg, state)[0], "ALIVE")
        self.assertEqual(self.ps.call_count, 2)

    def test_cache_requires_new_clean_report_and_no_pending_work(self):
        app._hatcher_process_status(self.core, "a", None)
        self.clock.return_value += 10
        good = {"ts": app.now()-1, "age": 1, "job_id": "game"}
        with patch.object(app, "package_alive_status", return_value=("UNKNOWN", "")) as check:
            for state in (None, dict(good, age=16), dict(good, ts=app.now()-10),
                          dict(good, disconnected=True), dict(good, job_id="")):
                self.assertEqual(app._hatcher_process_status(self.core, "a", state)[0], "UNKNOWN")
            self.assertEqual(app._hatcher_process_status(self.core, "ab", good)[0], "UNKNOWN")
            self.core.waiting_package = "a"
            self.assertEqual(app._hatcher_process_status(self.core, "a", good)[0], "UNKNOWN")
            self.assertEqual(check.call_count, 7)

    def test_timestamp_cache_is_local_to_one_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a_state.json"
            tab = {"stat_file": str(path), "user_name": "a"}
            path.write_text(json.dumps({"ts": app.now()-10}))
            with patch.object(Path, "read_text", autospec=True, side_effect=Path.read_text) as reads:
                self.assertEqual(app.read_state(tab)[0]["age"], 10)
                self.assertEqual(reads.call_count, 2)
            other = path.with_name("b_state.json")
            other.write_text(json.dumps({"ts": app.now()}))
            self.assertEqual(app.resolve_state_path(tab), other)
            path.write_text(other.read_text())
            self.assertEqual(app.resolve_state_path(tab), path)

    def test_three_delta_profiles_resolve_each_path_once_per_read(self):
        tabs = [dict(package=p, user_name=p,
                     stat_file=str(app.DELTA_GLOBAL_STATE_DIR / f'{p}_state.json')) for p in 'abc']
        with patch.object(app, 'load_json', return_value={'tabs': tabs}), \
                patch.object(Path, 'resolve', autospec=True, side_effect=Path.resolve) as resolve:
            for tab in tabs:
                app.read_state(tab)
            self.assertEqual(resolve.call_count, 6)
            tabs[1]['user_name'] = 'a'
            self.assertEqual(app.read_state(tabs[0])[1], 'Delta mapping conflict')

    def test_healthy_display_skips_only_clock_changes(self):
        row = dict(status='Ingame', age=1, session='1m', pets=20)
        key = app._hatcher_screen_key([row], 'OK')
        self.assertIsNotNone(key)
        self.assertEqual(key, app._hatcher_screen_key([dict(row, age=5, session='2m')], 'OK'))
        self.assertNotEqual(key, app._hatcher_screen_key([dict(row, pets=21)], 'OK'))
        self.assertIsNone(app._hatcher_screen_key([dict(row, status='Stale')], 'OK'))

    def test_counter_uses_service_events_without_ui_scans(self):
        for source in (Path(__file__).with_name('nomo_pet_counter.lua').read_text(),
                       app.PET_COUNTER_FALLBACK_TEMPLATE):
            self.assertNotIn('collectVisibleTexts', source)
            self.assertNotIn('collectRobloxPromptTexts', source)
            self.assertNotIn(':GetDescendants()', source)
            self.assertNotIn('scanTextObjects', source)
            self.assertIn('ErrorMessageChanged:Connect(onServiceError)', source)
            self.assertIn('errorConnection:Disconnect()', source)
            self.assertNotIn('GuiService:', source.split('local function buildState()', 1)[1])
