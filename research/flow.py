"""检索编排：构造检索词、按预算调用渠道适配器、证据去重落库、运行记录与失败降级。

本层只负责“查多少、怎么查、查到后怎么存”，不做展示拼装；原话与链接由接口层按证据编号查库返回。
"""
import time
from datetime import datetime, timezone

from appkit import CONFIG, SECTIONS, Problem, now
from models import writer
from providers.monid import Client
from research import filter as sieve
from research import sources
from secrets_local import key
from storage import db

LENSES = CONFIG["lenses"]
BUDGETS = CONFIG["budgets"]
CHANNEL = "reddit"  # 第一版先接通 Reddit，YouTube / TikTok 走同一结构后续接入
DAILY_BUDGET = int(CONFIG.get("daily_call_budget") or 150)
DEDUPE_SECONDS = int(CONFIG.get("dedupe_seconds") or 120)

_CACHE = {}


def _budget(kind):
    plan = BUDGETS.get(kind)
    if not plan:
        raise Problem("未知的检索类型。")
    return plan


def _begin(kind, title, question):
    run = {"id": db.uid(), "kind": kind, "title": title[:200], "question": question[:400],
           "state": "running", "started": now(), "steps": [], "queries": [], "cost": 0}
    db.write_run(run)
    return run


def _log(run, note):
    step = dict(note, at=now())
    run["steps"].append(step)
    if isinstance(note.get("cost"), (int, float)):
        run["cost"] = round(run["cost"] + note["cost"], 6)
    db.write_run(run)


def _elapsed(run):
    try:
        return round((datetime.now(timezone.utc) - datetime.fromisoformat(run["started"])).total_seconds(), 1)
    except (KeyError, ValueError, TypeError):
        return None


def _finish(run, state, message=""):
    run["elapsed"] = _elapsed(run)
    run.update(state=state, message=message, ended=now())
    db.write_run(run)
    return run


def _stats(run, dropped=0):
    return {"calls": sum(1 for s in run.get("steps", []) if s.get("state") == "提交中"),
            "elapsed": _elapsed(run), "cost": run.get("cost", 0), "dropped": dropped}


def _client(run):
    token = key("monid")
    if not token:
        raise Problem("请先在接口设置中保存 Monid 密钥。")
    return Client(token, lambda note: _log(run, note))


def _guard():
    used = db.calls_today()
    if used >= DAILY_BUDGET:
        raise Problem(f"今日已提交 {used} 次调用，接近免费额度上限（每天 200 次），为避免超额已停止。"
                      "额度在 00:00 UTC 重置。")


def _call(run, client, action, keyword, parent=None):
    """提交一次上游调用；相同请求在去重窗口内直接复用，避免连点烧额度。"""
    cache_key = (CHANNEL, action, keyword, (parent or {}).get("url") or "")
    stamp = time.monotonic()
    hit = _CACHE.get(cache_key)
    if hit and stamp - hit[0] < DEDUPE_SECONDS:
        _log(run, {"endpoint": f"/free/{CHANNEL}/{action}", "query": keyword, "state": "复用缓存", "cached": True})
        return hit[1]
    _guard()
    items = client.run(CHANNEL, action, keyword, parent)
    _CACHE[cache_key] = (stamp, items)
    return items


def _phrases(text, lenses):
    """把中文话题/问题转成英文检索短语，并按视角追加词缀。"""
    base = writer.query(text)
    phrases = []
    for lens in lenses:
        suffix = LENSES.get(lens, "")
        phrase = (base + " " + suffix).strip()[:200]
        if phrase and phrase not in phrases:
            phrases.append(phrase)
    return phrases


def _gather(run, phrases, comments_budget):
    client = _client(run)
    items = {}
    for phrase in phrases:
        for item in _call(run, client, "search", phrase):
            items.setdefault(item["id"], item)
    posts, dropped_posts = sieve.clean(list(items.values()))
    items = {item["id"]: item for item in posts}
    for parent in sieve.hot(list(items.values()), comments_budget):
        for item in _call(run, client, "comments", "", parent):
            items.setdefault(item["id"], item)
    kept, dropped_more = sieve.clean(list(items.values()))
    dropped = dropped_posts + dropped_more
    if dropped:
        _log(run, {"state": "软广剔除", "dropped": dropped})
    items = {item["id"]: item for item in kept}
    if items:
        db.add_evidence(list(items.values()))
    return items, dropped


def _save(rec):
    with db.db() as c:
        db.put(c, rec)
    return rec


def _support(rows, items):
    """给每条判断补上样本厚度：几个独立来源在支撑它。"""
    for row in rows:
        row["support"] = sources.thickness(row.get("refs"), items)
    return rows


def _board(board, items):
    """统一给四格、线索与专题小结补上样本厚度。"""
    for key in SECTIONS:
        _support(board["sections"].get(key, []), items)
    _support(board["leads"], items)
    _support(board["topic"], items)
    return board


def _changed(previous, sections):
    """本轮修订了哪几格：与上一版逐格比对判断文字。"""
    old = (previous or {}).get("sections") or {}
    return [k for k in SECTIONS
            if [f["text"] for f in sections.get(k, [])] != [f["text"] for f in old.get(k, [])]]


def _scope(run, phrases, plan, dropped):
    """如实记录本轮已查范围：检索词、实际调用次数、预算与剔除条数。"""
    calls = _stats(run, dropped)["calls"]
    return {"queries": list(phrases), "calls": calls, "budget": list(plan), "dropped": dropped,
            "stop": "已用满本轮调用预算" if calls >= sum(plan) else "本轮检索完成"}


def _official(official):
    """补录竞品官方资料：只接受 https 链接与原文摘录。"""
    if not isinstance(official, dict):
        return None
    url = str(official.get("url") or "").strip()
    quote = str(official.get("quote") or "").strip()
    if not url or not quote:
        return None
    item = db.evidence("official_manual", url, url, quote,
                       title=str(official.get("title") or "")[:240],
                       published=None, context="官方资料（手动补录）", discussion=0, source=url)
    if not item:
        raise Problem("补录的官方资料需要 https 链接和原文摘录。")
    db.add_evidence([item])
    return item


def radar(topic, lens="all", raw=False):
    topic = (topic or "").strip()
    if not topic:
        raise Problem("请输入想了解的话题。")
    if lens not in LENSES:
        raise Problem("未知的观察视角。")
    run = _begin("radar", topic, "")
    try:
        searches, comments = _budget("radar")
        phrases = _phrases(topic, [lens])[:searches]
        run["queries"] = phrases
        db.write_run(run)
        items, dropped = _gather(run, phrases, comments)
        if not items:
            _finish(run, "empty", "本轮没有找到可用的原话。")
            raise Problem("本轮没有找到可用的原话。可换个说法或视角再试。")
        model_ready = bool(key("model"))
        if raw or not model_ready:
            rec = {"id": db.uid(), "kind": "signal", "title": topic[:200], "saved": False,
                   "data": {"topic": topic, "lens": lens, "queries": phrases, "cards": [],
                            "raw_only": True, "evidence": sorted(items), "run": run["id"],
                            "created": now(), "stats": _stats(run, dropped)}}
            _save(rec)
            _finish(run, "raw", "未配置模型密钥，本轮只抓取并落库原话。" if not model_ready else "仅抓取原话。")
            return rec, run
        result = writer.signals(topic, items)
        _support(result["cards"], items)
        rec = {"id": db.uid(), "kind": "signal", "title": topic[:200], "saved": False,
               "data": {"topic": topic, "lens": lens, "queries": phrases, "cards": result["cards"],
                        "raw_only": False, "model": result["model"], "template": result["template"],
                        "evidence": sorted(items), "run": run["id"], "created": now(),
                        "stats": _stats(run, dropped)}}
        _save(rec)
        _finish(run, "done", f"生成 {len(result['cards'])} 张信号卡。")
        return rec, run
    except Problem as err:
        if run["state"] == "running":
            _finish(run, "failed", str(err))
        raise


def initial(title, question=""):
    title = (title or "").strip()
    if not title:
        raise Problem("请先写下你的想法。")
    question = (question or title).strip()
    run = _begin("initial", title, question)
    try:
        searches, comments = _budget("initial")
        phrases = _phrases(question, ["complaints", "workaround"])[:searches]
        run["queries"] = phrases
        db.write_run(run)
        items, dropped = _gather(run, phrases, comments)
        if not items:
            _finish(run, "empty", "本轮没有找到可用的原话。")
            raise Problem("本轮没有找到可用的原话。可换个说法再试。")
        board = writer.analyze(title, question, items, sorted(items))
        _board(board, items)
        version = {"v": 1, "created": now(), "question": question, "queries": phrases,
                   "sections": board["sections"], "leads": board["leads"],
                   "model": board["model"], "template": board["template"],
                   "evidence": sorted(items), "note": "首轮建档",
                   "changed": [], "fresh": sorted(items)}
        rec = {"id": db.uid(), "kind": "idea", "title": title[:200], "saved": False,
               "data": {"question": question, "versions": [version], "topics": [],
                        "evidence": sorted(items), "created": now(), "stats": _stats(run, dropped)}}
        _save(rec)
        _finish(run, "done", "已生成 v1 主白板。")
        return rec, run
    except Problem as err:
        if run["state"] == "running":
            _finish(run, "failed", str(err))
        raise


def follow(rid, question, official=None):
    rec = db.record(rid)
    if rec["kind"] != "idea":
        raise Problem("只有想法档案可以继续深挖。")
    question = (question or "").strip()
    if not question:
        raise Problem("请输入想深挖的问题。")
    data = rec["data"]
    data.setdefault("topics", [])
    data.setdefault("versions", [])
    run = _begin("follow", rec["title"], question)
    try:
        searches, comments = _budget("follow")
        phrases = _phrases(question, ["all", "complaints"])[:searches]
        run["queries"] = phrases
        db.write_run(run)
        items, dropped = _gather(run, phrases, comments)
        extra = _official(official)
        if extra:
            items[extra["id"]] = extra
        known = set(data.get("evidence", []))
        fresh = sorted(i for i in items if i not in known)
        scope = _scope(run, phrases, (searches, comments), dropped)
        if not fresh:
            # 连续检索没有新增独立材料：如实停手并留档，不升版本、不编造新判断。
            reason = "本轮没有检索到可用的原话" if not items else "连续检索没有新增独立材料"
            data["topics"].append({"id": db.uid(), "question": question, "created": now(),
                                   "queries": phrases, "category": "other", "summary": [],
                                   "evidence": [], "run": run["id"],
                                   "gaps": [reason + "，主白板保持不变。"],
                                   "scope": dict(scope, stop=reason)})
            _save(rec)
            _finish(run, "empty", reason + "，已记录本轮已查范围。")
            return rec, run
        all_items = db.evidence_map(sorted(known | set(items)))
        board = _board(writer.analyze(rec["title"], question, all_items, fresh), all_items)
        previous = data["versions"][-1] if data.get("versions") else None
        topic_card = {"id": db.uid(), "question": question, "created": now(), "queries": phrases,
                      "category": board["category"], "summary": board["topic"], "evidence": fresh,
                      "run": run["id"], "gaps": board["gaps"], "scope": scope}
        version = {"v": len(data["versions"]) + 1, "created": now(), "question": question,
                   "queries": phrases, "sections": board["sections"], "leads": board["leads"],
                   "model": board["model"], "template": board["template"],
                   "evidence": sorted(all_items), "note": "深挖：" + question[:60],
                   "changed": _changed(previous, board["sections"]), "fresh": fresh}
        data["versions"].append(version)
        data["topics"].append(topic_card)
        data["evidence"] = sorted(known | set(all_items))
        data["stats"] = _stats(run, dropped)
        _save(rec)
        _finish(run, "done", f"新增 {len(fresh)} 条证据，主白板升至 v{version['v']}。")
        return rec, run
    except Problem as err:
        if run["state"] == "running":
            _finish(run, "failed", str(err))
        raise


def reanalyze(rid, question=""):
    """只用已有证据重算，不消耗搜索额度。"""
    rec = db.record(rid)
    if rec["kind"] != "idea":
        raise Problem("只有想法档案可以重算。")
    data = rec["data"]
    items = db.evidence_map(data.get("evidence", []))
    if not items:
        raise Problem("该档案没有可用的证据。")
    question = (question or data.get("question") or rec["title"]).strip()
    run = _begin("reanalyze", rec["title"], question)
    try:
        board = _board(writer.analyze(rec["title"], question, items, []), items)
        previous = data["versions"][-1] if data.get("versions") else None
        version = {"v": len(data["versions"]) + 1, "created": now(), "question": question,
                   "queries": [], "sections": board["sections"], "leads": board["leads"],
                   "model": board["model"], "template": board["template"],
                   "evidence": sorted(items), "note": "基于已有证据重算",
                   "changed": _changed(previous, board["sections"]), "fresh": []}
        data["versions"].append(version)
        _save(rec)
        _finish(run, "done", f"主白板升至 v{version['v']}（未新增检索）。")
        return rec, run
    except Problem as err:
        if run["state"] == "running":
            _finish(run, "failed", str(err))
        raise
