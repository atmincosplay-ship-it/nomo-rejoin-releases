from unittest import TestCase
from unittest.mock import patch
import nomo_rejoin_dev as app


class AscensionSetup(TestCase):
    def stub(self, name, value):
        return self.enterContext(patch.object(app, name, return_value=value))

    def setUp(self):
        self.tabs = {f"pkg{i}": dict(package=f"pkg{i}", user_name=f"User{i}", user_id=str(i))
                     for i in range(1, 16)}
        self.rows = [dict(pkg=p, username=t["user_name"], uid=t["user_id"],
                          identity_source="live_cookie_api") for p, t in self.tabs.items()]
        self.manifest = dict(parsed={"file1_hatching.json": {}}, hatching=set(), market={"2"})
        self.stub("load_hatcher_config", {})
        self.stub("_hatcher_registry_cfg", dict(cloudflare_secret="example", cloudflare_worker_url="https://example.org"))
        self.stub("_pull_exo_config", (42, self.manifest))
        self.stub("_resolve_exo_group_identities", (self.rows, []))
        self.stub("_load_exo_uid_groups", dict(hatching={"50"}, market={"2", "99"}))
        self.save = self.stub("_save_exo_uid_groups", {})
        self.preview = self.stub("_exo_preflight_existing_file1", (True, [], []))
        self.confirm = self.stub("_setup_yes_no", True)
        self.stop = self.stub("_exo_stop_selected_for_offline_install", (True, "", []))
        self.install = self.stub("install_exotic_master_plan", (True, "", []))
        self.hold = self.stub("_exo_hold_stopped_with_respawn_guard", (True, "", []))
        self.stub("_verify_exotic_install_plan", [(r, True, "") for r in self.rows])
        self.stub("_dashboard_metadata", True)

    def run_install(self):
        return app._ascension_install({}, list(self.tabs), self.tabs)

    def test_fifteen_hatching_preserves_other_roles(self):
        self.assertTrue(self.run_install())
        plan = self.install.call_args.args[1]
        self.assertEqual(len(plan), 15)
        self.assertEqual({r["file1_name"] for r in plan}, {"file1_hatching.json"})
        groups = self.save.call_args.args[0]
        self.assertEqual(groups["market"], {"99"})
        self.assertEqual(groups["hatching"], {"50"} | {r["uid"] for r in self.rows})

    def test_missing_file_blocks_without_prompt(self):
        self.preview.return_value = False, ["missing"], []
        self.assertFalse(self.run_install())
        self.confirm.assert_not_called()
        self.stop.assert_not_called()
        self.save.assert_not_called()

    def test_exclusions_and_mismatch(self):
        self.manifest["excluded"] = {"2"}
        self.assertFalse(self.run_install())
        self.manifest["excluded"].clear()
        self.rows[0]["uid"] = "3"
        self.assertFalse(self.run_install())
        self.stop.assert_not_called()

    def test_unstable_stops(self):
        self.hold.return_value = False, "", []
        self.assertFalse(self.run_install())
        self.save.assert_not_called()

    def test_readiness_requires_all_counters_and_private_route(self):
        self.stub("garden_tracker_tabs", list(self.tabs.values()))
        self.stub("hatcher_profiles", [])
        self.stub("_ascension_sync_key", True)
        routes = self.stub("_rotation_route", None)
        counters = [(p, True, "") for p in self.tabs]
        self.assertFalse(app._ascension_finish({}, list(self.tabs), counters, True))
        routes.side_effect = lambda t, *_: "link" if t["package"] == "pkg1" else None
        self.assertFalse(app._ascension_finish({}, list(self.tabs), counters[:-1], True))
        self.assertTrue(app._ascension_finish({}, list(self.tabs), counters, True))

    def test_key_read_requires_every_workspace(self):
        self.stub("now", 100)
        self.stub("exotic_key_manager_tick", "reader_started")
        state = self.stub("load_exotic_key_state", dict(key="FREE_example", last_cloud_ok_at=100))
        self.stub("_executor_workspace_root_for_tab", "/mock")
        read = self.stub("load_json", {"token": "FREE_example"})
        self.assertTrue(app._ascension_sync_key({}, self.tabs))
        read.side_effect = [{}] + [{"token": "FREE_example"}] * 14
        self.assertFalse(app._ascension_sync_key({}, self.tabs))
        state.return_value["writer_cloud_verify_status"] = "conflict"
        self.assertFalse(app._ascension_sync_key({"exotic_key_writer_enabled": True}, self.tabs))

    def test_menu_five_cancel_before_any_setup(self):
        self.stub("load_config", {})
        self.stub("clear", None)
        self.stub("banner", None)
        self.confirm.return_value = False
        self.stub("read_menu_choice", "5")
        self.stub("sync_installed_packages_into_config", [])
        self.stub("choose_packages_common", list(self.tabs))
        lock = self.stub("lock_setup_selected_packages", None)
        app.new_redfinger_setup_wizard({})
        self.confirm.assert_called_once()
        self.assertTrue(self.confirm.call_args.kwargs["default"])
        lock.assert_not_called()

    def test_wizard_selection_through_local_setup(self):
        self.stub("_setup_secret", "test-secret")
        self.stub("cloudflare_request", ({"accounts": []}, None))
        selected = list(self.tabs)
        cfg = dict(tabs=list(self.tabs.values()))
        for name in ("clear", "banner", "pause", "save_config", "save_hatcher_config",
                     "sync_hatcher_profiles_with_tabs", "sync_booster_profiles_with_tabs",
                     "refresh_usernames_for_packages", "_prepare_arceus_per_clone_storage",
                     "run_startup_cache_cleanup", "_print_setup_legacy_autoexec_cleanup",
                     "_print_autoexec_full_paths", "save_booster_config"):
            self.stub(name, None)
        self.stub("load_config", cfg)
        self.stub("load_booster_config", {})
        self.stub("read_menu_choice", "5")
        self.stub("sync_installed_packages_into_config", [])
        self.stub("choose_packages_common", selected)
        self.stub("lock_setup_selected_packages", (cfg, dict(ok=True, enabled=selected)))
        self.stub("lock_setup_selected_mode", (cfg, True))
        self.stub("_setup_choose_executor_storage", "arceus_clone")
        self.stub("auto_map_packages_to_clone_workspaces", [])
        self.stub("_setup_cleanup_legacy_autoexec_for_packages", [])
        self.stub("autoexec_tabs", cfg["tabs"])
        counters = [(p, True, "") for p in selected]
        self.stub("_setup_install_counter_for_packages", counters)
        server = self.stub("run_private_server_fetch_shared", dict(ok=True, hcfg={}))
        layout = self.stub("_apply_auto_layout_from_setup", {})
        asc_layout = self.stub("_ascension_layout", [])
        loader = self.stub("_setup_install_market_loader_for_packages", counters)
        self.stub("active_rejoin_mode", "rejoin_only")
        self.stub("active_mode_label", "LOCAL")
        finish = self.stub("_ascension_finish", True)
        app.new_redfinger_setup_wizard(cfg)
        self.confirm.assert_called_once()
        layout.assert_not_called()
        asc_layout.assert_called_once_with(cfg, selected)
        loader.assert_called_once_with(cfg, selected, "1")
        self.assertEqual(cfg["cloudflare_secret"], "test-secret")
        self.assertFalse(cfg["jsonbin_hatchers_enabled"])
        self.assertEqual(server.call_args.kwargs["place_id_override"], "126884695634066")
        self.assertFalse(server.call_args.kwargs["sync_market_access"])
        finish.assert_called_once_with(cfg, selected, counters, True)

    def test_damaged_file_skips_only_affected_uid(self):
        def preview(plan, *, cloud):
            self.assertTrue(cloud)
            return False, ["pkg2 damaged"], [(item, None, {}) for item in plan if item["uid"] != "2"]
        self.preview.side_effect = preview
        app._verify_exotic_install_plan.side_effect = lambda _, plan: [(item, True, "") for item in plan]
        self.assertFalse(self.run_install())
        self.assertEqual(len(self.install.call_args.args[1]), 14)
        self.assertNotIn("pkg2", [item["pkg"] for item in self.stop.call_args.args[1]])
        self.assertEqual(self.save.call_args.args[0]["market"], {"2", "99"})

class AscensionDisplay(TestCase):
    def test_all_share_left_slot(self):
        with patch.object(app, "_screen_size", return_value=(1280,720)), patch.object(
                app, "_set_app_cloner_bounds", return_value=(True, "ok")) as bounds, patch.object(
                app, "_set_termux_float_bounds") as termux:
            packages = [f"clone{i}" for i in range(15)]
            app._ascension_layout({}, packages)
            self.assertEqual([c.args[0] for c in bounds.call_args_list], packages)
            self.assertEqual(len({tuple(c.args[1]) for c in bounds.call_args_list}), 1)
            self.assertLess(bounds.call_args.args[1][2], 640)
            termux.assert_not_called()

    def test_current_job_only(self):
        status = dict(stage="EXOTIC_RUNTIME_FAILED", ts=101, job_id="abc")
        with patch.object(app, "exotic_status_for_username", return_value=status), patch.object(
                app, "autoexec_paths_for_tab", return_value=[]):
            tab = {"user_name":"Test"}
            self.assertEqual(app._ascension_timeout_status(tab,100,"abc"), "EXO runtime failed")
            self.assertEqual(app._ascension_timeout_status(tab,100,"other"), "EXO unverified")
            self.assertEqual(app._ascension_timeout_status(tab,102,"abc"), "EXO unverified")

    def test_bad_write(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder, patch.object(app, "autoexec_tabs",
                return_value=[{"package":"clone"}]), patch.object(app, "autoexec_paths_for_tab",
                return_value=[Path(folder)/"test.lua"]), patch.object(app, "_write_nomo_autoexec_text"):
            self.assertFalse(app._setup_install_market_loader_for_packages({},["clone"],"1")[0][1])

class RotationWindow(TestCase):
    def test_repair_only_stopped_clone(self):
        import tempfile
        import subprocess
        from pathlib import Path
        def shell(cmd, *args, **kwargs):
            run = subprocess.run(cmd, shell=True, capture_output=True, text=True)
            return run.returncode, run.stdout
        with tempfile.TemporaryDirectory() as folder:
            pref = Path(folder) / "window.xml"
            pref.write_text("\n".join(f'<int name="app_cloner_current_window_{k}" value="2" />'
                                      for k in ("left", "top", "right", "bottom")))
            with patch.object(app, "_app_cloner_pref_file", return_value=str(pref)), patch.object(
                    app, "shell_timeout", side_effect=shell), patch.object(
                    app, "package_alive_status", return_value=("ALIVE", "")) as status, patch.object(
                    app, "force_stop_package") as stop, patch.object(app, "_screen_size", return_value=(1280,720)):
                def apply():
                    return app._ascension_layout({}, ["free.nokaD"], runtime=True)[0][1]
                self.assertFalse(apply())
                status.return_value = ("DEAD", "")
                self.assertTrue(apply())
                self.assertIn('left" value="8"', pref.read_text())
                self.assertTrue(apply())
                self.assertEqual(status.call_count, 2)
                stop.assert_not_called()

class RotationChecks(TestCase):
    def test_mixed_batch(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            cfg, tabs = {}, []
            for i in range(15):
                folder = Path(tmp) / str(i)
                exo = folder / "exotichub99"
                exo.mkdir(parents=True)
                tabs.append(dict(package=f"clone{i}", user_id=str(i+1),
                                 executor_storage="custom_global", workspace_path=str(folder),
                                 autoexec_path=str(folder), _rotation_host="clone1",
                                 _rotation_link="roblox://navigation/share_links?code=test&type=Server"))
                if i:
                    (folder / app.AUTOEXEC_PET_COUNTER_FILE).write_text(app.pet_counter_autoexec_source())
                if i != 2:
                    (folder / app.AUTOEXEC_MARKET_LOADER_FILE).write_text(app.MARKET_LOADER_AUTOEXEC_TEMPLATE)
                if i != 3:
                    (exo / f"{i+1}file1.json").write_text(
                        {4: '{"fast_ascen":false}', 5: 'bad'}.get(i, '{"fast_ascen":true}'))
            tabs[-1]["_rotation_link"] = ""
            with patch("builtins.print") as output, patch.object(app, "force_stop_package") as stop:
                self.assertEqual(app._rotation_setup_check(cfg, tabs), tabs[1:-1])
                stop.assert_not_called()
            self.assertEqual(list(cfg["_rotation_tabs"]), cfg["_rotation_selected"])
            for msg in ("13/15 included • 4 with warnings", "Auto Ascend OFF", "EXO File1 invalid",
                        "EXO File1 missing", "EXO AutoExec missing", "counter missing", "private route missing"):
                self.assertIn(msg, str(output.call_args_list))
