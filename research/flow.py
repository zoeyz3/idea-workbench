"""检索编排：构造检索词、按预算调用渠道适配器、证据去重落库、运行记录与失败降级。

本层只负责“查多少、怎么查、查到后怎么存”，不做展示拼装；原话与链接由接口层按证据编号查库返回。
多渠道平权：config/research.json 里 channels 声明的渠道地位相同，每轮按顺序轮转分配检索词；
某个渠道的工具不可用或非免费时跳过并如实记录，不影响整轮；只有免费额度用尽才整轮停下。
"""
import time
from threading import Lock
from concurrent.futures import Future, ThreadPoolExecutor, wait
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
CHANNELS = tuple(CONFIG.get("channels") or ("reddit",))
TRANSCRIPT_CHANNELS = tuple(CONFIG.get("transcript_channels") or ())
DAILY_BUDGET = int(CONFIG.get("daily_call_budget") or 150)
DEDUPE_SECONDS = int(CONFIG.get("dedupe_seconds") or 120)

_CACHE = {}
_CACHE_LOCK = Lock()
_IN_FLIGHT = {}
_LOG_LOCK = Lock()
_SEARCH_POOL = ThreadPoolExecutor(max_workers=3, thread_name_prefix="channel-search")


class QuotaStop(Problem):
    """今日免费额度用尽：必须整轮停下，不能按渠道降级继续。"""


def _plan(kind):
    plan = BUDGETS.get(kind)
    if not isinstance(plan, dict):
        raise Problem("未知的检索类型。")
    return plan


def _begin(kind, title, question):
    run = {"id": db.uid(), "kind": kind, "title": title[:200], "question": question[:400],
           "state": "running", "started": now(), "steps": [], "queries": [], "cost": 0}
    db.write_run(run)
    return run


def _log(run, note):
    with _LOG_LOCK:
        if note.get("state") == "提交中":
            _guard()
        _write_step(run, note)


def _write_step(run, note):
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
        raise QuotaStop(f"今日已提交 {used} 次调用，接近免费额度上限（每天 200 次），为避免超额已停止。"
                        "额度在 00:00 UTC 重置。")


def _call(run, client, channel, action, keyword, parent=None):
    """提交一次上游调用；相同请求在去重窗口内直接复用，避免连点烧额度。"""
    cache_key = (str(db.DATA), channel, action, keyword, (parent or {}).get("url") or "")
    stamp = time.monotonic()
    with _CACHE_LOCK:
        for k in [k for k, (t, _) in _CACHE.items() if stamp-t >= DEDUPE_SECONDS]:
            del _CACHE[k]
        hit = _CACHE.get(cache_key)
        pending = _IN_FLIGHT.get(cache_key)
        owner = not hit and pending is None
        if owner:
            pending = _IN_FLIGHT[cache_key] = Future()
    if not owner:
        items = hit[1] if hit else pending.result()
        _log(run, {"endpoint": f"/free/{channel}/{action}", "query": keyword, "state":"复用缓存", "cached":True})
        return items
    try:
        _guard()
        items = client.run(channel, action, keyword, parent)
        with _CACHE_LOCK:
            _CACHE[cache_key] = (time.monotonic(), items)
        pending.set_result(items)
        return items
    except Exception as err:
        pending.set_exception(err)
        raise
    finally:
        with _CACHE_LOCK:
            _IN_FLIGHT.pop(cache_key,None)


def _phrase(channel, base, lens):
    if channel == "reddit":
        # reddit 搜索要求每个词都精确匹配，额外视角词（alternative/expensive 等）会压窄召回甚至无匹配；
        # 视角差异交给后续模型分析区分，不在检索词层面强加。
        return base.strip()[:200]
    suffix = LENSES.get(lens, "")
    return (base + " " + suffix.replace(" OR ", " ")).strip()[:200]


def _pairs(text, lenses):
    """把中文话题/问题转成英文检索短语，并按渠道轮转：先让每个渠道各轮到一次。"""
    base = writer.query(text)
    pairs = []
    for lens in lenses:
        for channel in CHANNELS:
            phrase = _phrase(channel, base, lens)
            if phrase and (channel, phrase) not in pairs:
                pairs.append((channel, phrase))
    return pairs


def _fetch(run, client, channel, action, keyword, parent, coverage):
    """调用一次上游；渠道不可用时降级跳过（返回 None），额度用尽则整轮停下。"""
    try:
        return _call(run, client, channel, action, keyword, parent)
    except QuotaStop:
        raise
    except Problem as err:
        _log(run, {"endpoint": f"/free/{channel}/{action}", "state": "渠道跳过",
                   "channel": channel, "reason": str(err)})
        coverage["skipped"].append({"channel": channel, "action": action, "reason": str(err)})
        return None


def _gather(run, pairs, plan, hot_sub=None):
    """按预算检索多个渠道，返回 (证据, 剔除软广条数, 本轮覆盖情况)。"""
    client = _client(run)
    items = {}
    coverage = {"searched": [], "skipped": []}
    searches = []
    for channel, phrase in pairs[:int(plan.get("search") or 0)]:
        hot = channel == "reddit" and hot_sub
        searches.append((channel, _SEARCH_POOL.submit(_fetch, run, client, channel,
                         "hot" if hot else "search", hot_sub if hot else phrase, None, coverage)))
    # Join every started worker before marking this run complete or failed.
    wait([future for _, future in searches])
    for channel, future in searches:
        found = future.result()
        if found is None:
            continue
        if channel not in coverage["searched"]:
            coverage["searched"].append(channel)
        for item in found:
            items.setdefault(item["id"], item)
    posts, dropped = sieve.clean(list(items.values()))
    if hot_sub:
        # Keep the popularity signal with the batch, as engagement changes over time.
        heat = {}
        for post in posts:
            count = post.get("discussion", 0)
            if post["platform"] == "reddit":
                heat[post["source"]] = f"r/{hot_sub} 热门帖" + (f" · {count} 条评论" if count else "")
            elif count >= CONFIG["hot_min_comments"]:
                heat[post["source"]] = f"原视频 · {count} 条评论"
        posts = sorted((p for p in posts if p["source"] in heat),
                       key=lambda p: p["discussion"], reverse=True)
        coverage["heat"] = heat
    items = {item["id"]: item for item in posts}
    ranked = sieve.hot(list(items.values()), len(items) or 1)
    comment_parents = ranked[:int(plan.get("comments") or 0)]
    # 视频类证据额外读字幕：与评论是两类材料，同一条视频两边都取不算重复调用。
    transcript_parents = [p for p in ranked
                          if p.get("platform") in TRANSCRIPT_CHANNELS][:int(plan.get("transcript") or 0)]
    for parent in comment_parents:
        for item in _fetch(run, client, parent.get("platform") or CHANNELS[0], "comments", "", parent, coverage) or []:
            items.setdefault(item["id"], item)
    for parent in transcript_parents:
        for item in _fetch(run, client, parent.get("platform") or CHANNELS[0], "transcript", "", parent, coverage) or []:
            items.setdefault(item["id"], item)
    kept, dropped_more = sieve.clean(list(items.values()))
    dropped += dropped_more
    if dropped:
        _log(run, {"state": "软广剔除", "dropped": dropped})
    items = {item["id"]: item for item in kept}
    if items:
        db.add_evidence(list(items.values()))
    return items, dropped, coverage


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


def _scope(run, phrases, plan, dropped, coverage):
    """如实记录本轮已查范围：检索词、覆盖渠道、实际调用次数、预算与停止原因。"""
    calls = _stats(run, dropped)["calls"]
    total = sum(int(plan.get(k) or 0) for k in ("search", "comments", "transcript"))
    return {"queries": list(phrases), "channels": list(coverage.get("searched") or []),
            "skipped": list(coverage.get("skipped") or []),
            "calls": calls, "budget": dict(plan), "dropped": dropped,
            "stop": "已用满本轮调用预算" if calls >= total else "本轮检索完成"}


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


def radar(topic, lens="all", raw=False, hot_index=None):
    topic = (topic or "").strip()
    subs = CONFIG.get("reddit_subreddits") or []
    popular = type(hot_index) is int or not topic
    if popular and not subs:
        raise Problem("尚未配置热门主题。")
    hot_sub = subs[(hot_index if type(hot_index) is int else 0) % len(subs)] if popular else None
    if popular:
        topic = f"{hot_sub} 热门讨论"
    if lens not in LENSES:
        raise Problem("未知的观察视角。")
    run = _begin("radar", topic, "")
    try:
        plan = _plan("radar")
        if popular:
            pairs = [(ch, hot_sub) for ch in CHANNELS]
        elif raw:  # Raw mode must not invoke a model, even for translation.
            pairs = [(ch, _phrase(ch, topic, lens)) for ch in CHANNELS]
        else:
            pairs = _pairs(topic, [lens])
        pairs = pairs[:int(plan.get("search") or 0)]
        phrases = [phrase for _, phrase in pairs]
        run["queries"] = phrases
        db.write_run(run)
        if hot_sub:
            phrases = [f"r/{hot_sub} · hot" if ch == "reddit" else q for ch, q in pairs]
            run["queries"] = phrases
        items, dropped, coverage = _gather(run, pairs, plan, hot_sub)
        run["channels"] = list(coverage["searched"])
        if not items and not coverage["searched"] and coverage["skipped"]:
            raise Problem("检索渠道不可用：" + coverage["skipped"][0]["reason"])
        if not items:
            if popular:
                _finish(run, "empty", "本轮未找到符合热度条件的材料。")
                raise Problem("这个主题暂未找到符合热度条件的材料，可点「换一批」。")
            _finish(run, "empty", "本轮没有找到可用的原话。")
            raise Problem("本轮没有找到可用的原话。可换个说法或视角再试。")
        model_ready = not raw and bool(key("model"))
        result = None
        reason = "仅抓取原话。" if raw else "尚未配置模型。"
        if not raw and model_ready:
            try:
                result = writer.signals(topic, items)
            except Problem as err:
                reason = str(err)
        if result is None:
            rec = {"id": db.uid(), "kind": "signal", "title": topic[:200], "saved": False,
                   "data": {"topic": topic, "lens": lens, "queries": phrases, "cards": [],
                            "raw_only": True, "analysis_note":reason, "evidence": list(items), "run": run["id"],
                            "coverage": coverage, "created": now(), "stats": _stats(run, dropped)}}
            _save(rec)
            _finish(run, "raw", reason)
            return rec, run
        _support(result["cards"], items)
        rec = {"id": db.uid(), "kind": "signal", "title": topic[:200], "saved": False,
               "data": {"topic": topic, "lens": lens, "queries": phrases, "cards": result["cards"],
                        "raw_only": False, "model": result["model"], "template": result["template"],
                        "evidence": sorted(items), "run": run["id"], "coverage": coverage,
                        "created": now(), "stats": _stats(run, dropped)}}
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
        plan = _plan("initial")
        pairs = _pairs(question, ["complaints", "workaround"])[:int(plan.get("search") or 0)]
        phrases = [phrase for _, phrase in pairs]
        run["queries"] = phrases
        db.write_run(run)
        items, dropped, coverage = _gather(run, pairs, plan)
        run["channels"] = list(coverage["searched"])
        if not items and not coverage["searched"] and coverage["skipped"]:
            raise Problem("检索渠道不可用：" + coverage["skipped"][0]["reason"])
        if not items:
            _finish(run, "empty", "本轮没有找到可用的原话。")
            raise Problem("本轮没有找到可用的原话。可换个说法或视角再试。")
        board = _board(writer.analyze(title, question, items, sorted(items)), items)
        version = {"v": 1, "created": now(), "question": question, "queries": phrases,
                   "sections": board["sections"], "leads": board["leads"],
                   "model": board["model"], "template": board["template"],
                   "evidence": sorted(items), "note": "首轮建档",
                   "changed": [], "fresh": sorted(items), "coverage": coverage}
        rec = {"id": db.uid(), "kind": "idea", "title": title[:200], "saved": False,
               "data": {"question": question, "versions": [version], "topics": [],
                        "evidence": sorted(items), "coverage": coverage,
                        "created": now(), "stats": _stats(run, dropped)}}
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
        plan = _plan("follow")
        pairs = _pairs(question, ["all", "complaints"])[:int(plan.get("search") or 0)]
        phrases = [phrase for _, phrase in pairs]
        run["queries"] = phrases
        db.write_run(run)
        items, dropped, coverage = _gather(run, pairs, plan)
        run["channels"] = list(coverage["searched"])
        extra = _official(official)
        if extra:
            items[extra["id"]] = extra
        known = set(data.get("evidence", []))
        fresh = sorted(i for i in items if i not in known)
        scope = _scope(run, phrases, plan, dropped, coverage)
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
                   "changed": _changed(previous, board["sections"]), "fresh": fresh,
                   "coverage": coverage}
        data["versions"].append(version)
        data["topics"].append(topic_card)
        data["evidence"] = sorted(known | set(all_items))
        data["coverage"] = coverage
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
                   "changed": _changed(previous, board["sections"]), "fresh": [],
                   "coverage": {"searched": [], "skipped": []}}
        data["versions"].append(version)
        _save(rec)
        _finish(run, "done", f"主白板升至 v{version['v']}（未新增检索）。")
        return rec, run
    except Problem as err:
        if run["state"] == "running":
            _finish(run, "failed", str(err))
        raise
