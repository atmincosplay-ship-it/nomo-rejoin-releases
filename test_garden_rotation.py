import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import nomo_rejoin_dev as app


class Rotation(unittest.TestCase):
    tab = dict(package="free.nokaA", user_name="Alice")
    state = dict(username="Alice", user_id="1", place_id="126884695634066", job_id="garden",
                 ts=1001, age=1, garden_coins=330, total_rebirths=33, ascension_cooldown=0)

    def test_result(self):
        with patch.object(app, "now", return_value=1000):
            self.assertIsNone(app._rotation_result(self.state, None, {}))
            self.assertEqual(app._rotation_result(dict(self.state, garden_funded=False), None, {}),
                             ("Low funds", 87400))
            post = dict(self.state, ascension_cooldown=500)
            self.assertEqual(app._rotation_result(post, (32, 320), {}), ("Verified +10", 1561))
            self.assertEqual(app._rotation_result(post, (32, 310), {}), ("Cooldown", 1561))
            self.assertIsNone(app._rotation_result(dict(post, garden_coins=None), None, {}))

    def visit(self, states, stopped=True):
        events = []
        def launch(pkg, link, cfg, **kw):
            self.assertEqual(link, app.DEFAULT_RESTOCK_LINK)
            events.append(("open", pkg))
            return True, ""
        def stop(pkg, cfg):
            events.append(("close", pkg))
            return stopped, "test"
        with patch.object(app, "now", return_value=1000), patch.object(app, "open_roblox", launch), \
                patch.object(app, "force_stop_package", stop), \
                patch.object(app, "package_alive_status", side_effect=[("DEAD",""),("ALIVE",""),("DEAD","")]), \
                patch.object(app, "_rejoin_only_sleep", side_effect=[True]*len(states)+[False]), \
                patch.object(app, "read_state", side_effect=[(s,None) for s in states]):
            try:
                return app._rotation_visit(self.tab, {}, {}, None)
            finally:
                self.assertEqual(events, [("open","free.nokaA"),("close","free.nokaA")])

    def test_fresh_only(self):
        states = [dict(self.state, ts=990, garden_coins=410),
                  dict(self.state, place_id="other", garden_coins=410),
                  self.state, dict(self.state, total_rebirths=34, garden_coins=340, ascension_cooldown=14400)]
        self.assertEqual(self.visit(states), ("Verified +10", 15461))
        self.assertEqual(self.visit([dict(self.state, username="Other")]), ("Check account", 0))
        self.assertEqual(self.visit([]), ("Stopped", 0))
        with self.assertRaisesRegex(ValueError, "halted"):
            self.visit([], False)

    def test_queue_and_restart(self):
        with TemporaryDirectory() as folder, patch("builtins.input",return_value="y"), \
                patch.object(app, "package_alive_status", return_value=("DEAD","")), \
                patch.object(app, "now",return_value=1002), patch.object(app,"_rejoin_only_poll_stop",return_value=False), \
                patch.object(app,"_rejoin_only_sleep",return_value=False) as sleep, \
                patch.object(app,"read_state",return_value=(None,"missing")), \
                patch.object(app,"_rotation_visit",side_effect=[("Cooldown",3000),("Low funds",9999)]) as visit:
            root = Path(folder)
            tabs=[self.tab,dict(package="free.nokaB",user_name="Bob")]
            for _ in range(2):
                app._run_garden_rotation({},tabs,root)
            self.assertEqual([c.args[0] for c in visit.call_args_list], tabs)
            sleep.assert_called_with(1998)

    def test_completion_and_cooldown_skip(self):
        with TemporaryDirectory() as folder, patch("builtins.input",return_value="y"), \
                patch.object(app,"package_alive_status",return_value=("DEAD","")), \
                patch.object(app,"now",return_value=1002), patch.object(app,"_rejoin_only_poll_stop",return_value=False), \
                patch.object(app,"_rejoin_only_sleep",return_value=False) as sleep, \
                patch.object(app,"read_state",side_effect=[(dict(self.state,garden_coins=400),None),
                    (dict(self.state,username="Bob",user_id="2",ascension_cooldown=500),None)]), \
                patch.object(app,"_rotation_visit") as visit:
            root = Path(folder)
            app._run_garden_rotation({},[self.tab,dict(package="free.nokaB",user_name="Bob")],root)
            visit.assert_not_called()
            sleep.assert_called_with(559)
            self.assertEqual(json.loads((root/"garden-400.json").read_text()),{"1":True})
