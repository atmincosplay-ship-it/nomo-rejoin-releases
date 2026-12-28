from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import nomo_rejoin_dev as app


class History(TestCase):
    def test_filter_and_reopen(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            app._rotation_log(root, ("b", "Bob", None, "Deferred", 1800000000), 2)
            path = root / "garden-activity.jsonl"
            with path.open("a") as stream:
                stream.write("broken line\n")
            app._rotation_log(root, ("a", "Alice", 20, "Verified +10", 1800000100))
            app._rotation_log(root, ("b", "Bob", 30, "Cooldown", 1800000200))
            with patch.object(app, "clear"), patch("builtins.input", return_value=""), patch("builtins.print") as out:
                app._rotation_history(root, [{"package":"b"}])
            text = str(out.call_args_list)
            self.assertNotIn("Alice", text)
            self.assertLess(text.index("Cooldown"), text.index("Deferred ×2"))
            self.assertEqual(path.stat().st_mode & 0o077, 0)

    def test_write_error_nonfatal(self):
        with patch.object(Path, "mkdir", side_effect=PermissionError), patch("builtins.print") as out:
            app._rotation_log(Path("."), ("a","Alice",0,"Done",0))
            out.assert_called_once()

    def test_rollover_and_paging(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            app._rotation_log(root, ("a", "Alice", 10, "Verified +10", 0))
            with (root / "garden-activity.jsonl").open("a") as stream:
                stream.write(" " * (1024 * 1024))
            for _ in range(15):
                app._rotation_log(root, ("a", "Alice", 20, "Cooldown", 0))
            with patch.object(app, "clear"), patch("builtins.input", side_effect=["n", ""]), patch("builtins.print") as out:
                app._rotation_history(root, [{"package":"a"}])
            self.assertIn("Verified +10", str(out.call_args_list[-1]))
