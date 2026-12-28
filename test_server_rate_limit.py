import io
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import nomo_rejoin_dev as app


class ServerLimit(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("builtins.print"))
        self.enterContext(patch("builtins.input", side_effect=AssertionError("unexpected paid prompt")))
        def stub(name, value):
            return self.enterContext(patch.object(app, name, return_value=value))
        stub("get_universe_id_from_place", "1")
        stub("get_universe_game_info", ({}, ""))
        stub("get_private_server_product_info", (True, 100, {}, ""))
        stub("load_hatcher_config", {})
        stub("load_cookie_cache", {})
        stub("get_xsrf_token", "test")
        stub("set_private_server_friends_allowed", (True, "", {}))
        self.saved = stub("save_hatcher_config", None)
        self.preflight = stub("private_server_cookie_preflight", ("test", "Player", "123", "", ""))
        self.wait = stub("_server_wait", True)
        self.http = self.enterContext(patch.object(app.urllib.request, "urlopen"))

    def run_batch(self, packages):
        return app.auto_fetch_private_servers({}, packages, False, automatic=True, sync_market_access=False)

    @staticmethod
    def limit():
        return HTTPError("https://example.invalid",429,"slow down",
                         {"rEtRy-AfTeR":"45","x-csrf-token":"changed"},io.BytesIO())

    def test_delays(self):
        with patch.object(app.time, "time", return_value=10.25):
            self.assertEqual(app._server_delay("Thu, 01 Jan 1970 00:01:00 GMT",0),50)
        self.assertEqual([app._server_delay("bad",i) for i in range(3)], [900,1800,3600])
        self.assertEqual(app._server_delay("7200",0),7200)

    def test_create_wait_then_recheck(self):
        self.http.side_effect = self.limit()
        def lookup(*args, **kwargs):
            if app._server_attempt.get()["retry"]:
                return [{"id":"2","owner_id":"123","link_code":"abc"}], ""
            return [], ""
        with patch.object(app,"fetch_owned_private_servers",side_effect=lookup):
            result = self.run_batch(["A"])
        self.wait.assert_called_once_with("A",45)
        self.assertEqual(self.http.call_count,1)
        self.assertEqual(self.preflight.call_count,2)
        self.assertIn("FOUND",result["results"][0][1])
        self.assertIsNone(app._server_attempt.get())

    def test_stop_and_limit(self):
        self.http.side_effect=lambda *a, **kw: (_ for _ in ()).throw(self.limit())
        result=self.run_batch(["A","B"])
        self.assertEqual(result["stopped"],"A")
        self.assertEqual(self.wait.call_count,3)
        self.assertEqual(self.http.call_count,4)
        self.wait.return_value=False
        self.assertEqual(self.run_batch(["C","D"])["stopped"],"C")
        self.assertEqual(self.http.call_count,5)

    def test_one_pass_and_checkpoint(self):
        seen=[]
        def visit(pkg, attempt):
            seen.append(pkg)
            if pkg=="B" and not attempt["retry"]:
                raise app._ServerRateLimit({})
        app._server_batch(["A","B","C"],visit,lambda:seen.append("save"))
        self.assertEqual(seen,["A","B","save","B","C"])

    def test_inconclusive_recheck(self):
        self.http.side_effect=self.limit()
        with patch.object(app,"fetch_owned_private_servers",return_value=([], "unavailable")):
            result=self.run_batch(["A"])
        self.assertEqual(result["results"],[("A","OWNERSHIP UNVERIFIED")])
        self.assertEqual(self.http.call_count,1)

    def test_no_second_post_after_successful_create(self):
        class Response(io.BytesIO):
            headers = {}
        requests = []
        def respond(req, **kwargs):
            requests.append(req.get_method())
            if req.get_method() == "POST":
                return Response(b'{"id":1234}')
            if req.full_url.endswith("/1234"):
                raise self.limit()
            return Response(b'{"data":[]}')
        self.http.side_effect=respond
        result=self.run_batch(["A"])
        self.assertEqual(requests.count("POST"),1)
        self.assertEqual(result["results"],[("A","CREATED • LINK PENDING")])

    def test_identity_switch_cancels_retry(self):
        self.http.side_effect=self.limit()
        self.preflight.side_effect=[("test","A","123","",""),("test","B","456","","")]
        self.assertEqual(self.run_batch(["A"])["results"], [("A","ACCOUNT CHANGED")])
        self.assertEqual(self.http.call_count,1)
