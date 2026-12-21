import unittest
from unittest.mock import patch
import nomo_rejoin_dev as app


class ThreeTabs(unittest.TestCase):
    def setUp(self):
        self.tabs = [{"package": name} for name in "abc"]
        self.queue = [{"tab": tab} for tab in self.tabs]
        self.core = app.RejoinCore(self.queue, {}, {})
        self.core.set_hatcher_tabs(self.tabs)

    def test_auto_grid(self):
        for size in [(1280, 720), (800, 463)]:
            with patch.object(app, "_screen_size", return_value=size):
                layout = app._compute_captcha_safe_layout({}, list("abc"))
            a, b, c = layout["cells"].values()
            x, y, _, _ = layout["termux"]
            self.assertEqual((a[0], a[1]), (c[0], b[1]))
            self.assertTrue(a[2] < b[0] and a[3] < c[1])
            self.assertTrue(x >= c[2] and y >= b[3])
            self.assertFalse(layout["termux_overlaps"])
        self.assertEqual(app._auto_layout_shape_for_count(4), (3, 2))
        self.assertEqual(app._selected_layout_shape({"visual_layout_template": "3x2"}, 3)[1:], (3, 2))

    def test_sequential(self):
        t = app.now()
        good = dict(ts=t, age=0, job_id="server")
        for pkg in "ab":
            self.assertEqual(self.queue.pop(self.core.next_open_index())["tab"]["package"], pkg)
            self.core.record_hatcher_open(pkg, t - 5)
            for state in [None, dict(good, ts=t-6), dict(good, job_id=""),
                          dict(good, _android_disconnect_confirmed=True)]:
                self.core.observe_hatcher_game(pkg, "ALIVE", state)
                self.assertIsNone(self.core.next_open_index())
            self.core.observe_hatcher_game("c", "ALIVE", good)
            self.core.observe_hatcher_game(pkg, "DEAD", good)
            with patch.object(self.core, "poll_solver_jobs"):
                self.assertFalse(self.core.process())
            self.core.observe_hatcher_game(pkg, "ALIVE", good)
        self.assertEqual(self.queue[self.core.next_open_index()]["tab"]["package"], "c")

    def test_retry_and_disable(self):
        self.core.record_hatcher_open("a", app.now() - 600)
        self.queue.append(self.queue.pop(0))
        self.assertEqual(self.core.next_open_index(), 2)
        self.core.set_hatcher_tabs(self.tabs[1:])
        self.assertEqual(self.core.next_open_index(), 0)
