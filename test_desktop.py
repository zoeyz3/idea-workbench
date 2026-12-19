import argparse
import json
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import accounts
import cli
import secrets_local
from appkit import Problem
from desktop import engine,store
from research import workspace
from storage import db


class DesktopBridge(unittest.TestCase):
    def setUp(self):
        root=Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(accounts,"ROOT",root))
        self.enterContext(patch.object(db,"DATA",root))
        self.enterContext(patch.object(secrets_local,"SERVICE",accounts.SERVICE))
        self.enterContext(patch.object(secrets_local,"key",return_value=""))
        self.send("boot")

    def send(self,op,**args):
        return engine.dispatch(op,dict(account="default",**args))

    def test_both_directions(self):
        draft=workspace.new_draft("三个物件")
        first=self.send("snapshot")["projects"][0]
        first["board"][0]["text"]="手里只有旧照片"
        first["text"]="先写开头"
        first["seeds"]=[dict(url="https://www.youtube.com/watch?v=123",text="a real memory",platform="youtube")]
        self.send("save",projects=[first],ui={"active":draft["id"]})
        result=cli.run(cli.parser().parse_args(["show",draft["id"],"--sources"]))
        self.assertEqual(len(result["sources"]),1)
        self.assertIn("先写开头",cli.display(result))
        cli.run(cli.parser().parse_args(["edit",draft["id"],"--section","hypotheses","--text","写封回信","--version","2"]))
        loaded=self.send("boot")
        self.assertEqual(loaded["ui"]["active"],draft["id"])
        self.assertEqual(loaded["projects"][0]["board"][3]["text"],"写封回信")
        self.assertEqual(loaded["projects"][0]["rev"],3)
        with self.assertRaises(Problem):
            self.send("save",projects=[first],ui={})
        self.assertEqual(store.get("ui")["active"],draft["id"])

    def test_stale_agent(self):
        r=workspace.new_draft("回家")
        def concurrent(*args):
            store.change(r,note="桌面更新")
        with patch.object(workspace,"enrich",side_effect=concurrent):
            with self.assertRaises(Problem):
                workspace.update({"id":r["id"],"op":"initial","v":1})
        self.assertEqual(store.project(db.record(r["id"]))["text"],"桌面更新")

    def test_account_isolation(self):
        workspace.new_draft("原始账号")
        accounts.add("other","deepseek","deepseek-chat")
        self.assertTrue(self.send("tick")["switched"])
        with self.assertRaises(Problem):
            self.send("save",projects=[],ui={"active":"test"})
        self.assertFalse(engine.dispatch("boot",{})["projects"])
        accounts.activate("default",remember=True)
        self.assertEqual(self.send("boot")["projects"][0]["title"],"原始账号")

    def test_collect_and_open(self):
        accounts.set_mode("default","api")
        rows=[dict(platform="youtube",url="https://www.youtube.com/watch?v=1234",
                   caption="内容",title="原文",postedAt=None,total=None,views=100,likes=10)]
        with patch("providers.collector.collect",return_value={"groups":[{"items":rows}]}):
            rid=self.send("collect",body={"q":"话题"},archive=True)["rid"]
        self.assertEqual(len(self.send("get",id=rid)["sources"]),1)
        store.select_record(rid)
        self.assertEqual(self.send("tick")["open"],rid)
        self.assertIsNone(self.send("tick")["open"])

    def test_api_form_retains_keys_when_switching_back_and_forth(self):
        from test_cli import Vault
        vault=Vault()
        with patch.object(secrets_local,"Keyring",return_value=vault):
            self.send("configure",mode="api",name="default",model="demo-1",
                      monidKey="PRIVATE_source",modelKey="PRIVATE_model")
            self.assertEqual(self.send("boot")["profile"]["mode"],"api")
            self.send("configure",mode="agent",name="default")
            self.assertEqual(self.send("boot")["profile"]["mode"],"agent")
            with self.assertRaises(Problem):
                self.send("settings")
            self.send("configure",mode="api",name="default",model="demo-2",monidKey="",modelKey="")
            self.assertEqual(vault.get_password(accounts.SERVICE,"monid"),"PRIVATE_source")
            self.assertEqual(vault.get_password(accounts.SERVICE,"model"),"PRIVATE_model")
            self.assertNotIn("PRIVATE_",json.dumps(self.send("profile")))
            self.assertNotIn("PRIVATE_",(db.DATA/"model.json").read_text())


if __name__=="__main__":
    unittest.main()
