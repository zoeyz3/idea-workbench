"""Run in a temporary home with an in-memory keychain and fake HTTP responses."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

import accounts
import cli
import secrets_local
from models import writer
from providers import monid
from storage import db


class Vault:
    def __init__(self):
        self.data = {}

    def present(self, kind):
        return bool(self.data.get((secrets_local.SERVICE,kind)))

    def get_password(self, service, kind):
        return self.data.get((service, kind))

    def set_password(self, service, kind, value):
        self.data[service,kind] = value

    def delete_password(self, service, kind):
        del self.data[service,kind]


class Commands(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(accounts, "ROOT", self.root))
        self.enterContext(patch.object(db,"DATA", self.root))
        self.enterContext(patch.object(secrets_local,"SERVICE",accounts.SERVICE))
        self.vault = Vault()
        self.enterContext(patch.object(secrets_local,"Keyring",return_value=self.vault))
        self.api = self.enterContext(patch.object(monid,"request_json",side_effect=self.fake_monid))
        self.model = self.enterContext(patch.object(writer,"request_json",side_effect=self.fake_model))
        self.queries = []

    def cmd(self, *args, fail=False):
        out,err = io.StringIO(),io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code=cli.main(["--json", *args])
        self.assertEqual(code, int(fail), err.getvalue())
        self.assertNotIn("PRIVATE_",out.getvalue()+err.getvalue())
        return json.loads(err.getvalue() if fail else out.getvalue())

    def set_key(self,kind,value):
        self.cmd("account","mode","api")
        with patch("sys.stdin",io.StringIO(value+"\n")):
            self.cmd("account","key",kind,"--stdin")

    def fake_model(self,host,path,token,body):
        self.assertEqual(path,"/chat/completions")
        self.assertEqual(token,self.vault.get_password(secrets_local.SERVICE,"model"))
        source=json.loads(body["messages"][1]["content"])
        if isinstance(source,str):
            data={"query":"games","answer":"测试回答"}
        elif "原帖" in source:
            data={"keep":["P1"],"comments":["P1"]}
        else:
            ref=source["资料"][0]["id"]
            row={"text":"有出处的判断","refs":[ref,"bad-ref"]}
            data={"rows":[row],"sections":{"pain":[row]},"cards":[dict(row,pitch="拍一个短片")]}
        return {"choices":[{"message":{"content":json.dumps(data)}}]}

    def fake_monid(self,host,path,token,body):
        self.assertEqual(host,"https://api.monid.ai")
        self.assertEqual(token,"PRIVATE_source")
        if path=="/v1/inspect":
            return {"price":{"type":"PER_CALL","amount":{"value":0}},
                    "inputSchema":{"properties":{"query":{},"video":{},"limit":{}}}}
        self.assertEqual(path,"/v1/run")
        self.assertEqual(body["maxCost"],0)
        _,_,p,action=body["endpoint"].split("/")
        if action=="search":
            self.queries.append(body["input"]["body"]["query"])
            row={"url":f"https://www.{p}.com/123","id":"123","title":"Old camera for games", "comments":50}
        else:
            row={"id":"c","text":"Looking for this accessory"}
        return {"status":"COMPLETED","output":[row]}

    def test_profiles(self):
        self.cmd("account","add","mine")
        self.set_key("model","PRIVATE_first")
        self.cmd("account","add","other","--provider","openai","--model","example")
        self.cmd("account","mode","api")
        self.assertFalse(self.cmd("account","status","--check-keys")["keys"]["model"])
        self.set_key("model","PRIVATE_second")
        self.cmd("account","model","new-model")
        self.assertEqual(self.cmd("ask","hello")["answer"],"测试回答")
        self.assertEqual(self.model.call_args.args[0],"https://api.openai.com/v1")
        self.assertEqual(self.model.call_args.args[3]["model"],"new-model")
        self.cmd("--account","mine","ask","hello")
        self.assertEqual(self.model.call_args.args[2],"PRIVATE_first")
        self.assertEqual(self.cmd("account","list")["active"],"other")
        self.cmd("account","forget","model","--yes")
        self.cmd("ask","hello",fail=True)
        self.cmd("account","use","mine")
        self.assertTrue(self.cmd("account","status","--check-keys")["keys"]["model"])
        for file in self.root.rglob("*"):
            if file.is_file():
                self.assertNotIn(b"PRIVATE_",file.read_bytes())

    def test_modes_do_not_share_or_clear_keys(self):
        self.set_key("model","PRIVATE_first")
        with patch.object(secrets_local,"Keyring",side_effect=AssertionError("unexpected Keychain access")):
            self.assertNotIn("keys",self.cmd("account","status"))
            self.cmd("account","mode","agent")
            self.assertEqual(self.cmd("account","status")["mode"],"agent")
            self.assertEqual(self.cmd("agent")["mode"],"agent")
            for args in (["ask","hello"],["search","--raw"],["search","猫"],["deepen","id","pain","问题","--local"],
                         ["research","id"],["analyze","id"],["account","status","--check-keys"],
                         ["account","key","model"],["account","forget","model","--yes"]):
                self.assertIn("Agent",self.cmd(*args,fail=True)["error"])
            self.cmd("account","add","second")
            self.assertEqual(self.cmd("account","mode","api")["mode"],"api")
            self.assertEqual(self.cmd("--account","default","account","status")["mode"],"agent")
            self.cmd("account","use","default")
            self.cmd("account","mode","api")
        self.model.assert_not_called()
        self.api.assert_not_called()
        self.assertTrue(self.cmd("account","status","--check-keys")["keys"]["model"])

    def test_agent_import_links_and_drafts(self):
        src={"url":"https://www.youtube.com/watch?v=123","quote":"原文"}
        card={"text":"观察","pitch":"创作想法","sources":[src]}
        data={"title":"话题","cards":[card]}
        with patch("sys.stdin",io.StringIO(json.dumps(data))):
            rec=self.cmd("agent","import")
        result=self.cmd("show",rec["id"],"--sources")
        ref=result["data"]["cards"][0]["refs"][0]
        self.assertEqual(result["sources"][ref]["quote"],src["quote"])
        draft=self.cmd("board","创作","--from",rec["id"])
        self.assertIn(ref,draft["data"]["evidence"])
        for bad in (None,[],[dict(src,url="https://youtube.com.example.org/a")],[dict(src,quote="")]):
            data["cards"]=[card,dict(card,sources=bad)]
            with patch("sys.stdin",io.StringIO(json.dumps(data))):
                self.cmd("agent","import",fail=True)
        self.assertEqual(len(self.cmd("list")),2)
        self.api.assert_not_called()
        self.model.assert_not_called()

    def test_demo_and_scoped_followup(self):
        rec=self.cmd("demo","--save")
        self.assertEqual(len(rec["data"]["cards"]),9)
        board=self.cmd("board","配件","--from",rec["id"][:10],"--card","1")
        self.assertEqual(len(board["data"]["versions"][0]["sections"]),4)
        self.model.assert_not_called()
        self.set_key("model","PRIVATE_first")
        r=self.cmd("deepen",board["id"],"counter","找反例","--local")
        v=r["data"]["versions"]
        self.assertEqual(v[-1]["changed"],["counter"])
        self.assertEqual(len(v[-1]["sections"]["counter"][0]["refs"]),1)
        old=self.cmd("show",board["id"],"--version","1","--sources")
        self.assertEqual(len(old["sources"]),3)
        self.assertEqual(len(old["data"]["versions"]),1)
        self.cmd("account","add","empty")
        self.assertEqual(self.cmd("list"),[])
        self.cmd("show",rec["id"],fail=True)
        self.api.assert_not_called()

    def test_raw_then_analysis_and_research(self):
        self.set_key("monid","PRIVATE_source")
        self.set_key("model","PRIVATE_first")
        raw=self.cmd("search","老相机","--raw")
        self.assertEqual(self.queries,["老相机"]*3)
        self.model.assert_not_called()
        count=self.api.call_count
        result=self.cmd("analyze",raw["id"])
        self.assertEqual(self.api.call_count,count)
        self.assertEqual(len(result["data"]["cards"]),1)
        signal=self.cmd("search","游戏")
        self.assertFalse(signal["data"]["raw_only"])
        b=self.cmd("board","做游戏","--from",signal["id"])
        r=self.cmd("research",b["id"])
        self.assertEqual(len(r["data"]["versions"][-1]["sections"]),4)
        r=self.cmd("deepen",b["id"],"alternatives","替代方案")
        self.assertEqual(r["data"]["versions"][-1]["changed"],["alternatives"])
        self.cmd("research",b["id"],fail=True)

    def test_safety(self):
        self.cmd("account","add","../escape",fail=True)
        self.cmd("account","add","default",fail=True)
        self.cmd("account","add","test","--model","",fail=False)
        self.cmd("account","model","bad model",fail=True)
        self.set_key("model","PRIVATE_secret")
        (db.DATA/"model.json").write_text('{"base":"https://example.org","name":"test"}')
        self.cmd("ask","hello",fail=True)
        self.model.assert_not_called()

    def test_monid_with_agent_preserves_batch_evidence(self):
        self.set_key("model","PRIVATE_first")
        self.set_key("monid","PRIVATE_source")
        self.cmd("account","mode","agent","--source","monid")
        self.assertEqual(self.cmd("agent")["source"],"monid")
        with patch.object(secrets_local,"key",wraps=secrets_local.key) as read:
            self.assertEqual(self.cmd("account","status","--check-keys")["keys"],{"monid":True})
            raw=self.cmd("search","--raw","--","手机配件")
            self.assertTrue(self.cmd("search","手工相机")["data"]["raw_only"])
            for args in (["ask","不要联网"],["analyze",raw["id"]],["research","draft"],["account","model","test"]):
                self.cmd(*args,fail=True)
            self.assertTrue(all(call.args==("monid",) for call in read.call_args_list))
        self.model.assert_not_called()
        ref=next(iter(raw["sources"]))
        card={"text":"观察","pitch":"产品切入点","refs":[ref]}
        data={"title":"新方向","cards":[card]}
        def ingest(bad):
            with patch("sys.stdin",io.StringIO(json.dumps(data))):
                return self.cmd("agent","import","--from",raw["id"],fail=bad)
        group=ingest(False)
        self.assertEqual(self.cmd("show",group["id"],"--sources")["sources"],{ref:raw["sources"][ref]})
        self.assertEqual(group["data"]["source"],raw["id"])
        card["refs"]=["not-in-batch"]
        ingest(True)
        self.assertEqual(len(self.cmd("list")),3)
        self.model.assert_not_called()

    def test_external_search_and_model_only(self):
        self.set_key("model","PRIVATE_first")
        self.cmd("account","mode","api","--source","agent")
        self.assertEqual(self.cmd("account","status","--check-keys")["keys"],{"model":True})
        self.cmd("search","--raw","test",fail=True)
        self.cmd("account","forget","monid","--yes",fail=True)
        src={"url":"https://www.youtube.com/watch?v=123","quote":"raw material"}
        with patch("sys.stdin",io.StringIO(json.dumps({"title":"test","sources":[src]}))):
            raw=self.cmd("agent","import","--raw")
        self.model.assert_not_called()
        analyzed=self.cmd("analyze",raw["id"])
        self.assertEqual(len(analyzed["data"]["cards"]),1)
        draft=self.cmd("board","test","--from",analyzed["id"])
        self.cmd("research",draft["id"],fail=True)
        self.cmd("research",draft["id"],"--local")
        self.cmd("deepen",draft["id"],"pain","test",fail=True)
        self.api.assert_not_called()

    def test_existing_run(self):
        db.init()
        db.write_run({"id":"abcdef","state":"running"})
        self.cmd("list")
        self.assertEqual(db.runs()[0]["state"],"running")


if __name__=="__main__":
    unittest.main()
