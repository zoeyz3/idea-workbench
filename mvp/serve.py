"""Optional local search for the standalone MVP. No upstream activity at startup."""
import secrets
import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from mvp.collector import collect

ADDRESS = "127.0.0.1:8796"
ORIGIN = "http://" + ADDRESS
SESSION = secrets.token_urlsafe(32)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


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


app.post("/collect")(collect)


if __name__ == '__main__':
    uvicorn.run(app,host="127.0.0.1",port=8796,access_log=False)
