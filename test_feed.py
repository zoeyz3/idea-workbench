import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import accounts
from appkit import Problem
from desktop import engine, store
from research import flow
from storage import db


class DeckTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(accounts, "ROOT", root))
        self.enterContext(patch.object(db, "DATA", root))
        self.enterContext(patch.object(flow, "key", side_effect=AssertionError("no key reads")))
        self.client = self.enterContext(patch.object(flow, "_client")).return_value
        self.client.run.side_effect = self.fetch
        self.calls = []
        engine.dispatch("boot", {})

    def fetch(self, channel, action, keyword, parent):
        self.calls.append((channel,action,keyword))
        if action == "comments":
            return []
        url = "https://www.reddit.com/r/demo/comments/" + str(len(self.calls)) + "/"
        return [db.evidence(channel, url, url, keyword, source=url, discussion=35)]

    def test_rotation_and_permissions(self):
        with self.assertRaises(Problem):
            engine.dispatch("next_batch", {})
        self.assertEqual(self.calls, [])
        accounts.set_mode("default","api","monid")
        a = engine.dispatch("next_batch", {"channel":"reddit"})["record"]
        b = engine.dispatch("next_batch", {"channel":"reddit","batch":a["id"]})["record"]
        self.assertNotEqual(a["title"], b["title"])
        self.assertEqual([q for _,act,q in self.calls if act=="explore"],flow.CONFIG["discovery_phrases"][:2])
        self.assertTrue(all(ch=="reddit" for ch,_,_ in self.calls))
        self.assertTrue(b["data"]["raw_only"])
        self.assertEqual(list(b["sources"]), b["data"]["evidence"])

    def test_topic_and_duplicates(self):
        accounts.set_mode("default","agent","monid")
        a = flow.radar("租房",raw=True,channel="reddit")[0]
        store.save([], {"trips":[{"q":"私人筛选", "rows":[{"url":"https://www.reddit.com/r/test/comments/3/?ref=x"}]}]})
        result = engine.dispatch("next_batch", {"channel":"reddit","batch":a["id"]})
        self.assertTrue(result["empty"])
        self.assertEqual(len(db.listing()),1)
        self.assertEqual(self.calls[-1],("reddit","search","租房 痛点"))
        b = engine.dispatch("next_batch", {"channel":"reddit","batch":a["id"]})["record"]
        self.assertEqual(b["data"]["queries"],["租房 替代"])
        self.assertEqual(b["data"]["discovery_topic"],"租房")
        self.assertNotIn("私人筛选",repr(self.calls))

    def test_failed_request_and_local_filters(self):
        accounts.set_mode("default","agent","monid")
        self.client.run.side_effect=Problem("不可用")
        with self.assertRaises(Problem):
            engine.dispatch("next_batch", {"channel":"unknown"})
        with self.assertRaises(Problem):
            engine.dispatch("next_batch", {"channel":"reddit","q":"私人筛选"})
        self.assertEqual(db.listing(),[])
        self.client.run.side_effect=self.fetch
        engine.dispatch("next_batch", {"channel":"reddit"})
        self.assertEqual(self.calls[0][2],flow.CONFIG["discovery_phrases"][0])

    def test_mixed_discovery_and_fallback(self):
        self.assertNotIn("discovery",flow.CONFIG)
        pools = dict(related=["broken zipper","box folding","bus transfer"],
                     interests=["missed reminder","offline maps"])
        for ch in ("", *flow.CHANNELS):
            scale = 1 if ch else len(flow.CHANNELS)
            routes = []
            for i in range(12):
                pairs, plan = flow.exploration(i,ch,**pools)
                self.assertEqual(len(set(q for _,q in pairs)),scale)
                if not ch:
                    self.assertGreaterEqual(list(plan.values()).count("新问题"),2)
                routes.extend(plan.values())
            self.assertEqual([routes.count(k) for k in ("新问题","相关问题","收藏延伸")],
                             [8*scale,2*scale,2*scale])
        pairs,plan = flow.exploration(0, recent=pools["related"],**pools)
        self.assertEqual(set(plan.values()),{"新问题"})
        self.assertEqual([q for _,q in pairs],flow.CONFIG["discovery_phrases"][:3])
        pairs,_=flow.exploration(0,**pools)
        self.assertIn("broken zipper",dict(pairs).values())

    def test_reuse_public_phrases_only(self):
        from models import writer
        from desktop import feed
        candidates = ["weekly chores","secret note","@handle","http://t.co","send 4567","反复填表"]
        sample = [{"title":"Weekly chores", "quote":"我得反复填表。"}]
        self.assertEqual(writer.public_phrases(candidates,sample),["weekly chores","反复填表"])
        with db.db() as c:
            store.put(c,"public-phrases",{"original":[["public topic"],["cart repair"],["skip me"]]})
        ui={"saved":[4],"skip":[5],"trips":[{"rid":"original","ids":[3,4,5],"q":"私人笔记"},
             {"rid":"import","ids":[6],"cards":[{"queries":["hidden words"]}]}]}
        leads=feed.leads_for(ui)
        self.assertEqual(leads,dict(interests=["cart repair"],related=["public topic"],recent=[]))

    def test_diverse_comment_slots_and_unchanged_topic_scope(self):
        def popular(channel, action, keyword, parent):
            self.calls.append((channel,action,keyword))
            if action == "comments":
                return []
            counts={"reddit":[2000,1500],"youtube":[60],"tiktok":[5]}
            posts=[]
            for n in counts[channel]:
                url=f"https://www.{channel}.com/{n}"
                posts.append(db.evidence(channel,url,url,f"{keyword} {n}",source=url,discussion=n))
            return posts
        self.client.run.side_effect=popular
        rec,_=flow.radar("",raw=True,hot_index=0)
        self.assertEqual(len(self.calls),5)
        self.assertEqual({ch for ch,action,_ in self.calls if action=="comments"},{"reddit","youtube"})
        self.assertEqual(len(rec["data"]["evidence"]),4)
        self.assertEqual(len(rec["data"]["coverage"]["scenes"]),3)
        self.calls.clear()
        rec,_=flow.radar("Shopify",raw=True)
        self.assertEqual([q for _,action,q in self.calls if action=="search"],["Shopify"]*3)
        self.assertNotIn("scenes",rec["data"]["coverage"])
        self.assertEqual(rec["data"]["discovery_topic"],"Shopify")

    def test_model_keeps_other_sources_despite_long_comment_thread(self):
        from models import writer
        items={}
        for ch in flow.CHANNELS:
            url=f"https://www.{ch}.com/1"
            item=db.evidence(ch,ch,url,"post",source=url,evidence_type="search")
            items[item["id"]]=item
        for i in range(50):
            url="https://www.reddit.com/1"
            item=db.evidence("reddit",str(i),url,str(i),source=url,evidence_type="comments")
            items[item["id"]]=item
        _, labels=flow.exploration(0)
        def reply(prompt, payload, limit):
            sample=payload["资料"]
            self.assertEqual(len(sample),flow.CONFIG["evidence_per_analysis"])
            self.assertEqual({r["platform"] for r in sample[:3]},set(flow.CHANNELS))
            self.assertEqual([r["evidence_type"] for r in sample[:3]], ["search"]*3)
            return {"cards":[{"scene":sample[i]["platform"],"text":"困扰","headline":"测试","pitch":"假设","refs":[sample[i]["id"]]} for i in [0,3,1,2]]}
        with patch.object(writer,"call",side_effect=reply):
            result=writer.signals("混合探索",items,product=True,scenes=labels)
        self.assertEqual([card["scene"] for card in result["cards"][:3]],list(flow.CHANNELS))

    def test_seller_posts_do_not_monopolize_comments_or_cards(self):
        from models import writer
        comments = []
        def fetch(channel, action, keyword, parent):
            if action == "comments":
                comments.append(parent["title"])
                return []
            posts=[]
            for i in range(6):
                url=f"https://www.{channel}.com/post/{i}"
                title="Shopify store inventory" if i<5 else channel+" daily routine"
                posts.append(db.evidence(channel,url,url,title,source=url,title=title,discussion=900 if i<5 else 3))
            return posts
        self.client.run.side_effect=fetch
        raw,_=flow.radar("",raw=True,hot_index=0)
        self.assertEqual(len(raw["data"]["evidence"]),18)
        self.assertEqual(len(comments),2)
        self.assertTrue(all("Shopify" not in title for title in comments))
        def reply(prompt, payload, limit):
            rows=payload["资料"]
            self.assertEqual(len(rows),6)
            return {"cards":[dict(headline="测试",text="困扰",pitch="假设",area="领域"+str(i),
                                  scene="任务"+str(i),queries=["store inventory"],refs=[r["id"]])
                             for i,r in enumerate(reversed(rows))]}
        with patch.object(writer,"call",side_effect=reply):
            result=writer.signals(raw["title"],db.evidence_map(raw["data"]["evidence"]),product=True,
                                  scenes=raw["data"]["coverage"]["scenes"])
        self.assertEqual(len(result["cards"]),4)
        self.assertEqual([c["area"] for c in result["cards"]].count("电商"),1)
        self.assertEqual(result["cards"][-1]["area"],"电商")
        self.assertEqual(result["cards"][-1]["queries"],[])

    def test_explicit_search_stays_focused_and_other_areas_are_balanced(self):
        from models import writer
        items={}
        for i in range(6):
            url=f"https://www.reddit.com/r/demo/comments/{i}"
            item=db.evidence("reddit",i,url,"Weekly tasks",source=url)
            items[item["id"]]=item
        reply={"cards":[dict(headline="测试",text="困扰",pitch="假设",area="远足" if i<4 else "阅读",
                             scene="任务"+str(i),refs=["E"+str(i+1)]) for i in range(6)]}
        with patch.object(writer,"call",return_value=reply):
            mixed=writer.signals("探索",items,product=True,scenes={"reddit":"新问题"})
            self.assertEqual([c["area"] for c in mixed["cards"]],["远足","阅读"]*2)
            for row in reply["cards"]:
                row["text"]="Shopify 店铺运营"
            explicit=writer.signals("Shopify",items,product=True)
            self.assertEqual(len(explicit["cards"]),6)

    def test_old_saved_seller_card_cannot_seed_new_queries(self):
        from desktop import feed
        with db.db() as c:
            store.put(c,"public-phrases",{"old":[["daily tasks"],["other words"],["walk route"]]})
        ui={"saved":[1,2,3],"trips":[{"rid":"old","ids":[1,2,3],
            "cards":[{"scene":"跨境电商"},{"indices":[0]},{"scene":"远足"}],
            "rows":[{"url":"https://www.reddit.com/r/Shopify/comments/a/"}]}]}
        self.assertEqual(feed.leads_for(ui)["interests"],["walk route"])
        pairs,_=flow.exploration(1,interests=["amazon fba","网店经营","plant care"])
        self.assertIn("plant care",dict(pairs).values())
