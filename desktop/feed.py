"""Collect once, then cache traceable product cards separately from raw evidence."""
import re
from urllib.parse import parse_qs, urlsplit

import accounts
import secrets_local
from appkit import Problem, now
from desktop import store
from models import writer
from research import flow, filter as sieve
from storage import db


def post_key(url):
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    path = parts.path.rstrip("/")
    if host.endswith("youtube.com") and path == "/watch":
        return "youtube", parse_qs(parts.query).get("v", [url])[0]
    if host == "youtu.be":
        return "youtube", path.lstrip("/")
    if host.endswith("reddit.com"):
        match = re.search(r"/comments/([^/]+)", path)
        if match:
            return "reddit", match[1]
    return host, path


def fresh_posts(samples, previous):
    links = {post_key(url) for url in samples}
    quotes = set()
    for row in previous:
        links.add(post_key(row["url"]))
        quotes.add(" ".join((row.get("caption") or row.get("title") or "").split()).casefold())

    def accept(item):
        link = post_key(item["url"])
        text = " ".join(item["quote"].split()).casefold()
        if link in links or (len(text) >= 16 and text in quotes):
            return False
        links.add(link)
        quotes.add(text)
        return True
    return accept


def leads_for(ui):
    # UI text and Agent imports are never used as seeds. Only look up terms
    # extracted from cited public posts during previous discovery runs.
    index = store.get("public-phrases", {})
    # Some older bookmarks contain a whole trip. They cannot identify a
    # specific card, and must neither block refill nor seed every card in it.
    def card_ids(key):
        values = ui.get(key)
        return {v for v in values if type(v) is int and v >= 0} if isinstance(values, list) else set()
    saved, skipped = card_ids("saved"), card_ids("skip")
    related, interests = [], []
    for age, trip in enumerate(reversed(ui.get("trips", []))):
        if trip.get("scoped") or trip.get("raw"):
            continue
        cards = trip.get("cards", [])
        rows = trip.get("rows", [])
        for i, (card_id, phrases) in enumerate(zip(trip.get("ids", []), index.get(trip.get("rid"), []))):
            if type(card_id) is not int or card_id < 0 or not phrases or card_id in skipped or (card_id not in saved and age >= 10):
                continue
            # Earlier versions indexed generic phrases even for seller cards.
            if i < len(cards):
                card = cards[i]
                if any(sieve.MERCHANT.search(str(card.get(k) or "")) for k in ("area","scene","headline","text","pitch")):
                    continue
                if any(sieve.merchant_post(rows[j]) for j in card.get("indices", []) if 0 <= j < len(rows)):
                    continue
            (interests if card_id in saved else related).extend(phrases)
    pinned = set(interests)
    return dict(related=[q for q in related if q not in pinned], interests=interests,
                recent=store.get("recent-searches", []))


def screen_for(name):
    def screen(topic, posts, budget):
        def check_access():
            if accounts.current() != name or not enabled(name):
                raise Problem("接入设置已变化，已停止筛选。")
        check_access()
        # The model sees excerpts and whether a comment request is possible,
        # never the popularity order, likes, or a list of URLs to call.
        fingerprint = [(post["id"], post.get("title"), post.get("context"),
                        post.get("published"), post.get("discussion") != 0) for post in posts]
        signature = "screen:" + db.digest(writer.model_settings(), writer.SCREEN_PROMPT,
                                           topic, budget, fingerprint)
        cached = store.get(signature)
        if cached is not None:
            return cached
        result = writer.screen_posts(topic, posts, budget)
        check_access()
        with db.db() as c:
            store.put(c,signature,result)
        return result
    return screen


def next_batch(args, progress=None, *, direct=False, screen=None):
    channel = args.get("channel", "")
    if channel and channel not in flow.CHANNELS:
        raise Problem("未知的检索平台。")
    # Only reuse a topic previously submitted to Monid. Never send a local
    # filter, imported title, draft or an Agent's analysis as a search query.
    topic = ""
    data = {}
    previous = args.get("batch")
    if previous:
        record = db.record(previous)
        data = record["data"]
        if record["kind"] == "signal" and data.get("source"):
            data = db.record(data["source"])["data"]
        topic = data.get("discovery_topic", "")
    cursor = "feed:" + db.digest(topic, channel)
    step = store.get(cursor, 1 if data.get("discovery_topic") == "" else 0)
    ui = store.get("ui", {})
    rows = (row for trip in ui.get("trips", []) for row in trip["rows"])
    accept = fresh_posts(args.get("samples", []), rows)
    # Rotate short terms instead of repeating a cached first page. This also
    # works with endpoints which do not expose pagination.
    if topic:
        terms = ("痛点", "替代", "手动", "求推荐", "太贵", "麻烦") if re.search("[一-鿿]", topic) else (
            "problem", "alternative", "manually", "recommend", "expensive", "frustrating")
        suffix = terms[step % len(terms)]
    else:
        suffix = ""
    leads = leads_for(ui) if not topic and not direct else None
    rec, run = flow.radar(topic, leads=leads, direct=direct, screen=screen, raw=True, hot_index=None if topic else step,
                          channel=channel, accept_post=accept, suffix=suffix, progress=progress)
    with db.db() as c:
        if not direct:
            store.put(c, cursor, step + 1)
        if leads:
            store.put(c, "recent-searches", (leads["recent"] + run["queries"])[-12:])
    if not rec:
        return {"empty": True, "reason": run["message"]}
    rec["sources"] = db.evidence_map(rec["data"]["evidence"])
    return {"record": rec}


def discovery(name, args, progress, *, direct=False):
    if args.get("raw_id"):
        raw = db.record(args["raw_id"])
        if raw["kind"] != "signal" or not raw["data"].get("raw_only"):
            raise Problem("请选择一批原文。")
    elif "q" in args and args["q"].strip():
        topic = args["q"].strip()
        raw, _ = flow.radar(topic, raw=True, channel=args.get("channel",""), progress=progress,
                            screen=screen_for(name))
    else:
        result = next_batch(args, progress, direct=direct, screen=screen_for(name))
        if result.get("empty"):
            return result
        raw = result["record"]
    items = raw.get("sources") or db.evidence_map(raw["data"]["evidence"])
    if not items:
        raise Problem("这批资料没有可用原文。")
    coverage = raw["data"].get("coverage", {})
    if coverage.get("screen_error") and not args.get("raw_id"):
        return {"failed":"原帖筛选失败，未读取评论。"+coverage["screen_error"], "raw_id":raw["id"]}
    # Opening a stored raw batch for analysis must never make new Monid requests.
    selected = flow.screened_items(items, coverage)
    if not selected:
        return {"empty":True, "reason":"这批没有发现具体需求，已跳过评论和提炼。", "raw_id":raw["id"]}
    progress("正在提炼产品机会")
    # An account or API preference change invalidates a pending model call.
    if accounts.current() != name or not enabled(name):
        raise Problem("接入设置已变化，原文已保存，本次停止分析。")
    scenes = coverage.get("scenes")
    cache_topic = [raw["title"], scenes, "diverse-topics-v3"] if scenes else raw["title"]
    signature = "product:" + db.digest(writer.model_settings(),writer.SIGNAL_PROMPT,cache_topic,sorted(items),sorted(selected))
    cached = store.get(signature)
    if cached == "empty":
        return {"empty":True,"reason":"这批资料已核对，没有新的产品机会。","raw_id":raw["id"],"cached":True}
    if cached:
        rec = db.record(cached)
    else:
        try:
            result = writer.signals(raw["title"], selected, product=True, scenes=scenes)
        except Problem as exc:
            return {"failed":str(exc), "raw_id":raw["id"]}
        if not result["cards"]:
            with db.db() as c:
                store.put(c,signature,"empty")
            return {"empty":True,"reason":"这批原文没有足够明确的产品机会。","raw_id":raw["id"]}
        flow._support(result["cards"],items)
        result.update(source=raw["id"],created=now(),evidence=list(items),raw_only=False,
                      discovery_topic=raw["data"].get("discovery_topic",""),product=True,
                      coverage=raw["data"].get("coverage",{}))
        title = raw["title"]
        if scenes:
            labels = list(dict.fromkeys(card["scene"] for card in result["cards"]))
            title = " · ".join(labels[:3])
            if raw["data"]["coverage"].get("trend"):
                title = raw["title"] + " · " + title
        rec = dict(id=db.uid(),kind="signal",title=title,saved=False,data=result)
        index = None
        if scenes and raw["data"].get("run"):
            index = store.get("public-phrases", {})
            index[rec["id"]] = [card["queries"] for card in result["cards"]]
        with db.db() as c:
            db.put(c,rec)
            store.put(c,signature,rec["id"])
            if index:
                store.put(c, "public-phrases", index)
    rec["sources"] = items
    return {"record":rec, "cached":bool(cached)}


def enabled(name):
    config = store.get("discovery", {})
    return (accounts.access(name)==("api","monid") and
            config.get("model")==writer.model_settings() and
            all((secrets_local.local_status() or {}).values()))
