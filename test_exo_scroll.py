import io
import unittest
from unittest.mock import patch
import nomo_rejoin_dev as app


class KeyMenu(unittest.TestCase):
    def run_menu(self, keys, events):
        def mock(name, value=None):
            return self.enterContext(patch.object(app, name, return_value=value))
        mock("drain_stdin")
        mock("load_config", {})
        mock("load_exotic_key_state", {})
        mock("banner")
        clear = mock("clear")
        tick = mock("exotic_key_manager_tick")
        with patch.object(app.sys, "stdin", io.StringIO(keys)), patch.object(
                app.sys, "stdout", io.StringIO()), patch.object(
                app.select, "select", side_effect=[([1] if e else [], [], []) for e in events]):
            app.exotic_key_settings_menu({})
        return clear.call_count, tick.call_count

    def test_idle_ticks_without_redraw(self):
        self.assertEqual(self.run_menu("0\n", [0,0,1]), (1,3))

    def test_manual_refresh(self):
        self.assertEqual(self.run_menu("R\n0\n", [1,0,1]), (2,3))

    def test_live_then_hold(self):
        self.assertEqual(self.run_menu("L\nL\n0\n", [1,0,1,0,1]), (4,5))
