import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import nomo_rejoin_dev as app


class PerformanceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.sampler = app._DashboardSampler(self.root)
        self.clock = self.enterContext(patch.object(app.time, 'monotonic', return_value=0))
        self.shell = self.enterContext(patch.object(app, 'shell_timeout'))
        self.root.joinpath('meminfo').write_text('MemTotal: 4096 kB\nMemAvailable: 1024 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n')

    def sample(self, t, busy, idle, start=1):
        self.clock.return_value = t
        self.root.joinpath('stat').write_text(f'cpu {busy} 0 0 {idle} 0 0 0 0\n')
        proc = self.root / '123'
        proc.mkdir(exist_ok=True)
        proc.joinpath('cmdline').write_bytes(b'clone.a\0')
        fields = [0]*22
        fields[11] = t*os.sysconf('SC_CLK_TCK')
        fields[19] = start
        fields[21] = 256
        proc.joinpath('stat').write_text('123 (a b) '+' '.join(map(str,fields)))
        self.sampler.sample({'clone.a','clone.b'}, {'clone.a':123, 'clone.b':123})
        return self.sampler.report('clone.a')

    def test_rates_window_and_process_restart(self):
        self.assertNotIn('cpu',self.sample(0,10,10))
        self.assertEqual(self.sample(10,30,10)['samples'],1)
        row=self.sample(60,30,70)
        self.assertEqual(row['cpu'][0],25)
        self.assertEqual(row['ram'][0],3)
        self.assertEqual(row['clone_cpu'][0],100)
        self.assertNotIn('clone_ram',self.sampler.report('clone.b'))
        self.assertEqual(self.sample(120,90,90)['cpu'],[75,50,75])
        self.assertNotIn('clone_cpu',self.sample(180,110,110,start=2))
        self.assertEqual(self.sample(600,120,120)['samples'],1)
        self.shell.assert_not_called()

    def test_denied_proc_does_not_force_shell_or_cloud(self):
        self.sampler.sample({'a'},{'a':123})
        row=self.sampler.report('a')
        self.assertNotIn('cpu',row)
        self.assertNotIn('clone_ram',row)
        self.assertEqual(app.hatcher_signature({},{}),app.hatcher_signature({},dict(performance=row)))
        self.shell.assert_not_called()

    def test_pid_collection_reuses_process_check(self):
        self.shell.return_value=(0,'PID NAME\n123 clone.a\n124 clone.b')
        with patch.object(app,'_PROC_CACHE',{}):
            self.assertEqual(app.package_alive_status('clone.a',{'_dashboard_pids':True})[0],'ALIVE')
            self.assertEqual(app._PROC_CACHE['dashboard_pids']['clone.a'],'123')
        self.shell.assert_called_once()
