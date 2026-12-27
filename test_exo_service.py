from unittest import TestCase
from unittest.mock import patch
import nomo_rejoin_dev as app


class ServiceTests(TestCase):
    def test_wait_for_pending_sync(self):
        job = {"running": True}
        with patch.object(app, "_EXOTIC_SERVICE", object()), patch.object(
                app, "_exotic_service_tick", return_value="idle"), patch.object(
                app, "_EXOTIC_KEY_JOB", job), patch.object(
                app.time, "sleep", side_effect=lambda _: job.update(running=False)) as sleep:
            app._exotic_before_launch()
            sleep.assert_called_once_with(0.25)

    def test_timeout(self):
        with patch.object(app, "_EXOTIC_SERVICE", object()), patch.object(
                app, "_exotic_service_tick"), patch.object(app, "_EXOTIC_KEY_JOB", {"running": True}), patch.object(
                app.time, "monotonic", side_effect=[0, 16]), patch("builtins.print") as warning:
            app._exotic_before_launch()
            warning.assert_called_once()

    def test_periodic_settings(self):
        section = app._MERGED_SECTIONS[str(app.CONFIG_FILE)]
        with patch.object(app, "_nomo_read_all", return_value={section: {"exotic_key_manager_enabled": False}}):
            self.assertEqual(app._exotic_service_tick(), "disabled")

    def test_one_worker(self):
        with patch.object(app, "_EXOTIC_SERVICE", None), patch.object(app.threading, "Thread") as worker:
            app._start_exotic_service()
            app._start_exotic_service()
            worker.return_value.start.assert_called_once()
