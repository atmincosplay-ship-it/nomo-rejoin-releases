import unittest
from unittest.mock import patch

import nomo_rejoin_dev as app


class CompanionTests(unittest.TestCase):
    def setUp(self):
        self.cfg = dict(backend_provider="cloudflare", cloudflare_worker_url="https://test.invalid",
                        cloudflare_secret="test-token")
        self.hcfg = dict(self.cfg, enabled=True, restart_hours=1, hatchers=[
            dict(package="free.nokaA", enabled=True, hatcher_name="Alice", server_link="roblox://test"),
            dict(package="free.nokaB", enabled=False, hatcher_name="Bob")])
        self.state = dict(username="Alice", user_id="123", age=1, ts=app.now()-1, job_id="job",
                          session_signal="linked", pet_count=44, egg_total=6, eggs={"egg": 6})
        for name, value in dict(load_config=self.cfg, load_runtime={}, exotic_key_manager_tick="reader_ok",
                                load_hatcher_runtime={"pending_remove_names":["old"]},
                                hatcher_read_state=(self.state, None), _dashboard_metadata={"device":"a","versions":{}},
                                exotic_status_note_for_username="", update_hatcher_runtime=None,
                                package_alive_status=("UNKNOWN",""), _auto_exo_before_open=4,
                                cloudflare_update_hatchers=(True,"ok")).items():
            setattr(self,name,self.enterContext(patch.object(app,name,return_value=value)))
        self.forbidden = [self.enterContext(patch.object(app, name, side_effect=AssertionError(name)))
                          for name in ("open_roblox","force_stop_package","core_rejoin_package","save_runtime",
                                       "shell_timeout","auto_sync_hatcher_market_allowlist","_hatcher_activity_packages")]

    def tearDown(self):
        for method in self.forbidden:
            method.assert_not_called()

    def test_upload_only(self):
        app._cloud_companion_cycle(self.cfg,self.hcfg,{})
        self.exotic_key_manager_tick.assert_called_once()
        self.hatcher_read_state.assert_called_once()
        self.package_alive_status.assert_not_called()
        _, entries, removes = self.cloudflare_update_hatchers.call_args.args
        self.assertEqual(removes,[])
        self.assertEqual(len(entries),1)
        self.assertEqual(entries[0][0],"Alice")
        row = entries[0][1]
        self.assertEqual((row["pet_count"],row["egg_total"],row["server_link"]),(44,6,"roblox://test"))

    def test_quiet_clone(self):
        self.state.update(age=600,ts=app.now()-600)
        for status in ("UNKNOWN","ALIVE","DEAD"):
            self.package_alive_status.return_value = status,""
            checks = {}
            for _ in range(2):
                app._cloud_companion_cycle(self.cfg,self.hcfg,checks)
        self.assertEqual(self.package_alive_status.call_count,3)
        self._auto_exo_before_open.assert_called_once()
        self.cloudflare_update_hatchers.assert_not_called()

    def test_identity_mismatch(self):
        self.state["username"]="Bob"
        app._cloud_companion_cycle(self.cfg,self.hcfg,{})
        self.cloudflare_update_hatchers.assert_not_called()
        self._auto_exo_before_open.assert_not_called()
