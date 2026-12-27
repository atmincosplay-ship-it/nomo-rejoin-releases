from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import nomo_rejoin_dev as app


class Mapping(TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.home / ".nomo/garden-accounts.json"
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.enterContext(patch.object(app, "pause"))
        self.enterContext(patch.object(app, "now", return_value=1000))
        self.enterContext(patch.object(app, "load_hatcher_config", return_value={}))
        self.enterContext(patch.object(app, "hatcher_profiles", return_value=[]))
        self.tab = dict(package="free.nokaA", user_name="Old", user_id="1",
                        server_link="roblox://placeId=126884695634066&linkCode=abc")
        self.state = dict(username="New", user_id="2", ts=999, place_id="126884695634066", job_id="g")
        self.cfg = dict(tabs=[self.tab])

    def change(self, name="New", confirm="y"):
        with patch.object(app, "read_state", return_value=(self.state, None)), patch(
                "builtins.input", side_effect=[name, confirm]):
            app._garden_refresh([self.tab], self.cfg["tabs"], self.path)

    def test_assign_and_restore(self):
        self.path.parent.mkdir()
        history = self.path.parent / "garden-400.json"
        history.write_text('{"1":true}')
        self.change()
        mapped, = app.garden_tracker_tabs(self.cfg)
        self.assertEqual(app._rotation_identity(mapped, self.state), "2")
        self.assertEqual(app._rotation_route(mapped, [], {}), "")
        self.assertEqual(self.tab["user_name"], "Old")
        self.change("-")
        self.assertEqual(app.garden_tracker_tabs(self.cfg), [self.tab])
        self.assertEqual(history.read_text(), '{"1":true}')

    def test_reject_unverified(self):
        for diff in (dict(ts=960), dict(username="Old"), dict(user_id=""), dict(disconnected=True)):
            with patch.dict(self.state, diff), self.assertRaises(ValueError):
                self.change()
        self.assertFalse(self.path.exists())

    def test_cancel_and_duplicate(self):
        self.change(confirm="n")
        self.cfg["tabs"].append(dict(package="free.nokaB", user_name="NEW"))
        with self.assertRaises(ValueError):
            self.change()
        self.assertFalse(self.path.exists())
