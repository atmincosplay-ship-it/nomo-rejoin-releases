import io
from unittest import TestCase
from unittest.mock import patch
import nomo_rejoin_dev as app


class AccountConflicts(TestCase):
    def setUp(self):
        self.tabs = [{"package": "free.nokaO", "user_name": "PlayerOne"},
                     {"package": "premium.nokaA", "user_name": " playerONE "}]
        self.out = self.enterContext(patch("sys.stdout", new_callable=io.StringIO))

    def test_exact_packages(self):
        groups = app._account_conflicts(self.tabs + self.tabs)
        self.assertEqual(groups, {("name", "playerone"): ["free.nokaO", "premium.nokaA"]})
        self.assertFalse(app._account_conflicts([self.tabs[0]] * 2))

    def test_id_aliases_and_placeholders(self):
        for name in ("Imported", "unknown", "-", "", "none"):
            self.assertFalse(app._account_conflicts([dict(t, user_name=name) for t in self.tabs]))
        self.assertIn(("ID", "42"), app._account_conflicts([
            dict(self.tabs[0], user_id=42), dict(self.tabs[1], user_name="other", roblox_user_id="42")]))

    def test_picker_and_dashboard(self):
        for fields in (["Package","Configured","Username"], ["Pkg","User"], ["Account"]):
            rows = []
            for tab in self.tabs:
                values = {"Package": tab["package"], "Pkg": tab["package"], "Username": "Imported"}
                rows.append([(values.get(key, tab["user_name"]), app.WHITE) for key in fields])
            with patch.object(app, "pad", wraps=app.pad) as pad:
                app.draw_table(fields, rows, [12]*len(fields), {}, identities=self.tabs)
                self.assertEqual(sum(c.args[2]==app.RED for c in pad.call_args_list), 2*len(fields))
            self.assertIn("free.nokaO, premium.nokaA", self.out.getvalue())

    def test_enabled_and_selected(self):
        cfg = {"tabs":[self.tabs[0],dict(self.tabs[1],enabled=False)]}
        self.assertTrue(app._check_accounts(app._role_accounts(cfg,"market")))
        with patch("builtins.input", return_value="") as ask:
            self.assertFalse(app._check_accounts(self.tabs,automatic=True))
            ask.assert_not_called()
            self.assertFalse(app._check_accounts(app._role_accounts(cfg,"market",[t["package"] for t in self.tabs])))
            ask.assert_called_once()
        with patch("builtins.input",return_value="y"):
            self.assertTrue(app._check_accounts(self.tabs))

    def test_modes(self):
        with patch.object(app,"load_hatcher_config",return_value={}), patch.object(
                app,"load_booster_config",return_value={}), patch.object(
                app,"hatcher_profiles",return_value=[dict(package="a",hatcher_name="SharedName")]), patch.object(
                app,"booster_profiles",return_value=[dict(package="b",booster_name="sharedname")]):
            self.assertTrue(app._account_conflicts(app._role_accounts({},"booster")))

    def test_ambiguous_bulk_selection(self):
        entries=[dict(package=t["package"],username=t["user_name"]) for t in self.tabs]
        with patch.object(app,"cookie_import_mode_entries",return_value=entries), patch.object(
                app,"clear"), patch.object(app,"banner"), patch.object(app,"drain_stdin"), patch.object(
                app,"pause"), patch("builtins.input",side_effect=["2","0"]):
            app._import_cookie_menu_impl({},"market")
        self.assertIn("Bulk import paused",self.out.getvalue())
