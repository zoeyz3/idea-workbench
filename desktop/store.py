"""Bidirectional mapping between the four editable cells and versioned CLI records."""
import copy
import json
import re
from appkit import Problem, SECTIONS, now
from research import workspace
from storage import db


def init():
    db.init(recover=False)
    with db.db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS desktop (name TEXT PRIMARY KEY, value TEXT NOT NULL)")


def get(name, default=None):
    with db.db() as c:
        r = c.execute("SELECT value FROM desktop WHERE name=?", (name,)).fetchone()
        return json.loads(r[0]) if r else default


def put(c, name, value):
    c.execute("INSERT OR REPLACE INTO desktop VALUES (?,?)", (name, json.dumps(value, ensure_ascii=False)))


def select_record(rid):
    init()
    with db.db() as c:
        put(c, "open", rid)


def take_selection():
    with db.db() as c:
        c.execute("BEGIN IMMEDIATE")
        r = c.execute("SELECT value FROM desktop WHERE name='open'").fetchone()
        if r:
            c.execute("DELETE FROM desktop WHERE name='open'")
            return json.loads(r[0])


def card_text(version, section):
    return "\n".join(row["text"] for row in version["sections"].get(section, []))


def project(rec):
    data = rec["data"]
    v = data["versions"][-1]
    meta = v.get("desktop", {})
    p = dict(uid=rec["id"], rev=v["v"], title=rec["title"], ids=meta.get("ids",[]),
             text=meta.get("text",""), board=[], researched=any(x.get("note") in ("首轮收集","首轮建档") for x in data["versions"]))
    if "seed" in meta:
        p["seed"] = meta["seed"]
    for key in SECTIONS:
        p["board"].append(dict(text=card_text(v, key), sources=meta.get("pins",{}).get(key,[]),
                               queries=meta.get("queries",{}).get(key,[])))
    return p


def snapshot():
    listing = db.listing()
    drafts = [db.record(r["id"]) for r in listing if r["kind"]=="idea" and not r["saved"]]
    return dict(ui=get("ui",{}), projects=[project(r) for r in drafts if not r["data"].get("closed")],
                catalog=[r for r in listing if not r["saved"] and r["kind"] in ("signal","idea")])


def _save_one(c, p):
    rid = p["uid"]
    if not re.fullmatch("[0-9a-f]{32}",rid) or len(p["board"]) != 4:
        raise Problem("草稿结构有误。")
    row = c.execute("SELECT * FROM records WHERE id=?",(rid,)).fetchone()
    old = None
    if row:
        if row["kind"] != "idea" or row["saved"]:
            raise Problem("只能编辑草稿。")
        data = json.loads(row["data"])
        old = data["versions"][-1]
        if old["v"] != p["rev"]:
            raise Problem("这份草稿已被其他窗口或 Agent 更新。请先复制当前文字，再重新载入。")
        v = copy.deepcopy(old)
    elif p["rev"]:
        raise Problem("原草稿已不存在。")
    else:
        data = {"versions":[],"topics":[],"evidence":[],"origin":rid,"created":now()}
        v = workspace.blank_version()
    changed = []
    meta = {"text":p["text"],"ids":p["ids"],"pins":{},"queries":{}}
    if p.get("seed") is not None:
        meta["seed"] = p["seed"]
    prior = list(data["evidence"])
    def link(s):
        item = db.evidence(s["platform"], s["url"], s["url"], s["text"],
                           source=s["url"],published=s.get("postedAt"),title=s.get("title",""))
        if not item:
            raise Problem("摘录缺少链接或原文。")
        c.execute("INSERT OR IGNORE INTO evidence VALUES (?,?)", (item["id"],json.dumps(item,ensure_ascii=False)))
        if item["id"] not in prior:
            prior.append(item["id"])
        return item["id"]
    if "seeds" in p:
        data["seed"] = [link(s) for s in p["seeds"]]
    for k,b in zip(SECTIONS,p["board"]):
        pins = b.get("sources",[])
        meta["pins"][k] = pins
        meta["queries"][k] = b.get("queries",[])
        pin_ids = [link(s) for s in pins]
        evidence = v.setdefault("cardEvidence",{}).setdefault(k,[])
        evidence.extend(i for i in pin_ids if i not in evidence)
        if b["text"] != card_text(v,k):
            original = [i for r in v["sections"].get(k,[]) for i in r.get("refs",[])]
            refs = list(dict.fromkeys(original + pin_ids + (data.get("seed",[]) if k in ("pain","hypotheses") else [])))
            v["sections"][k] = [{"text":b["text"],"refs":refs,"edited":True}] if b["text"] else []
            changed.append(k)
        elif pins != v.get("desktop",{}).get("pins",{}).get(k,[]):
            changed.append(k)
    data["evidence"] = prior
    v.update(desktop=meta, v=p["rev"]+1, created=now(), changed=changed, evidence=prior, note="本地编辑")
    data["versions"].append(v)
    db.put(c, dict(id=rid, kind="idea",saved=False,title=p["title"].strip()[:200] or "未命名草稿",data=data))
    return rid,v["v"]


def save(projects, ui=None):
    with db.db() as c:
        c.execute("BEGIN IMMEDIATE")
        versions = dict(_save_one(c, p) for p in projects)
        if ui is not None:
            put(c,"ui",ui)
    return versions


def change(rec, section=None, text=None, note=None, version=None):
    if rec["kind"] != "idea" or rec["saved"]:
        raise Problem("请选择可编辑草稿。")
    p = project(rec)
    if version is not None and version != p["rev"]:
        raise Problem("草稿版本已变化，请重新读取。")
    if section:
        if text is None:
            raise Problem("请用 --text 指定该格内容。")
        p["board"][list(SECTIONS).index(section)]["text"] = text
    elif text is not None or note is None:
        raise Problem("请指定 --note 或 --section 与 --text。")
    if note is not None:
        p["text"] = note
    save([p])
    return db.record(rec["id"])


def capture(q, groups):
    """Retain the results of a user-initiated raw desktop query for CLI analysis."""
    items = {}
    for group in groups:
        for row in group["items"]:
            item = db.evidence(row["platform"],row["url"],row["url"],row["caption"] or row["title"],
                               title=row["title"],source=row["url"],published=row["postedAt"],
                               discussion=row["total"],views=row["views"],likes=row["likes"])
            if item:
                items[item["id"]] = item
    if not items:
        return None
    db.add_evidence(items.values())
    rid = db.uid()
    with db.db() as c:
        db.put(c,dict(id=rid, title=q, kind="signal", saved=False, data={
            "raw_only":True,"created":now(),"cards":[],"evidence":list(items),"discovery_topic":q,"analysis_note":"桌面检索原文"}))
    return rid
