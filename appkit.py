import json
import re
import secrets
import socket
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "config/research.json").read_text(encoding="utf-8"))
SECTIONS = {"pain":"真实痛感与现行做法", "alternatives":"已浮现的现有方案与竞品",
            "counter":"冷水与反面声音", "hypotheses":"有启发的切入假设"}

class Problem(Exception):
    """A safe error that may be shown in the local interface."""

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def https(url):
    if not isinstance(url, str) or len(url) > 4096 or re.search(r"[\s\\\x00-\x1f]", url):
        return False
    try:
        parts = urlsplit(url)
        return parts.scheme == "https" and bool(parts.hostname) and not parts.username and not parts.password
    except ValueError:
        return False

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

def request_json(host, path, key, body=None):
    payload = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(host + path, data=payload, headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json", "Accept":"application/json"})
    # The direct HTTP API and the connector do not use the same JSON envelope.
    if path == "/v1/run":
        req.add_header("Idempotency-Key", secrets.token_hex(16))
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=45) as response:
            raw = response.read(8_000_001)
        if len(raw) > 8_000_000:
            raise Problem("供应商返回的数据太大，请缩小检索范围。")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError()
        return data
    except urllib.error.HTTPError as err:
        if err.code == 400 and path in ("/v1/run", "/v1/inspect"):
            phase = "提交检索" if path == "/v1/run" else "检查接口"
            # Never relay an upstream message that could echo credentials or input.
            try:
                detail = err.read(8192).decode("utf-8",errors="replace")
            except OSError:
                detail = ""
            fields = ("idempotencyKey", "maxCost", "postedWithin", "sortBy", "queryParams",
                      "provider", "endpoint", "limit", "input")
            field = next((k for k in fields if re.search(r"\b"+k+r"\b", detail, re.I)), "")
            hint = "，请检查参数 "+field if field else "，请检查接口参数"
            raise Problem(f"Monid {phase}时拒绝了请求（HTTP 400）{hint}。") from None
        tip = {401:"请检查接口密钥是否有效",
               402:"账户额度不足，免费额度用尽后需等待重置或充值",
               403:"当前账户无此权限",
               404:"接口不存在，请核对渠道适配器",
               408:"上游执行超时",
               429:"已达到调用频率或免费额度上限（免费额度每小时 50 次、每天 200 次，00:00 UTC 重置）",
               500:"上游服务异常"}.get(err.code,"请核对工具参数或稍后再试")
        raise Problem(f"供应商返回 HTTP {err.code}，{tip}。") from None
    except urllib.error.URLError as err:
        if isinstance(getattr(err, "reason", None), (TimeoutError, socket.timeout)):
            raise Problem("网络超时，本轮未取得结果。请稍后重试。") from None
        raise Problem("无法连接供应商，请检查网络后重试。") from None
    except (ValueError, OSError):
        raise Problem("供应商未返回有效结果。请查看运行记录。") from None
