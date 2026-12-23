"""Exercise the real discovery worker and sqlite persistence with a fake vault and HTTP."""
from pathlib import Path
import json
import tempfile
import threading
import unittest
from unittest.mock import patch

import accounts
from appkit import Problem
from desktop import engine
from models import writer
from providers import monid
from storage import db
from test_cli import Vault
import secrets_local


class Product(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(accounts,"ROOT",root))
        self.enterContext(patch.object(db,"DATA",root))
        self.enterContext(patch.object(secrets_local,"SERVICE",accounts.SERVICE))
        self.vault = Vault()
        self.enterContext(patch.object(secrets_local,"Keyring",return_value=self.vault))
        self.api = self.enterContext(patch.object(monid,"request_json",side_effect=self.collect))
        self.model = self.enterContext(patch.object(writer,"request_json",side_effect=self.reply))
        self.send("boot")
        self.addCleanup(self.drain)

    def drain(self):
        future = engine._job.get("future")
        if future:
            future.result(timeout=4)
        engine._job.clear()

    def send(self,op,**args):
        return engine.dispatch(op,dict(account="default",**args))

    def setup(self,auto=True):
        return self.send("setup_services",provider="deepseek",model="mock",monidKey="monid-test",
                         modelKey="model-test",auto=auto)

    def collect(self,host,path,token,body):
        self.assertEqual(token,"monid-test")
        if path=="/v1/inspect":
            return {"price":{"type":"PER_CALL","amount":0},
                    "inputSchema":{"properties":{"query":{},"video":{},"subreddit":{},"limit":{}}}}
        self.assertEqual(path,"/v1/run")
        self.assertEqual(body["maxCost"],0)
        self.assertEqual(set(body),{"provider","endpoint","input","maxCost"})
        _,_,platform,action=body["endpoint"].split("/")
        if action=="comments":
            row={"id":"reply","text":"I use a spreadsheet too."}
        else:
            row={"url":f"https://www.{platform}.com/123","id":"123",
                 "title":"Weekly expense import","text":"Every week I merge exports.","comments":50}
        return {"status":"COMPLETED","output":[row]}

    def reply(self,host,path,token,body):
        self.assertEqual(token,"model-test")
        payload = json.loads(body["messages"][1]["content"])
        if "原帖" in payload:
            ids = [row["id"] for row in payload["原帖"]]
            return {"choices":[{"message":{"content":json.dumps({"keep":ids, "comments":ids[:2]})}}]}
        comments = [item["id"] for item in payload["资料"] if item["evidence_type"]=="comments"]
        post=payload["资料"][0]["id"]
        valid={"scene":"合并账单","queries":["weekly expense","fabricated words"],"headline":"每周都要手动合并账单","text":"用户每周合并账单。","pitch":"能否在本地合并账单？",
               "refs":[post,comments[0]],"voices":[{"ref":comments[0],"cn":"我也在用表格。"},{"ref":"wrong","cn":"不可信"}]}
        cards=[valid,dict(valid,refs=["invented"]),dict(valid,refs=[post,"fake"]),valid]
        return {"choices":[{"message":{"content":json.dumps({"cards":cards})}}]}

    def discover(self,**args):
        task=self.send("discovery_start",**args)
        engine._job["future"].result(timeout=5)
        return self.send("discovery_status",**task)

    def test_no_implicit_enable_after_upgrade(self):
        accounts.set_mode("default","api","monid")
        self.assertFalse(self.send("boot")["profile"]["enabled"])
        with self.assertRaises(Problem):
            self.send("discovery_start",auto=True)
        with self.assertRaises(Problem):
            self.send("setup_services",provider="deepseek",model="mock",monidKey="monid-test")
        self.assertFalse(self.vault.data)
        profile=self.setup(False)
        self.assertTrue(profile["enabled"])
        self.assertNotIn("model-test",str(profile))
        with self.assertRaises(Problem):
            self.send("discovery_start",auto=True)
        with self.assertRaises(Problem):
            self.send("setup_services",provider="openai",model="mock",modelKey="other")
        self.assertEqual(self.send("profile")["provider"],"deepseek")
        self.assertFalse(self.send("pause_services")["enabled"])
        self.assertEqual(len(self.vault.data),2)
        self.api.assert_not_called()
        self.model.assert_not_called()

    def test_product_cards_with_traceable_sources_cached(self):
        self.setup()
        a=self.discover(q="账单")
        card,=a["record"]["data"]["cards"]
        self.assertEqual(len(card["voices"]),1)
        self.assertEqual(set(card["voices"]),{card["refs"][1]})
        self.assertTrue(set(card["refs"])<=a["record"]["sources"].keys())
        self.assertTrue(a["record"]["data"]["product"])
        again=self.discover(q="账单")
        self.assertTrue(again["cached"])
        self.assertEqual(again["record"]["id"],a["record"]["id"])
        self.assertEqual(self.model.call_count,2)
        self.assertEqual(len([i for i in self.api.call_args_list if i.args[1]=="/v1/run"]),5)
        self.assertEqual(self.send("get",id=a["record"]["id"])["data"]["cards"],[card])

    def test_each_discovery_reads_each_key_once_and_releases_it(self):
        self.setup()
        with patch.object(self.vault,"get_password",wraps=self.vault.get_password) as read:
            self.discover(q="账单")
            self.assertEqual(self.model.call_count,2)
            self.assertCountEqual([c.args[1] for c in read.call_args_list],["model","monid"])
            self.assertIsNone(engine._worker.submit(secrets_local._reads.get).result(timeout=3))
            self.discover(q="另一笔账单")
            self.assertEqual(sum(c.args[1]=="monid" for c in read.call_args_list),2)

    def test_toggle_refill_does_not_open_vault(self):
        self.setup()
        with patch.object(self.vault,"get_password",side_effect=AssertionError("unexpected read")):
            for auto in (False, True):
                info=self.send("setup_services",provider="deepseek",model="mock",auto=auto)
                self.assertEqual(info["auto"],auto)
                self.assertTrue(info["enabled"])

    def test_background_can_save_and_cannot_switch(self):
        self.setup()
        gate=threading.Event()
        reached=threading.Event()
        def block(*args):
            reached.set()
            gate.wait(timeout=4)
            return self.reply(*args)
        self.model.side_effect=block
        task=self.send("discovery_start",auto=True)
        try:
            self.assertTrue(reached.wait(timeout=3))
            self.assertTrue(self.send("discovery_status",**task)["pending"])
            self.assertEqual(self.send("save",projects=[],ui={"saved":[1]}),{})
            with self.assertRaises(Problem):
                self.send("switch",name="default")
            with self.assertRaises(Problem):
                self.send("discovery_start",q="重试")
        finally:
            gate.set()
        engine._job["future"].result(timeout=4)
        self.assertIn("record",self.send("discovery_status",**task))

    def test_follow_public_signals_and_reset_from_direct(self):
        self.setup()
        a=self.discover(q="")["record"]
        self.assertEqual(a["title"],"合并账单")
        self.assertEqual(a["data"]["cards"][0]["queries"],["weekly expense"])
        self.send("save",projects=[],ui={"trips":[{"rid":a["id"],"ids":[8],"rows":[],"q":"私人草稿"}],"saved":[8]})
        self.api.reset_mock()
        self.discover(batch=a["id"],auto=True)
        self.assertIn("weekly expense",str(self.api.call_args_list))
        self.assertNotIn("私人草稿",str(self.api.call_args_list))
        # The fake search returns the same three posts even for new phrases.
        self.assertEqual(self.model.call_count,3)
        self.assertEqual(sum("原帖" in json.loads(c.args[3]["messages"][1]["content"])
                             for c in self.model.call_args_list),1)

    def test_trends_require_correct_price_and_one_use_ticket(self):
        self.setup()
        for platform in monid.TRENDS:
            offer=self.send("trend_quote",channel=platform)
            with self.assertRaises(Problem):
                self.send("discovery_start",channel=platform,trend_ticket=offer["ticket"],auto=True)
        self.api.assert_not_called()
        paid=[]
        def respond(host,path,token,body):
            if body["provider"]=="sft":
                return self.collect(host,path,token,body)
            if path=="/v1/inspect":
                return {"price":{"type":"PER_CALL","amount":{"value":offer["cap"],"currency":"USD"}}}
            paid.append(body)
            self.assertEqual(body["maxCost"],offer["cap"])
            self.assertEqual(body["endpoint"],offer["endpoint"])
            row={"url":"https://www."+platform+".com/123","id":"123","title":"Weekly expense import",
                 "text":"Every week I merge exports.","comment_count":55,"posted_at":"2026-10-10"}
            if platform=="youtube":
                row.update(commentCountInt=row.pop("comment_count"),description=row.pop("text"))
            if platform=="tiktok":
                row=dict(id="765432109876543210",desc="Weekly expense import",author={"uniqueId":"test"},
                         stats={"commentCount":55})
            return {"status":"COMPLETED","output":{"items":[row]}}
        self.api.side_effect=respond
        for platform in monid.TRENDS:
            offer=self.send("trend_quote",channel=platform)
            args=dict(channel=platform,trend_ticket=offer["ticket"])
            rec=self.discover(**args)["record"]
            self.assertEqual(rec["data"]["coverage"]["trend"],offer["endpoint"])
            self.assertEqual(rec["data"]["discovery_topic"],"")
            self.assertEqual(next(iter(rec["sources"].values()))["discussion"],55)
            with self.assertRaises(Problem):
                self.send("discovery_start",**args)
        self.discover(batch=rec["id"],auto=True)
        self.assertEqual(len(paid),3)
        self.assertTrue(all(set(row)=={"provider","endpoint","input","maxCost"} for row in paid))

    def test_free_exploration_parameters(self):
        calls = {}
        def respond(host,path,token,body):
            platform=body["endpoint"].split("/")[2]
            if path=="/v1/inspect":
                keys=["query","limit","sort","postedWithin","sortBy"]
                return {"price":{"type":"PER_CALL","amount":{"value":0,"currency":"USD"}},
                        "input":{"body":{"properties":{key:{} for key in keys}}}}
            self.assertEqual(body["maxCost"],0)
            calls[platform]=body["input"]["body"]
            return {"output":[]}
        self.api.side_effect=respond
        client=monid.Client("fake",lambda note:None)
        for ch in monid.CHANNELS:
            client.run(ch,"explore","any workaround")
        self.assertEqual(calls["reddit"]["sort"],"comments")
        self.assertEqual(calls["tiktok"]["sortBy"],"most-liked")
        self.assertEqual(calls["youtube"],dict(query="any workaround",limit=5))
        for ch in ("reddit","tiktok"):
            self.assertEqual(calls[ch]["postedWithin"],"this-month")

    def test_price_drift_and_unknown_fees_are_rejected_before_run(self):
        client=monid.Client("fake",lambda note:None)
        for price in [{"type":"PER_CALL","amount":{"value":0.01,"currency":"USD"}},
                      {"type":"PER_CALL","amount":{"value":0.000556,"currency":"USD"},"flatFee":5},None]:
            self.api.side_effect=None
            self.api.return_value={"price":price}
            with self.assertRaises(Problem):
                client.trending("reddit")
        self.assertTrue(all(c.args[1]=="/v1/inspect" for c in self.api.call_args_list))

    def test_no_automatic_raw_fallback(self):
        self.setup()
        self.model.side_effect=Problem("模拟超时")
        result=self.discover(q="账单")
        self.assertIn("failed",result)
        self.assertNotIn("record",result)
        self.assertTrue(db.record(result["raw_id"])["data"]["raw_only"])
        calls=self.api.call_count
        self.model.side_effect=None
        self.model.return_value={"choices":[{"message":{"content":'{"cards":[]}'}}]}
        empty=self.discover(raw_id=result["raw_id"])
        self.assertTrue(empty["empty"])
        self.assertTrue(self.discover(raw_id=result["raw_id"])["cached"])
        self.assertEqual(self.model.call_count,2)
        self.assertEqual(calls,self.api.call_count)
        self.assertEqual(len(db.listing()),1)

    def test_screen_before_comments_and_narrow_final_evidence(self):
        self.setup()
        events=[]
        posts=[
            ("hand", "Would you still choose a manual if it was your only car?",424),
            ("work", "What task do you still do manually even though you should automate it?",98),
            ("song", "I Need Help (Official Music Video)",3300),
        ]
        def api(host,path,token,body):
            if path=="/v1/inspect":
                return {"price":{"type":"PER_CALL","amount":0},
                        "inputSchema":{"properties":{"query":{},"post":{},"limit":{}}}}
            self.assertEqual(body["maxCost"],0)
            if body["endpoint"].endswith("/comments"):
                events.append("comments")
                self.assertEqual(body["input"]["body"]["post"],"https://www.reddit.com/r/test/comments/work/")
                return {"output":[{"id":"c1","text":"I manually merge exports."}]}
            events.append("search")
            return {"output":[{"url":f"https://www.reddit.com/r/test/comments/{k}/",
                               "id":k,"title":title,"comments":n} for k,title,n in posts]}
        def model(host,path,token,body):
            data=json.loads(body["messages"][1]["content"])
            if "原帖" in data:
                events.append("screen")
                self.assertEqual(data["评论帖数上限"],2)
                self.assertEqual(len(data["原帖"]),3)
                self.assertNotIn("3300",str(data))
                chosen=next(x["id"] for x in data["原帖"] if "automate" in x["标题"])
                reply={"keep":[chosen],"comments":[chosen,chosen]}
                return {"choices":[{"message":{"content":json.dumps(reply)}}]}
            events.append("cards")
            self.assertEqual(len(data["资料"]),2)
            self.assertNotIn("only car",str(data))
            self.assertNotIn("Music Video",str(data))
            return self.reply(host,path,token,body)
        self.api.side_effect=api
        self.model.side_effect=model
        rec=self.discover(channel="reddit",auto=True)["record"]
        self.assertEqual(events,["search","screen","comments","cards"])
        self.assertEqual(len(rec["data"]["coverage"]["selection"]["comments"]),1)
        self.assertEqual(len(db.record(rec["data"]["source"])["data"]["evidence"]),4)
        self.assertEqual(len(rec["data"]["cards"][0]["refs"]),2)

    def test_empty_screen_and_bad_ids_do_not_spend_comment_calls(self):
        self.setup()
        self.model.side_effect=None
        for n,response in enumerate([{"keep":[],"comments":[]},
                                     {"keep":["P1"],"comments":["https://example.com/other"]},
                                     {"comments":"P1"}]):
            self.model.return_value={"choices":[{"message":{"content":json.dumps(response)}}]}
            result=self.discover(q="测试"+str(n))
            self.assertIn("failed" if n else "empty",result)
            self.assertEqual(len(db.record(result["raw_id"])["data"]["evidence"]),3)
        self.assertEqual(self.model.call_count,3)
        self.assertFalse(any(c.args[3]["endpoint"].endswith("/comments") for c in self.api.call_args_list))

    def test_original_only_and_retry_after_final_failure(self):
        self.setup()
        def fail_final(host,path,token,body):
            if "原帖" in json.loads(body["messages"][1]["content"]):
                return {"choices":[{"message":{"content":json.dumps({"keep":["P2"],"comments":[]})}}]}
            raise Problem("模型超时")
        self.model.side_effect=fail_final
        result=self.discover(q="账单")
        self.assertIn("failed",result)
        self.assertFalse(any(c.args[3]["endpoint"].endswith("/comments") for c in self.api.call_args_list))
        calls=self.api.call_count
        self.model.side_effect=None
        card=dict(headline="困扰",text="使用者要手工合并导出文件",pitch="合并工具",refs=["E1"])
        self.model.return_value={"choices":[{"message":{"content":json.dumps({"cards":[card]})}}]}
        self.assertIn("record",self.discover(raw_id=result["raw_id"]))
        self.assertEqual(self.api.call_count,calls)
        self.assertEqual(len(json.loads(self.model.call_args.args[3]["messages"][1]["content"])["资料"]),1)

    def test_screen_budget_and_zero_vs_unknown_discussion(self):
        rows=[{"id":str(i),"title":"lost data","url":f"https://www.youtube.com/watch?v=example{i}"}
              for i in range(5)]
        rows[0]["comments"]=0
        posts=monid.extract("youtube","search",rows)
        names=["P1","P2","P3","P4"]
        with patch.object(writer,"call",return_value={"keep":names,"comments":names+["P5"]}) as ask:
            selected=writer.screen_posts("test",posts,2)
            self.assertEqual(selected["comments"],[p["id"] for p in posts[1:3]])
            self.assertFalse(ask.call_args.args[1]["原帖"][0]["可取评论"])
            self.assertTrue(ask.call_args.args[1]["原帖"][1]["可取评论"])

    def test_refill_with_legacy_batch_bookmarks(self):
        self.setup()
        batch = {"rid":"earlier","q":"旧批次","raw":True,"ids":[9,10],
                 "rows":[{"url":"https://www.reddit.com/r/test/comments/older/"}],
                 "cards":[{"indices":[0]},{"indices":[0]}]}
        ui = {"saved":[batch,1],"skip":[batch,2],"trips":[batch]}
        self.send("save",projects=[],ui=ui)
        self.assertTrue(self.send("profile")["enabled"])
        self.assertIn("record", self.discover(channel="reddit",auto=True))
        self.assertIn("record", self.discover(channel="youtube",auto=False))
        self.assertEqual(self.send("snapshot")["ui"],ui)
        self.assertNotIn("旧批次",str(self.api.call_args_list))
        self.assertNotIn("旧批次",str(self.model.call_args_list))
