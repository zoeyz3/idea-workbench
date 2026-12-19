import contextlib
import io
import json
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
        self.check(new["code"],True)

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

    def test_agent_account_creation_ignores_api_fields(self):
        with patch.object(secrets_local,"save",side_effect=AssertionError("unexpected save")):
            engine.dispatch("configure",dict(name="new",create=True,mode="agent",modelKey="ignored"))
        info=engine.dispatch("boot",{})["profile"]
        self.assertEqual((info["account"],info["mode"]),("new","agent"))
        self.vault.assert_not_called()


if __name__ == "__main__":
    unittest.main()
