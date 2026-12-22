import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import nomo_rejoin_dev as app


class ExoReadback(unittest.TestCase):
    def test_target_only_team_and_real_mismatches(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(app, 'DELTA_WORKSPACE_BACKUP_DIR', root))
        master = {'event': {'enabled': True}, 'team': ['source']}
        manifest = {'parsed': {'file1_hatching.json': master}}
        item = dict(uid='123', username='test', exo_dir=root, file1_name='file1_hatching.json')
        target = root / '123file1.json'
        target.write_text(json.dumps({'local': {'idle_team': ['mine']}, 'team': []}))
        ok, note, _ = app.install_exotic_master_plan(manifest, [item])
        self.assertTrue(ok, note)

        def verify():
            return app._verify_exotic_install_plan(manifest, [item])[0][1:]

        self.assertEqual(verify(), (True, ''))
        saved = json.loads(target.read_text())
        self.assertEqual(saved['local']['idle_team'], ['mine'])
        self.assertEqual(saved['team'], [])
        for key, value, path in [('event', {'enabled': 1}, 'event.enabled'),
                                 ('local', {'idle_team': []}, 'local.idle_team'),
                                 ('team', ['foreign'], 'team'),
                                 ('extra', False, 'extra')]:
            target.write_text(json.dumps({**saved, key: value}))
            passed, reason = verify()
            self.assertFalse(passed)
            self.assertIn(path, reason)

    def test_team_cannot_replace_normal_setting(self):
        with self.assertRaisesRegex(ValueError, 'event'):
            app._exo_build_identity_safe_master({'event': True}, {'event': {'idle_team': []}})
