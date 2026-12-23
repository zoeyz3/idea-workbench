import re
import time
from urllib.parse import quote, urlsplit
from appkit import CONFIG, Problem, https, request_json
from storage.db import evidence

HOST = "https://api.monid.ai"
CHANNELS = ("reddit","youtube","tiktok")
DOMAINS = {"reddit":("reddit.com","redd.it"),"youtube":("youtube.com","youtu.be"),"tiktok":("tiktok.com",)}

# Only the desktop's separately confirmed single fetch may use these caps.
TRENDS = {
    "reddit": ("Reddit 全站热帖", "everyinfra", "/reddit/trending_posts", {"body": {}}, 0.000556),
    "youtube": ("YouTube 热门 Shorts", "scrapecreators", "/youtube/trending-shorts", {"queryParams": {}}, 0.00188),
    "tiktok": ("TikTok 热门推荐", "litescrape", "/tiktok/trending-feed", {"queryParams": {"count": 10}}, 0.00015),
}

def valid_source(channel,url):
    if not https(url):
        return False
    host = urlsplit(url).hostname
    return any(host == root or host.endswith("."+root) for root in DOMAINS[channel])

def free_price(price):
    def zero(amount):
        if isinstance(amount,dict):
            amount = amount.get("value")
        return type(amount) in (int,float) and amount == 0
    return isinstance(price,dict) and price.get("type") in ("PER_CALL","PER_RESULT") and zero(price.get("amount")) and (
        price.get("flatFee") is None or zero(price["flatFee"])) and not any(price.get(k) for k in ("tiers","variants"))

def make_input(detail, action, keyword, parent, extra=None):
    schema = detail.get("input") or {"body":detail.get("inputSchema") or {}}
    known = {"q":keyword,"query":keyword,"keyword":keyword,"keywords":keyword,"search":keyword,
             "searchquery":keyword,"searchterm":keyword,"searchterms":[keyword],
             "limit":5,"maxresults":5,"maxitems":5,"count":5}
    if extra:
        known.update(extra)
    if parent:
        known.update({k:parent["url"] for k in ("url","link","posturl","videourl","permalink","video","post")})
        known.update({k:parent["external"] for k in ("id","postid","videoid","awemeid","submissionid")})
    result = {}
    meaningful = False
    for location in ("queryParams","pathParams","body"):
        spec = schema.get(location)
        if not isinstance(spec,dict):
            continue
        fields = spec.get("properties",spec)
        args = {}
        for name, rule in fields.items():
            normalized = re.sub("[^a-z0-9]","",name.lower())
            if normalized in known:
                value = known[normalized]
                if isinstance(rule,dict):
                    if rule.get("type")=="array" and not isinstance(value,list):
                        value=[value]
                    if rule.get("type")=="string" and isinstance(value,int):
                        value=str(value)
                args[name] = value
                if normalized not in ("limit","maxresults","maxitems","count"):
                    meaningful=True
            elif name in (spec.get("required") or []) or (isinstance(rule,dict) and rule.get("required") is True):
                if not isinstance(rule,dict) or "default" not in rule:
                    raise Problem(f"工具需要额外参数 {name}，请更新渠道适配器。")
        if args:
            result[location]=args
    if not meaningful:
        raise Problem("当前工具的输入结构尚未适配，已在执行前停止。")
    return result

class Client:
    def __init__(self, token, log):
        self.token = token
        self.log = log
    def _submit(self, endpoint, provider, args, keyword, parent, extra=None, *, max_cost=0):
        """提交任务、轮询到结束并记录，返回原始结果。"""
        note = {"endpoint": endpoint, "query": keyword if not parent else "", "state": "提交中"}
        if max_cost:
            note.update(provider=provider, maxCost=max_cost)
        if extra:
            note.update(extra)
        self.log(note)
        result = request_json(HOST, "/v1/run", self.token, {
            "provider":provider, "endpoint":endpoint, "input":args,
            "maxCost":max_cost
        })
        runid = result.get("runId") or result.get("id")
        if runid:
            note.update(runId=runid, state="等待结果")
            self.log(note)
        deadline = time.monotonic() + 110
        while result.get("status") not in ("COMPLETED", "SUCCEEDED", "FAILED", "BLOCKED", "TIMED_OUT", "CANCELLED", "CANCELED") and result.get("output") is None:
            if not runid or time.monotonic() > deadline:
                raise Problem("供应商尚未结束或未提供运行号。请保留记录并核对原任务。")
            time.sleep(2)
            result = request_json(HOST, "/v1/runs/" + quote(str(runid), safe=""), self.token)
        cost = result.get("cost")
        if isinstance(cost,dict) and cost.get("currency")=="USD":
            cost = cost.get("value")
        note.update(state=result.get("status") or "已返回", cost=cost)
        self.log(note)
        if result.get("status") in ("FAILED", "BLOCKED", "TIMED_OUT", "CANCELLED", "CANCELED") or (result.get("providerResponse") or {}).get("httpStatus", 200) >= 400:
            raise Problem("上游任务失败或额度受限，请查看本轮记录。")
        return result

    def trending(self, channel):
        label, provider, endpoint, args, cap = TRENDS[channel]
        detail = request_json(HOST, "/v1/inspect", self.token, {"provider":provider, "endpoint":endpoint})
        price = detail.get("price")
        if (not isinstance(price, dict) or price.get("type") != "PER_CALL"
                or price.get("amount") != {"value":cap, "currency":"USD"}
                or set(price) - {"type","amount","notes"}
                or detail.get("provider", provider) != provider or detail.get("endpoint", endpoint) != endpoint):
            raise Problem("热门接口或报价已变化，未提交付费请求。")
        result = self._submit(endpoint, provider, args, label, None, max_cost=cap)
        return extract(channel, "search", result.get("output"))

    def run(self, channel, action, keyword, parent=None):
        if channel not in CHANNELS or action not in ("search", "explore", "comments", "transcript"):
            raise Problem("不支持该操作。")
        if channel == "reddit" and action == "search":
            return self._reddit_search(keyword)
        extra = None
        if action == "explore":
            action = "search"
            extra = {"reddit":{"sort":"comments","postedwithin":"this-month"},
                     "tiktok":{"sortby":"most-liked","postedwithin":"this-month"}}.get(channel)
        provider, endpoint = "sft", f"/free/{channel}/{action}"
        info = request_json(HOST, "/v1/inspect", self.token, {"provider": provider, "endpoint": endpoint})
        if not free_price(info.get("price")):
            raise Problem(f"未能确认 {endpoint} 单价为零，已停止。")
        args = make_input(info, action, keyword, parent, extra)
        result = self._submit(endpoint, provider, args, keyword, parent)
        return extract(channel, action, result.get("output"), parent)

    def _reddit_search(self, keyword):
        """reddit 关键词搜索：全时段精确搜索，无匹配时改用更短关键词重试。

        上游约定：帖子需包含查询的每个词（常见词不计数、OR 不扩宽），且默认只查过去一个月，
        因此放宽到 all-time，并把过长查询精简为前 3 个词，避免「词太多→无匹配」。
        """
        info = request_json(HOST, "/v1/inspect", self.token, {"provider": "sft", "endpoint": "/free/reddit/search"})
        if not free_price(info.get("price")):
            raise Problem("未能确认 /free/reddit/search 单价为零，已停止。")
        words = [w for w in keyword.split() if w.strip()]
        queries = [keyword]
        if len(words) > 3:
            shorter = " ".join(words[:3])
            if shorter != keyword:
                queries.append(shorter)
        last = None
        for q in queries:
            try:
                args = make_input(info, "search", q, None, {"postedwithin": "all-time"})
                result = self._submit("/free/reddit/search", "sft", args, q, None)
                items = extract("reddit", "search", result.get("output"))
                if items:
                    return items
            except Problem as err:
                last = err
        if last is not None:
            raise last
        raise Problem("Reddit 搜索无结果，可换个更短的关键词再试。")

def extract(channel, action, output, parent=None):
    rows=[]
    def walk(node):
        if isinstance(node,list):
            for child in node: walk(child)
        elif isinstance(node,dict):
            rows.append(node)
            for child in node.values():
                if isinstance(child,(dict,list)): walk(child)
    walk(output)
    results={}
    for row in rows:
        external = row.get("id") or row.get("videoId") or row.get("aweme_id") or row.get("comment_id") or row.get("cid")
        if isinstance(external,dict):
            external=external.get("videoId")
        url=row.get("permalink") or row.get("webVideoUrl") or row.get("share_url") or row.get("url")
        if channel=="reddit" and isinstance(url,str) and url.startswith("/r/"):
            url="https://www.reddit.com"+url
        if not valid_source(channel,url) and channel=="youtube" and action=="search" and re.fullmatch(r"[\w-]{11}",str(external)):
            url="https://www.youtube.com/watch?v="+str(external)
        if channel=="tiktok" and action=="search" and not valid_source(channel,url):
            author = row.get("author")
            handle = (author.get("uniqueId") or author.get("unique_id")) if isinstance(author,dict) else None
            if (isinstance(handle,str) and re.fullmatch(r"[A-Za-z0-9_.]{1,40}",handle)
                    and re.fullmatch(r"[0-9]{15,22}", str(external)) and row.get("desc")):
                url=f"https://www.tiktok.com/@{handle}/video/{external}"
        if not valid_source(channel,url) and parent:
            url=parent["url"]
        if not valid_source(channel,url):
            continue
        fields = {"search":("selftext","description","desc","caption","text","title"),
                  "comments":("body","textDisplay","textOriginal","text","comment"),
                  "transcript":("text","transcript","content")}[action]
        words=next((row[k] for k in fields if isinstance(row.get(k),str) and row[k].strip()),None)
        if not words or words in ("[removed]","[deleted]") or any(term in words.lower() for term in CONFIG["exclude"]):
            continue
        start=row.get("start") or row.get("startTime")
        if action=="transcript" and channel=="youtube" and isinstance(start,(int,float)) and start>=0:
            url+=("&" if "?" in url else "?")+"t="+str(int(start))
        def _num(*keys):
            for k in keys:
                v = row.get(k)
                if v is None:
                    stats = row.get("statistics") or row.get("stats")
                    if isinstance(stats, dict):
                        v = stats.get(k)
                if isinstance(v, str) and v.isascii() and v.isdigit() and len(v) <= 18:
                    v = int(v)
                if type(v) is int and v >= 0:
                    return v
            return None  # Unknown counts must not be treated as confirmed zero.
        item=evidence(channel,external or url,url,words,evidence_type=action,title=str(row.get("title") or (parent or {}).get("title") or "")[:240],
                      published=row.get("created_utc") or row.get("createdUtc") or row.get("publishedAt") or row.get("create_time") or row.get("postedAt") or row.get("posted_at") or row.get("publishDate"),
                      context=str(row.get("subreddit") or row.get("community") or row.get("channelTitle") or "")[:160],
                      discussion=_num("num_comments","numComments","commentCount","comment_count","commentCountInt","comments"),
                      source=(parent or {}).get("source") or url.split("#")[0].split("&t=")[0])
        if item: results[item["id"]]=item
        if len(results)>=20: break
    return list(results.values())
