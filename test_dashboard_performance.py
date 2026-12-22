import unittest
from unittest.mock import patch
import nomo_rejoin_dev as app


class PerformanceTests(unittest.TestCase):
    def test_old_metrics_option_cannot_request_extra_process_data(self):
        with patch.object(app, '_PROC_CACHE', {}), patch.object(
                app, 'shell_timeout', return_value=(0, 'NAME\nclone.a')) as shell:
            app.refresh_process_list({'dashboard_metrics': True, '_dashboard_pids': True})
            self.assertEqual(app._PROC_CACHE['names'], {'NAME', 'clone.a'})
            shell.assert_called_once()
            self.assertEqual(shell.call_args.args[0], 'ps -A -o NAME 2>/dev/null')

    def test_reported_does_not_force_redraw(self):
        row = dict(status='Reported', age=2)
        key = app._hatcher_screen_key([row], '')
        self.assertIsNotNone(key)
        row['age'] = 9
        self.assertEqual(key, app._hatcher_screen_key([row], ''))
