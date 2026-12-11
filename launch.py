"""本地工作台服务入口：只监听 127.0.0.1，校验 Host / Origin / 会话令牌，托管 ui/ 静态界面。

密钥只在本进程内从 macOS 钥匙串读取，绝不进入前端、日志或导出文件。
"""
import json
import secrets
import socket
import threading
import webbrowser
from pathlib import Path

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
    return await call_next(request)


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


def status():
    keys = {}
    for name in secrets_local.NAMES:
        try:
            keys[name] = bool(secrets_local.key(name))
        except Problem:
            keys[name] = False
    return {"keys": keys, "sections": SECTIONS, "lenses": CONFIG["lenses"], "model": CONFIG["model"],
            "channels": list(flow.CHANNELS), "records": db.listing(), "runs": db.runs()[:12]}


@app.get("/api/status")
async def api_status():
    return run(status)


@app.post("/api/keys")
async def api_save_key(request: Request):
    data = await body(request)
    return run(lambda: (secrets_local.save(str(data.get("name") or ""), str(data.get("value") or "")), {"ok": True})[1])


@app.delete("/api/keys/{name}")
async def api_forget_key(name: str):
    return run(lambda: (secrets_local.forget(name), {"ok": True})[1])


@app.post("/api/radar")
async def api_radar(request: Request):
    data = await body(request)
    def task():
        rec, run_record = flow.radar(str(data.get("topic") or ""), str(data.get("lens") or "all"),
                                     bool(data.get("raw")))
        return dict(bundle(rec), run=run_record)
    return run(task)


@app.post("/api/idea")
async def api_idea(request: Request):
    data = await body(request)
    def task():
        rec, run_record = flow.initial(str(data.get("title") or ""), str(data.get("question") or ""))
        return dict(bundle(rec), run=run_record)
    return run(task)


@app.post("/api/follow")
async def api_follow(request: Request):
    data = await body(request)
    def task():
        rec, run_record = flow.follow(str(data.get("id") or ""), str(data.get("question") or ""), data.get("official"))
        return dict(bundle(rec), run=run_record)
    return run(task)


@app.post("/api/reanalyze")
async def api_reanalyze(request: Request):
    data = await body(request)
    def task():
        rec, run_record = flow.reanalyze(str(data.get("id") or ""), str(data.get("question") or ""))
        return dict(bundle(rec), run=run_record)
    return run(task)


@app.get("/api/records")
async def api_records():
    return run(db.listing)


@app.get("/api/records/{rid}")
async def api_record(rid: str):
    return run(lambda: bundle(db.record(rid)))


@app.post("/api/records/{rid}/flag")
async def api_flag(rid: str, request: Request):
    data = await body(request)
    return run(lambda: (db.flag(rid, bool(data.get("saved"))), {"ok": True})[1])


@app.delete("/api/records/{rid}")
async def api_drop(rid: str):
    return run(lambda: (db.drop(rid), {"ok": True})[1])


@app.get("/api/backup")
async def api_backup():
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
    return run(lambda: {"imported": db.restore(data.get("bundle"))})


@app.post("/api/legacy")
async def api_legacy(request: Request):
    data = await body(request)
    return run(lambda: {"imported": db.import_legacy(data.get("entries"))})


@app.get("/api/example")
async def api_example():
    def task():
        return json.loads((UI / "example.json").read_text())
    return run(task)


app.mount("/", StaticFiles(directory=str(UI), html=True), name="ui")


def main():
    db.init()
    url = f"http://127.0.0.1:{PORT}/?token={TOKEN}"
    threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
