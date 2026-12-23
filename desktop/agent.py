"""Local CLI handshake. A receipt checks the path to a profile, not the caller's identity."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import secrets
import shlex
import sys
from appkit import Problem, now
from desktop import store
from providers.monid import CHANNELS, valid_source
from research import flow
from storage import db

CHECK="agent-check"
PROTOCOL=1


def begin():
    request={"code":secrets.token_hex(4),"expires":(datetime.now(timezone.utc)+timedelta(minutes=10)).isoformat()}
    with db.db() as c:
        store.put(c,CHECK,request)
    return status(request)


def status(request=None):
    entry=store.get(CHECK,{}) if request is None else request
    if not entry:
        return {"state":"missing"}
    state="ok" if entry.get("received") else "waiting"
    if state=="waiting" and datetime.fromisoformat(entry["expires"])<=datetime.now(timezone.utc):
        state="expired"
    return {**entry,"state":state}


def acknowledge(code, name):
    if not re.fullmatch("[0-9a-f]{8}",code):
        raise Problem("请使用「Agent 接入」窗口里的完整测试命令。")
    with db.db() as c:
        c.execute("BEGIN IMMEDIATE")
        entry=status()
        if entry["state"]!="waiting" or not secrets.compare_digest(code, entry.get("code","")):
            raise Problem("测试码已过期、已使用或账号不匹配。请在应用中重新生成。")
        entry.pop("state")
        entry["received"]=now()
        store.put(c,CHECK,entry)
    return {"ok":True,"account":name,"protocol":PROTOCOL,"received":entry["received"]}


def import_cards(stream, *, raw_only=False, batch_id=None):
    """Import one agent-provided batch, never fetch links or execute source text."""
    raw = stream.read(256001)
    if len(raw) > 256000:
        raise Problem("卡组过大，请分批导入。")
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        raise Problem("请只提供一个完整的 JSON 对象，不要附加说明。") from None

    def field(obj, k, length):
        s = obj.get(k) if isinstance(obj, dict) else None
        if not isinstance(s, str) or not s.strip() or len(s) > length:
            raise Problem(f"请提供 {k}，长度在 1 到 {length} 字之间。")
        return s.strip()

    title = field(data, "title", 100)
    items, cards = {}, []
    def import_sources(sources, maximum):
        if not isinstance(sources,list) or not 1 <= len(sources) <= maximum:
            raise Problem(f"请提供 1 到 {maximum} 条原文。")
        refs = []
        for src in sources:
            url, quote = field(src,"url",2048), field(src,"quote",3000)
            channel = next((p for p in CHANNELS if valid_source(p,url)),None)
            if not channel:
                raise Problem("请使用 TikTok、YouTube 或 Reddit 的 HTTPS 原文链接。")
            item = db.evidence(channel,url,url,quote,source=url,origin="agent")
            items[item["id"]] = item
            refs.append(item["id"])
        return refs

    db.init(recover=False)
    if raw_only:
        import_sources(data.get("sources"), 40)
    else:
        rows = data.get("cards")
        if not isinstance(rows, list) or not 1 <= len(rows) <= 20:
            raise Problem("一次请导入 1 到 20 张卡片。")
        if batch_id is not None:
            batch = db.record(batch_id)
            if batch["kind"]!="signal" or not batch["data"].get("raw_only"):
                raise Problem("请指定原始资料批次的完整编号。")
            allowed = db.evidence_map(batch["data"]["evidence"])
        for row in rows:
            text, pitch = field(row,"text",500), field(row,"pitch",300)
            if batch_id is None:
                refs = import_sources(row.get("sources"), 10)
            else:
                refs = row.get("refs")
                if (not isinstance(refs,list) or not 1 <= len(refs) <= 10 or
                    any(not isinstance(k,str) or k not in allowed for k in refs)):
                    raise Problem("每张卡片只能引用指定批次中的 1 到 10 个证据编号。")
                items.update((k,allowed[k]) for k in refs)
            cards.append(dict(text=text,pitch=pitch,refs=list(dict.fromkeys(refs)),
                              limit="由你的 Agent 整理。请打开原链接核对摘录与上下文。"))
    rec = dict(id=db.uid(),kind="signal",title=title,saved=False,data={
        "created":now(),"origin":"agent","cards":flow._support(cards,items),"evidence":list(items),
        "raw_only":raw_only})
    if batch_id is not None:
        rec["data"]["source"]=batch_id
    with db.db() as c:
        c.executemany("INSERT OR IGNORE INTO evidence VALUES (?,?)",
                      [(k,json.dumps(v,ensure_ascii=False)) for k,v in items.items()])
        db.put(c,rec)
    return rec


def powershell_path(path):
    return "& '" + str(path).replace("'", "''") + "'"


def cli_path():
    """Quote the running bundle's command, including installs outside /Applications."""
    if sys.platform == "win32":
        exe = Path(__file__).resolve().parents[2] / "idea.exe"
        return powershell_path(exe) if exe.is_file() else "idea.exe"
    if not getattr(sys, "frozen", False):
        return "idea"
    path = Path(sys.executable).resolve()
    home = Path.home()
    if path.is_relative_to(home):
        return '"$HOME"/' + shlex.quote(str(path.relative_to(home)))
    return shlex.quote(str(path))


def guide(name):
    cmd = cli_path() + " --account " + shlex.quote(name)
    ingest = cmd + " --json agent import < cards.json"
    if sys.platform == "win32":
        ingest = "$OutputEncoding = [Text.UTF8Encoding]::new($false); Get-Content -Raw -Encoding UTF8 cards.json | " + cmd + " --json agent import"
    return {"account":name,"protocol":PROTOCOL,"transport":"local CLI",
            "check":cmd+" --json agent check <应用显示的测试码>",
            "offline":[cmd+" --json demo",cmd+" --json list",cmd+" --json show ID --sources",
                       ingest,
                       cmd+" --json board 标题",cmd+" --json edit ID --version N --section counter --text 整格内容",
                       cmd+" open ID"],
            "import_format":{"title":"话题","cards":[{"text":"观察到的现象","pitch":"产品切入点",
                "sources":[{"url":"TikTok、YouTube 或 Reddit 的 HTTPS 原文链接","quote":"原文摘录"}]}]},
            "raw_format":{"title":"话题","sources":[{"url":"原文链接","quote":"原文摘录"}]},
            "refs_format":{"title":"话题","cards":[{"text":"观察到的需求","pitch":"产品切入点","refs":["搜索返回的证据编号"]}]},
            "sections":["pain","alternatives","counter","hypotheses"],
            "notes":["先明确用户允许处理的档案及操作。只读时使用 list 和 show。",
                     "写入前先读 data.versions[-1].v，edit 会替换指定字段。冲突时重新读取，保留用户的修改。",
                     "只做本次指定步骤。工作台已采集原文时仅用 show 批次ID --sources 阅读，按 refs_format 返回分析，不重复搜索。",
                     "只有用户明确要求写回时才执行 agent import --from 原始批次ID 或 edit。",
                     "用 raw_format 和 agent import --raw 可只导入外部原文。analyze、research、deepen 和 ask 会调用模型，可能计费。不要把密钥写入命令。",
                     "测试只证明当前账号收到了命令，不授予权限或保持连接。"]}
