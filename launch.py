"""本地工作台服务入口：只监听 127.0.0.1，校验 Host / Origin / 会话令牌，托管 ui/ 静态界面。

密钥只在本进程内从 macOS 钥匙串读取，绝不进入前端、日志或导出文件。
"""
import json
import secrets
import socket
import threading
import webbrowser
from pathlib import Path
from models import writer
from research import workspace
from appkit import request_json
from starlette.concurrency import run_in_threadpool
import asyncio
from weakref import WeakValueDictionary

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import secrets_local
from appkit import CONFIG, ROOT, SECTIONS, Problem
from research import flow
from storage import db

UI = ROOT / "ui"
TOKEN = secrets.token_urlsafe(24)


def _port():
    for port in range(8765, 8785):
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise SystemExit("找不到可用端口，请先关闭占用 8765-8784 的程序。")


PORT = _port()
HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
ORIGINS = {f"http://{host}" for host in HOSTS}

app = FastAPI(title="产品灵感工作台", docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.headers.get("host", "") not in HOSTS:
        return JSONResponse({"error": "仅允许本机访问。"}, status_code=403)
    origin = request.headers.get("origin")
    if origin and origin not in ORIGINS:
        return JSONResponse({"error": "已拦截跨站请求。"}, status_code=403)
    if request.url.path.startswith("/api/") and request.headers.get("x-session-token") != TOKEN:
        return JSONResponse({"error": "会话令牌无效，请从启动器重新打开工作台。"}, status_code=403)
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        # 本地界面迭代频繁，禁用缓存，避免浏览器沿用旧 JS/CSS 导致界面行为异常。
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


def run(fn, *args):
    try:
        return JSONResponse(fn(*args))
    except Problem as err:
        return JSONResponse({"error": str(err)}, status_code=400)
    except Exception:
        return JSONResponse({"error": "本机服务出现未预期的错误，请查看运行记录。"}, status_code=500)


async def body(request: Request):
    try:
        data = await request.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def refs_of(data):
    ids = set(data.get("evidence", []) or [])
    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("refs", "evidence") and isinstance(value, list):
                    ids.update(i for i in value if isinstance(i, str))
                else:
                    walk(value)
        elif isinstance(node, list):
            for child in node:
                walk(child)
    walk(data)
    return sorted(ids)


def bundle(rec):
    return {"record": rec, "evidence": db.evidence_map(refs_of(rec["data"]))}


MONID = "https://api.monid.ai"
# 上游免费额度（见 appkit.py 429 文案）：每小时 50 次、每天 200 次，00:00 UTC 重置。
MONID_LIMITS = {"hourly": 50, "daily": 200}


def _local_quota():
    today = db.calls_today()
    return {"today_used": today, "hour_used": db.calls_past_hour(),
            "daily": MONID_LIMITS["daily"], "hourly": MONID_LIMITS["hourly"],
            "remaining": max(0, MONID_LIMITS["daily"] - today), "cost": None, "source": "local"}


def quota():
    """真实额度余额：优先上游 /v1/usage，失败时降级本地统计。"""
    token = secrets_local.key("monid")
    if token:
        try:
            usage = request_json(MONID, "/v1/usage", token)
            series = (usage.get("series") or {}).get("runs") or []
            today = int(series[-1]) if series else 0
            return {"today_used": today, "hour_used": db.calls_past_hour(),
                    "daily": MONID_LIMITS["daily"], "hourly": MONID_LIMITS["hourly"],
                    "remaining": max(0, MONID_LIMITS["daily"] - today),
                    "cost": (usage.get("totals") or {}).get("cost", 0), "source": "remote"}
        except Problem:
            pass
    return _local_quota()


def status():
    keys = {}
    for name in secrets_local.NAMES:
        try:
            keys[name] = bool(secrets_local.key(name))
        except Problem:
            keys[name] = False
    return {"keys": keys, "sections": SECTIONS, "lenses": CONFIG["lenses"], "model": CONFIG["model"],
            "channels": list(flow.CHANNELS), "records": db.listing(), "runs": db.runs()[:12],
            "quota": _local_quota()}


@app.get("/api/status")
def api_status():
    return run(status)


@app.get("/api/quota")
async def api_quota():
    return await run_in_threadpool(run, quota)


@app.post("/api/keys")
async def api_save_key(request: Request):
    data = await body(request)
    return await run_in_threadpool(run,lambda: (secrets_local.save(str(data.get("name") or ""), str(data.get("value") or "")), {"ok": True})[1])


@app.delete("/api/keys/{name}")
def api_forget_key(name: str):
    return run(lambda: (secrets_local.forget(name), {"ok": True})[1])


@app.post("/api/radar")
async def api_radar(request: Request):
    data = await body(request)
    def task():
        rec, run_record = flow.radar(str(data.get("topic") or ""), str(data.get("lens") or "all"),
                                     bool(data.get("raw")), data.get("hotIndex"))
        return dict(bundle(rec), run=run_record)
    return await run_in_threadpool(run, task)


@app.post("/api/idea")
async def api_idea(request: Request):
    data = await body(request)
    def task():
        rec, run_record = flow.initial(str(data.get("title") or ""), str(data.get("question") or ""))
        return dict(bundle(rec), run=run_record)
    return await run_in_threadpool(run, task)


@app.post("/api/follow")
async def api_follow(request: Request):
    data = await body(request)
    def task():
        rec, run_record = flow.follow(str(data.get("id") or ""), str(data.get("question") or ""), data.get("official"))
        return dict(bundle(rec), run=run_record)
    return await run_in_threadpool(run, task)


@app.post("/api/reanalyze")
async def api_reanalyze(request: Request):
    data = await body(request)
    def task():
        rec, run_record = flow.reanalyze(str(data.get("id") or ""), str(data.get("question") or ""))
        return dict(bundle(rec), run=run_record)
    return await run_in_threadpool(run, task)


@app.get("/api/records")
def api_records():
    return run(db.listing)


@app.get("/api/records/{rid}")
def api_record(rid: str):
    return run(lambda: bundle(db.record(rid)))


@app.post("/api/records/{rid}/flag")
async def api_flag(rid: str, request: Request):
    data = await body(request)
    return run(lambda: (db.flag(rid, bool(data.get("saved"))), {"ok": True})[1])


@app.delete("/api/records/{rid}")
def api_drop(rid: str):
    return run(lambda: (db.drop(rid), {"ok": True})[1])


@app.get("/api/backup")
def api_backup():
    def task():
        return JSONResponse(db.backup(), headers={
            "Content-Disposition": 'attachment; filename="idea-workbench-backup.json"'})
    try:
        return task()
    except Problem as err:
        return JSONResponse({"error": str(err)}, status_code=400)


@app.post("/api/restore")
async def api_restore(request: Request):
    data = await body(request)
    return await run_in_threadpool(run,lambda: {"imported": db.restore(data.get("bundle"))})


@app.post("/api/legacy")
async def api_legacy(request: Request):
    data = await body(request)
    return await run_in_threadpool(run,lambda: {"imported": db.import_legacy(data.get("entries"))})


@app.get("/api/example")
async def api_example():
    def task():
        return json.loads((UI / "example.json").read_text())
    return run(task)


SETTINGS_LOCK = asyncio.Lock()
RECORD_LOCKS = WeakValueDictionary()

def record_lock(rid):
    return RECORD_LOCKS.setdefault(str(rid), asyncio.Lock())

@app.get("/api/library")
def library():
    return run(workspace.catalog)

@app.post("/api/workspace")
async def change_workspace(request: Request):
    p = await body(request)
    op = p.get("op")
    def task():
        if op == "new":
            rec = workspace.new_draft(p.get("title"),p.get("source"),p.get("index",0))
        elif op == "archive":
            rec = workspace.archive(p)
        elif op == "resume":
            rec = workspace.resume(p["id"])
        else:
            rec = workspace.update(p)
        return bundle(rec)
    async with record_lock(p.get("target") or p.get("id") or secrets.token_hex(12)):
        return await run_in_threadpool(run,task)

@app.get("/api/model-settings")
def read_settings():
    return writer.model_settings()

@app.post("/api/configure")
async def configure(request: Request):
    p = await body(request)
    def task():
        current = writer.model_settings()
        base = str(p.get("base","")).strip().rstrip("/")
        model = str(p.get("model","")).strip()
        if base not in [h+"/v1" for h in writer.HOSTS.values()] or not model:
            raise Problem("请选择支持的模型接口并填写模型名。")
        if current["base"] != base and not p.get("modelKey"):
            raise Problem("切换供应商需要填写该供应商的密钥。")
        if p.get("monidKey"): secrets_local.save("monid",p["monidKey"])
        if p.get("modelKey"): secrets_local.save("model",p["modelKey"])
        tmp = db.DATA / "model.json.tmp"
        tmp.write_text(json.dumps({"base":base,"name":model}))
        tmp.replace(db.DATA / "model.json")
        return {"ok":True}
    async with SETTINGS_LOCK:
        return await run_in_threadpool(run,task)

@app.post("/api/connectivity")
def connectivity():
    def task():
        results = []
        for name, label in (("monid","Monid"),("model","模型")):
            try:
                k = secrets_local.key(name)
                if not k:
                    results.append(label+"未配置")
                    continue
                if name=="monid":
                    request_json("https://api.monid.ai","/v1/discover",k,{"query":"reddit search","limit":1})
                else:
                    settings=writer.model_settings()
                    request_json(settings["base"],"/chat/completions",k,{"model":settings["name"],"messages":[{"role":"user","content":"OK"}],"max_tokens":8})
                results.append(label+"已连通")
            except Problem as err:
                results.append(label+"："+str(err))
        return {"message":" · ".join(results)}
    return run(task)


app.mount("/", StaticFiles(directory=str(UI), html=True), name="ui")


def _open_browser(u):
    """非阻塞打开浏览器：用 macOS 的 open 命令（fire-and-forget），避免 webbrowser.open 在浏览器未启动时阻塞主线程。"""
    try:
        import subprocess
        subprocess.Popen(["open", u], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        try:
            webbrowser.open(u)
        except Exception:
            pass


def main():
    db.init()
    url = f"http://127.0.0.1:{PORT}/#token={TOKEN}"
    threading.Timer(1.2, lambda: _open_browser(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
