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
        self.fresh.return_value = self.item
        self.permissions.return_value = ({"joinCode":"known"},"")
        self.assertEqual(self.setup_link()["link_code"],"known")
        self.generate.assert_not_called()

    def test_access_only_is_not_generation_success(self):
        self.generate.return_value = (self.item, "")
        self.assertFalse(app._invite_found(self.setup_link()))
        self.assertFalse(app._dashboard_experience_url({"server_link":"roblox://placeId=33&accessCode=app"}))
