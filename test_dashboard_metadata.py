import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import nomo_rejoin_dev as app


class DashboardMetadata(unittest.TestCase):
    def test_verified_version_and_stable_id(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(app, 'BASE_DIR', Path(tmp)):
            device = app._dashboard_metadata()['device']
            records = [({'pkg': 'a', 'uid': '11'}, True, ''),
                       ({'pkg': 'b', 'uid': '22'}, False, 'mismatch')]
            app._dashboard_metadata(records, 3)
            data = app._dashboard_metadata()
            self.assertEqual(data['device'], device)
            self.assertEqual(data['versions'], {'a': {'11': 3}, 'b': {'22': None}})

    def test_signature_changed_by_instance_and_config_only(self):
        row = dict(device_id='alpha', job_id='one', exo_version=1)
        sig = app.hatcher_signature({}, row)
        self.assertNotEqual(sig, app.hatcher_signature({}, dict(row, job_id='two')))
        self.assertNotEqual(sig, app.hatcher_signature({}, dict(row, exo_version=2)))
        self.assertEqual(sig, app.hatcher_signature({}, dict(row, state_ts=1, state_age=2)))

    def test_real_share_code_only(self):
        raw = "roblox://placeId=123&accessCode=secret"
        share = "https://www.roblox.com/share?code=abc123&type=Server"
        profile = dict(server_link=raw)
        self.assertEqual(app._dashboard_share_url(profile), "")
        profile["private_server_browser_link"] = share
        self.assertEqual(app._dashboard_share_url(profile), share)
        self.assertEqual(profile["server_link"], raw)
        profile["manual_server_link"] = "old"
        self.assertEqual(app._dashboard_share_url(profile), "")
        profile["server_link"] = "roblox://navigation/share_links?code=abc123&type=Server"
        self.assertEqual(app._dashboard_share_url(profile), share)
