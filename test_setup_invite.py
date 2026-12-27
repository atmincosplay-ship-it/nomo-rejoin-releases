import unittest
from unittest.mock import patch
import nomo_rejoin_dev as app


class InviteSetup(unittest.TestCase):
    def setUp(self):
        self.item = dict(id="11", owner_id="22", root_place_id="33", access_code="app")
        self.fresh = self.enterContext(patch.object(app,"fetch_private_server_metadata",
            return_value=dict(self.item,raw={"permissions":{"linkCode":None}})))
        self.generate = self.enterContext(patch.object(app,"refresh_private_server_join_code",
            return_value=({"link_code":"new"},"")))
        self.permissions = self.enterContext(patch.object(app,"fetch_private_server_permissions_raw",
            return_value=({}, "unknown")))

    def setup_link(self,saved=None):
        return app._setup_owned_invite("test",self.item,saved,"22","33")[0]

    def test_generate_once(self):
        result = self.setup_link()
        self.assertEqual(result["link_code"],"new")
        self.assertEqual(result["access_code"],"app")
        self.assertEqual(self.setup_link(result)["link_code"],"new")
        self.generate.assert_called_once()
        self.assertEqual(app._dashboard_experience_url(dict(server_link="roblox://placeId=33&accessCode=app",
            private_server_link_code="new")),"https://www.roblox.com/games/33?privateServerLinkCode=new")

    def test_unknown_or_mismatch(self):
        for fresh in (None,self.item,dict(self.item,owner_id="999"),dict(self.item,root_place_id="999")):
            self.fresh.return_value = fresh
            self.setup_link()
        self.generate.assert_not_called()

    def test_existing_share(self):
        url="https://www.roblox.com/share?code=abc&type=Server"
        self.fresh.return_value = dict(self.item,browser_link=url)
        self.assertEqual(self.setup_link()["browser_link"],url)
        self.generate.assert_not_called()

    def test_permissions(self):
        self.fresh.return_value = dict(self.item, raw={"permissions":{"joinCode":"known"}})
        self.assertEqual(self.setup_link()["link_code"],"known")
        self.generate.assert_not_called()

    def test_access_only_is_not_generation_success(self):
        self.generate.return_value = (self.item, "")
        self.assertFalse(app._invite_found(self.setup_link()))
        self.assertFalse(app._dashboard_experience_url({"server_link":"roblox://placeId=33&accessCode=app"}))

    def test_owned_list_without_owner_and_blank_link(self):
        server = dict(id=11, accessCode="app", rootPlaceId=33, link=None)
        with patch.object(app, "_roblox_json_request", return_value=({"data":[server]}, "", {})):
            self.item = app.fetch_owned_private_servers("test", "33", "44", "22")[0][0]
        self.fresh.return_value = app._normalize_private_server_item(server)
        self.assertEqual(self.setup_link()["link_code"], "new")
        self.generate.assert_called_once()

    def test_place_list_or_saved_owner_is_insufficient(self):
        server = dict(id=11, accessCode="app", rootPlaceId=33, link="")
        replies = [(None,"failed",{}), (None,"failed",{}), ({"data":[server]},"",{})]
        with patch.object(app, "_roblox_json_request", side_effect=replies):
            self.item = app.fetch_owned_private_servers("test","33","44","22")[0][0]
        self.fresh.return_value = app._normalize_private_server_item(server)
        self.setup_link(dict(id="11",owner_id="22"))
        self.generate.assert_not_called()

    def test_owned_list_conflicting_metadata(self):
        self.item.update(owned_list_uid="22")
        self.fresh.return_value = dict(self.item,owner_id="99",raw={"link":None})
        self.setup_link()
        self.generate.assert_not_called()


class RobloxServerContract(unittest.TestCase):
    def test_invite_patch_targets_server(self):
        result = {"id":11,"joinCode":"1234","link":"https://www.roblox.com/share?code=abc&type=Server"}
        with patch.object(app,"get_xsrf_token",return_value="mock"), patch.object(
                app,"_roblox_json_request",return_value=(result,"",{})) as request:
            item, err = app.refresh_private_server_join_code("mock",11)
        request.assert_called_once()
        self.assertEqual(request.call_args.args[0],"https://games.roblox.com/v1/vip-servers/11")
        self.assertEqual(request.call_args.kwargs["method"],"PATCH")
        self.assertEqual(request.call_args.kwargs["payload"],{"newJoinCode":True})
        self.assertFalse(err)
        self.assertEqual(item["link_code"],"1234")
        self.assertEqual(item["browser_link"],result["link"])

    def test_members_are_not_server_or_group_ids(self):
        result = {"id":11,"permissions":{"users":[{"id":22}],"groups":[{"id":33}]}}
        with patch.object(app,"_roblox_json_request",return_value=(result,"",{})) as request:
            members, _, available = app.private_server_users_membership("mock",11,[11,22,33])
        self.assertTrue(available)
        self.assertEqual(members,{"22"})
        request.assert_called_once()
        self.assertEqual(request.call_args.args[0],"https://games.roblox.com/v1/vip-servers/11")

    def test_no_member_list_is_unknown(self):
        with patch.object(app,"_roblox_json_request",return_value=({"id":11},"",{})):
            self.assertFalse(app.private_server_users_membership("mock",11,[11])[2])
