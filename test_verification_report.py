from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import nomo_rejoin_dev as app


class VerificationReport(TestCase):
    def test_hold_priority_expiry_and_account_change(self):
        holds = {"A": dict(reason="account_locked"), "B": dict(reason="captcha", retry_at=5),
                 "C": dict(reason="manual login"), "D": dict(reason="captcha")}
        sched = {k: dict(status="No fresh data") for k in ("A/alice", "B/bob", "E/old")}
        mappings = {"E": dict(user_name="New"), "A": dict(user_name="Alice")}
        rows = app._verification_report_rows({}, holds, mappings, sched, 10)
        self.assertEqual([r[2] for r in rows], ["Account locked", "Unverified timeout",
                                                "Login required", "CAPTCHA"])
        self.assertEqual(holds["B"]["retry_at"], 5)

    def test_local_export_excludes_raw_data(self):
        holds = {"A": dict(reason="captcha PRIVATE", timestamp=12345, cookie="PRIVATE")}
        with TemporaryDirectory() as d, patch.object(Path, "home", return_value=Path(d)), patch.object(
                app, "_load_captcha_holds", return_value=(holds, {})), patch.object(
                app, "pause"), patch.object(app, "clear"), patch.object(app, "banner"), patch.object(
                app, "draw_table"), patch("builtins.input", return_value="1"):
            app.verification_report_menu({"tabs":[dict(package="A", user_name="Alice", password="PRIVATE")]})
            path, = (Path(d)/".nomo").glob("verification-*.txt")
            self.assertNotIn("PRIVATE", path.read_text())
            self.assertIn("A\tAlice\tCAPTCHA", path.read_text())
            self.assertEqual(path.stat().st_mode & 0o077, 0)

    def test_groups_partition_saved_records(self):
        labels = ["Account locked", "Face verification", "CAPTCHA", "Challenge",
                  "Login required", "Unverified timeout", "Moderation", "Other hold"]
        rows = [(str(i), "User", label, "-") for i, label in enumerate(labels)]
        groups = app._verification_groups(rows)
        self.assertEqual([len(g) for _, g in groups], [8, 2, 2, 1, 1, 2])
        self.assertEqual([r for _, group in groups[1:] for r in group], rows)

    def test_recovery_filtered_report(self):
        holds = {"A":dict(reason="captcha"), "B":dict(reason="manual login")}
        with TemporaryDirectory() as d, patch.object(Path, "home", return_value=Path(d)), patch.object(
                app, "_load_captcha_holds", return_value=(holds, {})), patch.object(
                app, "pause"), patch.object(app, "clear"), patch.object(app, "banner"), patch.object(
                app, "draw_table"), patch.object(app, "drain_stdin"), patch.object(app, "reset_terminal"), patch(
                "builtins.input", side_effect=["10","2","3","1","0"]):
            app.recovery_menu({})
            path, = (Path(d)/".nomo").glob("verification-*.txt")
            self.assertIn("CAPTCHA", path.read_text())
            self.assertNotIn("Login required", path.read_text())
