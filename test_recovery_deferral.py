import unittest
from unittest.mock import patch
import nomo_rejoin_dev as app


class RecoveryDeferral(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch.object(app.time, "monotonic", return_value=100))
        self.queue = []
        self.enterContext(patch.object(app, "direct_moderation_guard_before_open", return_value=(False, "")))
        self.core = app.RejoinCore(self.queue, {}, {})
        for pkg in "ab":
            self.core.queue({"package": pkg}, "market", "restart")

    def test_unavailable_process_defers_only_target(self):
        for target, scheduled in [("market", False), ("hatcher", False),
                                  ("booster", False), ("hatcher", True)]:
            with self.subTest(target=target, scheduled=scheduled):
                item = self.queue[0]
                item.update(target=target, scheduled=scheduled, confirmed_closed_only=scheduled)
                with patch.object(self.core, "poll_solver_jobs"), patch.object(self.core, "save"), \
                     patch.object(app, "log_activity"), patch.object(app, "package_alive_status",
                     return_value=("UNKNOWN", "")), patch.object(self.core, "open_cycle") as launch:
                    self.assertTrue(self.core.process())
                    launch.assert_not_called()
                self.assertIs(self.queue[0], item)
                self.assertEqual(self.core.next_open_index(), 1)
                self.assertIn("Process check unavailable", self.core.queue_display("a", "", "")[1])
                self.assertEqual(self.core.queue_display("b", "", "")[0], "Next")
                self.clock.return_value = item["check_after"]
                self.assertEqual(self.core.next_open_index(), 0)

    def test_backoff_respects_loading_and_cancel(self):
        self.core.waiting_package = "a"
        for seconds in (5, 10, 20, 40, 60, 60):
            self.core.defer_check(self.queue.pop(0), {}, "Activity")
            self.assertIsNone(self.core.next_open_index())
            self.clock.return_value += seconds
            self.assertEqual(self.core.next_open_index(), 0)
        self.core.defer_check(self.queue.pop(0), {}, "Sibling PID")
        self.core.cancel("a")
        self.core.queue({"package": "a"}, "market", "new request")
        self.assertEqual(self.core.next_open_index(), 1)
