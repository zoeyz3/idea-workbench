"""Optional local search for the standalone MVP. No upstream activity at startup."""
import secrets
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from appkit import Problem, now, request_json
from providers.monid import CHANNELS, HOST, free_price, valid_source
import secrets_local

ADDRESS = "127.0.0.1:8796"
ORIGIN = "http://" + ADDRESS
SESSION = secrets.token_urlsafe(32)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
busy = threading.Lock()


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.headers.get("host") != ADDRESS or (
        request.method != "GET" and (
            request.headers.get("origin") != ORIGIN
            or request.headers.get("x-session-token") != SESSION
            or request.headers.get("content-type") != "application/json"
        )
    ):
        return JSONResponse({"error":"仅支持从本机工作台发起请求"}, 403)
    response = await call_next(request)
    response.headers.update({
        "Cache-Control": "no-store",
        "X-Frame-Options": "DENY",
        "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    })
    return response


@app.get("/")
def home():
    return HTMLResponse((ROOT / 'index.html').read_text('utf-8').replace(
        '<head>', '<head><meta name="session" content="' + SESSION + '">', 1))


def fetch(token, platform, action, body):
    target = {"provider":"sft", "endpoint":f"/free/{platform}/{action}"}
    info = request_json(HOST, "/v1/inspect", token, target)
    if not free_price(info.get('price')):
        raise Problem("无法确认免费，已停止。")
    result = request_json(HOST, "/v1/run", token, {
        **target, "input":{"body":body}, "maxCost":0, "idempotencyKey":secrets.token_hex(16)
    })
    run = result.get("runId") or result.get("id")
    deadline = time.monotonic() + 90
    while result.get("status") in ("PENDING","QUEUED","STARTING","RUNNING","IN_PROGRESS","SUBMITTED",None):
        if not run or time.monotonic() > deadline:
            raise Problem("任务还未完成，请稍后查看 Monid 记录。")
        time.sleep(2)
        result = request_json(HOST, "/v1/runs/" + quote(str(run), safe=""), token)
    if result.get("status") not in ("COMPLETED","SUCCEEDED") or (result.get("providerResponse") or {}).get("httpStatus",200) >= 400:
        raise Problem("未取得结果，请核对 Monid 调用记录。")
    name = "comments" if action == "comments" else "posts" if platform == "reddit" else "videos"
    rows = (result.get('output') or {}).get(name)
    if not isinstance(rows,list):
        raise Problem("返回格式有变化，已停止。")
    return [x for x in rows[:body["limit"]] if isinstance(x,dict)]


def date(t):
    try:
        return datetime.fromisoformat(str(t).replace("Z","+00:00")).astimezone(timezone.utc).isoformat()
    except (ValueError, OverflowError, OSError):
        return None


def count(row, name):
    n = row.get(name)
    return n if type(n) is int else None


def text(row, name):
    t = row.get(name)
    return t[:6000] if isinstance(t,str) else ""


@lru_cache(maxsize=300)
def source(platform, url):
    return secrets.token_hex(16)


def search(token, platform, query):
    args = {"query":query, "limit":10}
    if platform != "youtube":
        args["postedWithin"] = "this-month"
    try:
        rows = fetch(token, platform, "search", args)
        items = {}
        for r in rows:
            url = text(r, "url")
            if not valid_source(platform,url):
                continue
            key = source(platform, url)
            items[key] = dict(key=key, platform=platform, url=url, at=now(), postedAt=date(r.get("postedAt")),
                              title=text(r,"title"), caption=text(r,"text"), total=count(r,"comments"),
                              **{k:count(r,k) for k in ("views","likes","shares")})
        return {"platform":platform,"items":list(items.values())}
    except Problem as exc:
        return {"platform":platform,"items":[],"error":str(exc)}


def comments(token, platform, url):
    rows = fetch(token,platform,"comments",{"post" if platform=="reddit" else "video":url,"limit":20})
    return [dict(text=text(r,"text"), likes=count(r,"likes"), replies=count(r,"replies"),
                 postedAt=date(r.get("postedAt"))) for r in rows]


@app.post("/collect")
def collect(payload: dict):
    if not busy.acquire(blocking=False):
        return {"error":"上一轮还在采集，请稍等。"}
    try:
        query = text(payload,"q").strip()
        p, url = payload.get('platform'), text(payload,'url')
        if query and len(query)<=100:
            token = secrets_local.key("monid")
            if not token:
                raise Problem("请先在原工作台设置中保存 Monid 密钥。")
            with ThreadPoolExecutor(max_workers=3) as pool:
                groups = list(pool.map(lambda name:search(token,name,query), CHANNELS))
            return {"groups":groups}
        if p in CHANNELS and valid_source(p,url) and payload.get('key') == source(p,url):
            token = secrets_local.key("monid")
            if not token:
                raise Problem("未找到工作台的 Monid 密钥。")
            return {"comments":comments(token,p,url)}
        raise Problem("请检查关键词，或重新搜索后选择视频。")
    except Problem as exc:
        return {"error":str(exc)}
    except Exception:
        return {"error":"采集异常，请先核对 Monid 记录，未自动重试。"}
    finally:
        busy.release()


if __name__ == '__main__':
    uvicorn.run(app,host="127.0.0.1",port=8796,access_log=False)
