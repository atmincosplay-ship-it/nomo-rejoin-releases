import unittest
from unittest.mock import Mock
import nomo_rejoin_dev as app


class SessionTest(unittest.TestCase):
    def test_hidden_or_disconnected_session(self):
        core = Mock(cfg={}, soft_recovery={}, missing_activity={})
        runtime = {}
        core.runtime_tab.return_value = runtime
        tabs = [dict(package=p, server_link="invite") for p in "ABC"]
        states = {}
        rows = []
        for tab in tabs:
            pkg = tab["package"]
            state = dict(ts=app.now(), age=1, job_id="shared",
                         session_signal="no_game" if pkg == "C" else "linked")
            states[pkg] = state, None
            status, note = app._hatcher_recovery_status(
                core, tab, "ALIVE", state, {"status": "Ingame"})
            rows.append(dict(pkg=pkg, status=status, note=note))
        app.annotate_hatcher_sessions(rows, tabs, states)
        self.assertEqual([r["status"] for r in rows], ["Linked", "Linked", "No game"])
        self.assertEqual([r["note"] for r in rows[:2]], ["Job match"] * 2)
        self.assertNotIn("match", rows[2]["note"])
        self.assertEqual(core.observe_hatcher_game.call_count, 2)
        runtime["hatcher_visible_home_at"] = app.now()
        self.assertEqual(app._hatcher_recovery_status(
            core, tabs[0], "ALIVE", states["A"][0], {})[0], "Home")
        self.assertEqual(core.observe_hatcher_game.call_count, 2)

    def test_evidence(self):
        state = dict(ts=app.now(), job_id="shared", place_id=1)
        for signal, label in [(None, "Reported"), ("unknown", "Reported"),
                              ("loading", "Loading"), ("linked", "Linked")]:
            state["session_signal"] = signal
            self.assertEqual(app._hatcher_session_status(state)[0], label)
        self.assertEqual(app._hatcher_session_status(state, 2)[0], "Check")
        state["ts"] -= 60
        self.assertEqual(app._hatcher_session_status(state)[0], "Check")
