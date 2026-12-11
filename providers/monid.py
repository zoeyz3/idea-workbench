import re
import time
from urllib.parse import quote, urlsplit
from appkit import CONFIG, Problem, https, request_json
from storage.db import evidence

HOST = "https://api.monid.ai"
CHANNELS = ("reddit","youtube","tiktok")
DOMAINS = {"reddit":("reddit.com","redd.it"),"youtube":("youtube.com","youtu.be"),"tiktok":("tiktok.com",)}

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
        self.providers = {}

    def provider(self, channel, action):
        endpoint = f"/free/{channel}/{action}"
        if endpoint not in self.providers:
            for query in (f"{channel} {action} free", f"{channel} {action}"):
                data = request_json(HOST, "/v1/discover", self.token, {"query": query, "limit": 20})
                for row in data.get("results", []):
                    for option in [row, *(row.get("alternatives") or [])]:
                        if option.get("endpoint") == endpoint and row.get("provider"):
                            self.providers[endpoint] = row["provider"]
                            break
                if endpoint in self.providers:
                    break
        if endpoint not in self.providers:
            raise Problem(f"该账户的工具目录未返回 {endpoint}。")
        return self.providers[endpoint], endpoint

    def _submit(self, endpoint, provider, args, keyword, parent, extra=None):
        """提交任务、轮询到结束并记录，返回原始结果。"""
        note = {"endpoint": endpoint, "query": keyword if not parent else "", "state": "提交中"}
        if extra:
            note.update(extra)
        self.log(note)
        result = request_json(HOST, "/v1/run", self.token, {"provider": provider, "endpoint": endpoint, "input": args})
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
        note.update(state=result.get("status") or "已返回", cost=result.get("cost"))
        self.log(note)
        if result.get("status") in ("FAILED", "BLOCKED", "TIMED_OUT", "CANCELLED", "CANCELED") or (result.get("providerResponse") or {}).get("httpStatus", 200) >= 400:
            raise Problem("上游任务失败或额度受限，请查看本轮记录。")
        return result

    def run(self, channel, action, keyword, parent=None):
        if channel not in CHANNELS or action not in ("search", "comments", "transcript"):
            raise Problem("不支持该操作。")
        if channel == "reddit" and action == "search":
            return self._reddit_browse(keyword)
        provider, endpoint = self.provider(channel, action)
        info = request_json(HOST, "/v1/inspect", self.token, {"provider": provider, "endpoint": endpoint})
        if not free_price(info.get("price")):
            raise Problem(f"未能确认 {endpoint} 单价为零，已停止。")
        args = make_input(info, action, keyword, parent)
        result = self._submit(endpoint, provider, args, keyword, parent)
        return extract(channel, action, result.get("output"), parent)

    def _reddit_browse(self, keyword):
        """免费 Reddit 关键词检索工具已被上游下架（/free/reddit/search 返回 404），
        改为浏览 config.reddit_subreddits 中相关版块的近期帖子作为兜底。"""
        subs = list(CONFIG.get("reddit_subreddits") or [])
        if not subs:
            raise Problem("Reddit 免费关键词检索已失效，且未配置备用版块（config 里的 reddit_subreddits）。")
        provider, endpoint = self.provider("reddit", "subreddit-posts")
        info = request_json(HOST, "/v1/inspect", self.token, {"provider": provider, "endpoint": endpoint})
        if not free_price(info.get("price")):
            raise Problem(f"未能确认 {endpoint} 单价为零，已停止。")
        collected = {}
        for sub in subs:
            args = make_input(info, "search", keyword, None, {"subreddit": sub})
            body = args.setdefault("body", {})
            for drop in ("query", "q", "keyword", "search"):
                body.pop(drop, None)
            try:
                result = self._submit(endpoint, provider, args, keyword, None, {"subreddit": sub})
            except Problem:
                continue  # 单个版块失败不影响其余
            if result.get("status") in ("FAILED", "BLOCKED", "TIMED_OUT", "CANCELLED", "CANCELED"):
                continue
            for item in extract("reddit", "search", result.get("output"), None):
                collected[item["id"]] = item
            if len(collected) >= 12:
                break
        if not collected:
            raise Problem("Reddit 免费关键词检索已失效，备用版块也未取得结果。")
        return list(collected.values())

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
            url="https://www.youtube.com/watch?v="+external
        if not valid_source(channel,url) and parent:
            url=parent["url"]
        if not valid_source(channel,url):
            continue
        fields = {"search":("selftext","description","desc","caption","title","text"),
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
                if isinstance(v, int) and v >= 0:
                    return v
            return 0
        item=evidence(channel,external or url,url,words,title=str(row.get("title") or (parent or {}).get("title") or "")[:240],
                      published=row.get("created_utc") or row.get("createdUtc") or row.get("publishedAt") or row.get("create_time") or row.get("postedAt"),
                      context=str(row.get("subreddit") or row.get("channelTitle") or "")[:160],
                      discussion=_num("num_comments","numComments","commentCount","comments"),
                      source=(parent or {}).get("source") or url.split("#")[0].split("&t=")[0])
        if item: results[item["id"]]=item
        if len(results)>=20: break
    return list(results.values())
