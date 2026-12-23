"""Card-scoped operations on existing workbench records. Draft and archive IDs are independent."""
from copy import deepcopy

from appkit import SECTIONS, CONFIG, Problem, now
from models import writer
from research import flow
from storage import db


def require(value, label):
    if not isinstance(value, str) or not value.strip():
        raise Problem("请填写" + label + "。")
    return value.strip()[:1000]


def signal_card(rec, index):
    data = rec["data"]
    cards = data.get("cards") or [{"text":"","pitch":"","refs":[i]} for i in data.get("evidence", [])]
    if rec["kind"] != "signal" or not isinstance(index, int) or not 0 <= index < len(cards):
        raise Problem("信号卡不存在。")
    return cards[index]


def blank_version():
    return {"v":1,"created":now(),"sections":{k:[] for k in SECTIONS},"labels":dict(SECTIONS),
            "leads":[],"cardLeads":{},"evidence":[],"changed":[],"note":"新草稿"}


def new_draft(title, source=None, index=0):
    rec = {"id":db.uid(),"kind":"idea","title":require(title,"想法")[:200],"saved":False}
    version = blank_version()
    data = {"versions":[version],"topics":[],"evidence":[],"created":now(),"origin":rec["id"]}
    if source:
        card = signal_card(db.record(source), index)
        refs = list(card["refs"])
        data.update(evidence=refs, origin=db.digest("signal",refs[0]), seed=refs)
        version["evidence"] = refs
        for k,field in (("pain","text"),("hypotheses","pitch")):
            if card.get(field):
                version["sections"][k]=flow._support([{"text":card[field],"refs":refs}],db.evidence_map(refs))
    rec["data"]=data
    return flow._save(rec)


def snapshot(rec, version=None):
    result=deepcopy(rec)
    if rec["kind"]=="idea":
        versions=result["data"]["versions"]
        n=len(versions) if version is None else version
        if type(n) is not int or not 1<=n<=len(versions):
            raise Problem("版本不存在。")
        result["data"]["versions"]=versions[:n]
        result["data"]["evidence"]=versions[n-1].get("evidence",[])
        result["data"]["topics"]=[t for t in result["data"].get("topics",[]) if t.get("created","")<=versions[n-1]["created"] and t.get("v",0)<=n]
    return result


def archive(p):
    src=db.record(p["id"])
    rec=snapshot(src,p.get("v"))
    if src["kind"]=="signal":
        c=signal_card(src,p.get("index",0))
        rec["data"].update(cards=[c],evidence=c["refs"],origin=db.digest("signal",c["refs"][0]))
    origin=rec["data"].get("origin",src["id"])
    target=p.get("target")
    pinned=False
    if target:
        old=db.record(target)
        if not old["saved"] or old["data"].get("origin",old["id"])!=origin or old["kind"]!=src["kind"]:
            raise Problem("收藏来源不同。")
        pinned=old["data"].get("pinned",False)
    rec.update(id=target or db.uid(),saved=True,title=require(p.get("title"),"主题名")[:200])
    rec["data"].update(origin=origin,note=str(p.get("note",""))[:500],pinned=pinned)
    return flow._save(rec)


def catalog():
    import json
    with db.db() as c:
        rows=c.execute("SELECT * FROM records WHERE saved=1 OR kind='idea' ORDER BY touched DESC,rowid DESC")
        out=[]
        for row in rows:
            d=json.loads(row["data"])
            if not row["saved"] and d.get("closed"): continue
            latest=(d.get("versions") or [{}])[-1]
            links=db.evidence_map(d.get("evidence",[]))
            out.append({"id":row["id"],"title":row["title"],"kind":row["kind"],"saved":bool(row["saved"]),
                        "pinned":bool(d.get("pinned")),"origin":d.get("origin",row["id"]),
                        "note":d.get("note",""),"cards":len(latest.get("sections",{})) or len(d.get("cards",[])),
                        "links":len({e["url"] for e in links.values()})})
        return out


def resume(rid):
    rec=db.record(rid)
    if not rec["saved"]: raise Problem("请选择收藏。")
    if rec["kind"]=="signal": return new_draft(rec["title"],rid,0)
    if rec["kind"]!="idea": raise Problem("历史材料可在灵感池浏览。")
    rec["data"].update(origin=rec["data"].get("origin",rid),closed=False)
    rec.update(id=db.uid(),saved=False)
    return flow._save(rec)


def update(p):
    rec=db.record(p["id"])
    op=p["op"]
    data=rec["data"]
    if op=="pin" and rec["saved"]:
        data["pinned"]=not data.get("pinned")
        return flow._save(rec)
    if rec["kind"]!="idea" or rec["saved"]: raise Problem("请先打开草稿。")
    if op=="close":
        data["closed"]=True
        return flow._save(rec)
    old=data["versions"][-1]
    if p.get("v")!=old["v"]: raise Problem("草稿版本已更新，请重新打开后编辑。")
    v=deepcopy(old)
    labels=v.setdefault("labels",dict(SECTIONS))
    sec=p.get("section","")
    if op=="dimension":
        sec="custom_"+db.uid()
        labels[sec]=require(p.get("title"),"维度")[:60]
        v["sections"][sec]=[]
    elif op=="rename":
        rec["title"]=require(p.get("title"),"名称")[:200]
    elif op in ("edit","remove"):
        rows=v["sections"].get(sec,[])
        idx=p.get("index")
        if type(idx) is not int or not 0<=idx<len(rows): raise Problem("结论不存在。")
        if op=="edit":
            rows[idx].update(text=require(p.get("text"),"结论"),edited=True)
        else: rows.pop(idx)
    elif op in ("collect","official","initial","reanalyze"):
        if op!="initial" and sec not in labels: raise Problem("卡片不存在。")
        enrich(rec,v,sec,p)
    else: raise Problem("未知操作。")
    v.update(v=old["v"]+1,created=now(),changed=list(labels) if op=="initial" else [sec],note={"dimension":"新增卡片","edit":"修改结论","remove":"删除结论","rename":"修改名称","initial":"首轮收集","official":"补录资料","collect":"定向补查","reanalyze":"已有证据重算"}[op])
    data["versions"].append(v)
    # An Agent and the Mac app may edit the same idea during a network request.
    import json
    with db.db() as c:
        c.execute("BEGIN IMMEDIATE")
        current = c.execute("SELECT data FROM records WHERE id=?",(rec["id"],)).fetchone()
        if not current or json.loads(current[0])["versions"][-1]["v"] != old["v"]:
            raise Problem("草稿在操作期间发生了变化，已保留较新版本。")
        db.put(c,rec)
    return rec


def enrich(rec,v,sec,p):
    op=p["op"]
    question=str(p.get("question") or rec["title"])[:500]
    data=rec["data"]
    prior=list(data.get("evidence",[]))
    rows=v["sections"].get(sec,[])
    related=list(dict.fromkeys(i for row in rows for i in row.get("refs",[])))
    related+=v.get("cardEvidence",{}).get(sec,[])
    items={}
    if op=="official":
        item=flow._official(p.get("official"))
        if not item: raise Problem("请填写官网链接和原话。")
        items[item["id"]]=item
    elif op=="initial" and p.get("local"):
        if not prior:
            raise Problem("请先从一张有依据的灵感卡开始，或在四格中添加原文摘录。")
    elif op in ("collect","initial"):
        kind="initial" if op=="initial" else "follow"
        plan=flow._plan(kind)
        run=flow._begin(kind,rec["title"],question)
        try:
            subject=" ".join(dict.fromkeys((rec["title"],v["labels"].get(sec,""),question)))
            pairs=flow._pairs(subject,["all"])
            # Rotate the first channel over successive questions within the same budget.
            offset=(len(data.get("topics",[])) % len(pairs)) if pairs else 0
            pairs=(pairs[offset:]+pairs[:offset])[:plan["search"]]
            run["queries"]=[q for _,q in pairs]
            items,_,coverage=flow._gather(run,pairs,plan)
            flow._finish(run,"done" if items else "empty", "、".join(coverage["searched"]) or "未取得渠道结果")
            if not items:
                reasons=[s["reason"] for s in coverage["skipped"]]
                if op!="initial" or not prior: raise Problem(reasons[0] if reasons else "没有找到新的证据。")
        except Exception as err:
            if run["state"]=="running": flow._finish(run,"failed",str(err) if isinstance(err,Problem) else "未完成")
            raise
    fresh=list(items)
    merged=list(dict.fromkeys(prior+fresh))
    v["evidence"]=data["evidence"]=merged
    if op=="initial":
        evidence=db.evidence_map(merged)
        board=flow._board(writer.analyze(rec["title"],question,evidence,fresh),evidence)
        v.update(sections=board["sections"],leads=board["leads"])
    else:
        ids=list(dict.fromkeys(fresh+related+list(data.get("seed",[]))+prior))
        evidence=db.evidence_map(ids[:CONFIG["evidence_per_analysis"]])
        if not evidence: raise Problem("请先补录或搜索资料。")
        bucket=v.setdefault("cardEvidence",{}).setdefault(sec,[])
        bucket.extend(i for i in fresh if i not in bucket)
        if op=="official":
            # The excerpt is available immediately, including offline.
            data["topics"].append({"question":"官方资料","section":sec,"created":now(),"evidence":fresh,"v":v["v"]+1})
            return
        result=writer.card_analysis(rec["title"],v["labels"][sec],question,rows,evidence)
        rows.extend(flow._support(result["rows"],evidence))
        v.setdefault("cardLeads",{})[sec]=result["leads"]
        data["topics"].append({"question":question,"section":sec,"created":now(),"evidence":fresh,"v":v["v"]+1,"summary":result["rows"]})

