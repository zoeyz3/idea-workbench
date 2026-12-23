import contextlib
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import accounts
import cli
import secrets_local
from appkit import Problem
from desktop import agent,engine,store
from storage import db


class AgentVerification(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(accounts,"ROOT",root))
        self.enterContext(patch.object(db,"DATA",root))
        self.enterContext(patch.object(secrets_local,"SERVICE",accounts.SERVICE))
        self.vault = self.enterContext(patch.object(secrets_local,"key",side_effect=AssertionError("unexpected key read")))
        self.send("boot")

    def send(self,op):
        return engine.dispatch(op,dict(account="default"))

    def check(self,code,fail=False):
        output = io.StringIO()
        with contextlib.redirect_stdout(output),contextlib.redirect_stderr(output):
            result = cli.main(["--account","default","--json","agent","check",code])
        self.assertEqual(result,int(fail),output.getvalue())
        return json.loads(output.getvalue())

    def test_roundtrip_and_replay(self):
        r = self.send("agent_start")
        self.assertEqual(r["state"],"waiting")
        self.assertEqual(self.check(r["code"])["ok"],True)
        self.assertEqual(self.send("agent_status")["state"],"ok")
        self.check(r["code"],True)
        self.assertEqual(db.listing(),[])
        self.vault.assert_not_called()

    def test_expired_and_new_code(self):
        first=self.send("agent_start")
        new=self.send("agent_start")
        self.check(first["code"],True)
        self.check("nonsense",True)
        self.assertEqual(self.send("agent_status")["state"],"waiting")
        with db.db() as c:
            store.put(c,agent.CHECK,dict(code=new["code"],expires="2000-01-01T00:00:00+00:00"))
        self.assertEqual(self.send("agent_status")["state"],"expired")
        self.assertIn("测试码已过期", self.check(new["code"],True)["error"])

    def test_readonly_receipt_can_retry_same_code(self):
        code = self.send("agent_start")["code"]
        connect = sqlite3.connect
        def readonly(path, **kwargs):
            return connect(path.as_uri() + "?mode=ro", uri=True, **kwargs)
        with patch.object(sqlite3, "connect", readonly):
            error = self.check(code, True)["error"]
        self.assertIn("无法写入测试回执", error)
        self.assertIn(str(db.DATA), error)
        self.assertIn("仅授权本次 agent check", error)
        self.assertEqual(self.send("agent_status")["state"], "waiting")
        self.assertTrue(self.check(code)["ok"])
        self.vault.assert_not_called()

    def test_receipt_access_errors(self):
        code = self.send("agent_start")["code"]
        with patch.object(Path, "stat", side_effect=PermissionError):
            self.assertIn("读写权限", self.check(code, True)["error"])
        with patch.object(Path, "stat", side_effect=FileNotFoundError):
            self.assertIn("请先在桌面版打开", self.check(code, True)["error"])
        for reason, denied in ((sqlite3.SQLITE_READONLY_DIRECTORY, True),
                               (sqlite3.SQLITE_CANTOPEN, True),
                               (sqlite3.SQLITE_BUSY, False),
                               (sqlite3.SQLITE_CORRUPT, False)):
            error = sqlite3.OperationalError()
            error.sqlite_errorcode = reason
            with self.subTest(reason=reason), patch.object(agent, "acknowledge", side_effect=error), \
                    patch("os.access", return_value=False):
                self.assertEqual("读写权限" in self.check(code, True)["error"], denied)

    def test_wrong_account_and_no_grant(self):
        r=self.send("agent_start")
        accounts.add("second","deepseek","deepseek-chat")
        store.init()
        with self.assertRaises(Problem):
            agent.acknowledge(r["code"],"second")
        self.assertEqual(agent.status()["state"],"missing")
        self.check(r["code"])
        self.assertEqual(accounts.current(),"second")

    def test_configuration_never_needs_keychain_to_open(self):
        self.assertEqual(self.send("profile")["mode"],"agent")
        for op in ("settings","collect","forget","search","analyze","research","deepen"):
            with self.assertRaisesRegex(Problem, "Agent"):
                self.send(op)
        engine.dispatch("configure",dict(name="default",mode="api",model="deepseek-chat"))
        self.assertEqual(self.send("boot")["profile"]["mode"],"api")
        self.vault.assert_not_called()
        self.vault.side_effect=Problem("测试拒绝")
        self.assertEqual(self.send("settings")["keyError"],"测试拒绝")
        engine.dispatch("configure",dict(name="default",mode="agent"))
        self.assertEqual(self.send("tick")["mode"],"agent")
        self.assertIn("code",self.send("agent_start"))

    def test_separate_search_analysis_and_save(self):
        def call(op,**kw):
            return engine.dispatch(op,dict(account="default",**kw))
        raw={"title":"租房","sources":[{"url":"https://www.reddit.com/r/test/comments/123/","quote":"sample"}]}
        with self.assertRaises(Problem):
            call("raw_search",q="租房")
        rid=call("paste_agent",text=json.dumps(raw))["id"]
        with patch.object(db,"init",side_effect=AssertionError("read should not initialize schema")), \
                patch.object(db,"listing",side_effect=AssertionError("read should not list other drafts")):
            rec=call("get",id=rid)
        self.assertTrue(rec["data"]["raw_only"])
        accounts.set_mode("default","agent","monid")
        with self.assertRaises(Problem):
            call("paste_agent",text=json.dumps(raw))
        with patch.object(cli,"run",return_value=rec) as run:
            self.assertEqual(call("raw_search",q="--租房")["id"],rid)
            args=run.call_args.args[0]
            self.assertEqual((args.cmd,args.raw,args.topic),("search",True,"--租房"))
        self.assertEqual(len(db.listing()),1)
        result={"title":"机会","cards":[{"text":"现象","pitch":"想法","refs":["unknown"]}]}
        with self.assertRaises(Problem):
            call("paste_agent",batch=rid,text=json.dumps(result))
        result["cards"][0]["refs"]=rec["data"]["evidence"]
        saved=call("paste_agent",batch=rid,text=json.dumps(result))
        self.assertEqual(call("get",id=saved["id"])["sources"],rec["sources"])
        self.assertEqual(len(db.listing()),2)
        self.vault.assert_not_called()

    def test_split_access_switches(self):
        with patch.object(secrets_local,"save") as save:
            engine.dispatch("configure",dict(name="default",source="monid",mode="agent",monidKey="demo",modelKey="ignore"))
            save.assert_called_once_with("monid","demo")
        self.assertEqual(self.send("tick")["source"],"monid")
        self.assertEqual(self.send("boot")["profile"]["mode"],"agent")
        self.vault.assert_not_called()
        with patch("providers.collector.collect",return_value={"groups":[]}) as collect:
            engine.dispatch("collect",{"body":{"q":"相机"}})
            collect.assert_called_once()
        for op in ("analyze","research","deepen","search"):
            with self.assertRaises(Problem):
                self.send(op)
        self.vault.assert_not_called()
        engine.dispatch("configure",dict(name="default",mode="agent",source="agent"))
        with self.assertRaises(Problem):
            self.send("collect")

    def test_agent_account_creation_ignores_api_fields(self):
        with patch.object(secrets_local,"save",side_effect=AssertionError("unexpected save")):
            engine.dispatch("configure",dict(name="new",create=True,mode="agent",modelKey="ignored"))
        info=engine.dispatch("boot",{})["profile"]
        self.assertEqual((info["account"],info["mode"]),("new","agent"))
        self.vault.assert_not_called()


if __name__ == "__main__":
    unittest.main()
