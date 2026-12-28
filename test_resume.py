import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import nomo_rejoin_dev as app


class Resume(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.enterContext(patch("builtins.print"))
        self.cfg = {"tabs": [{"package": "a", "user_name": "one", "server_link": "secret"}]}
        self.enterContext(patch.object(app, "load_config", return_value=self.cfg))
        self.start = self.enterContext(patch.object(app, "start_active_rejoin_mode"))
        self.path = self.home / ".nomo/resume.json"

    def test_opt_in_stop_and_clean_exit(self):
        with app._resume_session(self.cfg, "market"):
            self.assertFalse(self.path.exists())
        app._resume_command("on")
        with app._resume_session(self.cfg, "market"):
            self.assertNotIn("secret", self.path.read_text())
            app._resume_command("stop")
            self.assertTrue(app.stop_requested())
            self.assertTrue(app._rejoin_only_poll_stop())
        with self.assertRaises(KeyboardInterrupt), app._resume_session(self.cfg, "market"):
            raise KeyboardInterrupt
        self.assertFalse(self.path.exists())

    def test_killed_controller(self):
        app._resume_command("on")
        child = subprocess.run([sys.executable, "-c", """
import os, nomo_rejoin_dev as app
with app._rejoin_controller('market'), app._resume_session(
        {'tabs':[{'package':'a','user_name':'one'}]}, 'market'):
    os._exit(17)
"""], env=dict(os.environ, HOME=str(self.home)))
        self.assertEqual(child.returncode, 17)
        with app._rejoin_controller("other"):
            self.assertFalse(app._resume_run())
        self.assertTrue(app._resume_run())
        self.start.assert_called_once()
        self.assertFalse(self.path.exists())

    def test_guardrails(self):
        app._resume_command("on")
        for changes in (dict(mode="booster"), dict(accounts=[]), dict(attempts=2)):
            record = dict(mode="market", accounts=app._resume_accounts(self.cfg, "market"), attempts=0)
            record.update(changes)
            self.path.write_text(json.dumps(record))
            self.assertFalse(app._resume_run())
        self.start.assert_not_called()

    def test_ascension_subset(self):
        app._resume_command("on")
        (self.home / app.AUTOEXEC_PET_COUNTER_FILE).write_text(app.pet_counter_autoexec_source())
        tabs = self.cfg["tabs"] + [dict(package="b", user_name="two", user_id="2",
            autoexec_path=str(self.home), _rotation_host="b",
            _rotation_link="roblox://navigation/share_links?code=test&type=Server")]
        self.path.write_text(json.dumps(dict(mode="ascension", attempts=0,
            accounts=app._resume_accounts({}, "ascension", tabs[1:]))))
        with patch.object(app, "garden_tracker_tabs", return_value=tabs), patch.object(
                app, "detect_installed_noka_packages", return_value=[]), patch.object(
                app, "load_hatcher_config", return_value={}), patch.object(
                app, "_rotation_private_plan", return_value=tabs[1:]) as plan, patch.object(
                app, "_run_garden_rotation") as run:
            self.assertTrue(app._resume_run())
            self.assertEqual(plan.call_args.args[1], tabs[1:])
            self.assertEqual(run.call_args.args[0]["_rotation_selected"], ["b"])
            self.assertEqual(run.call_args.args[-1], 1)

    def test_boot_hook(self):
        app._resume_command("boot")
        hook = self.home / ".termux/boot/nomo-dev-resume"
        subprocess.run(["sh", "-n", str(hook)], check=True)
        app._resume_command("off")
        self.assertFalse(hook.exists())
