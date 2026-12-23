"""Private stdio transport. A bundled CLI can also be run directly by a local agent."""
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
import sys
import time
from pathlib import Path

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
elif sys.platform == "darwin" and Path("/etc/ssl/cert.pem").is_file():
    # The build machine's Python.framework CA path need not exist on a user's Mac.
    os.environ.setdefault("SSL_CERT_FILE", "/etc/ssl/cert.pem")
from appkit import Problem
import accounts
import cli
import secrets_local
from desktop import store, agent, feed
from models import writer
from research import flow
from storage import db


def activate(name):
    accounts.activate(name)
    store.init()
    flow._CACHE.clear()


def profile(name, keys=False):
    cfg = store.get("discovery", {})
    local = secrets_local.local_status()
    return dict(**accounts.describe(name, check_keys=keys), localKeys=local,
                needsKeys=bool(cfg.get("model") and accounts.access(name)==("api","monid")
                               and local and not all(local.values())), accounts=accounts.names(), cli=agent.cli_path(),
                enabled=feed.enabled(name), auto=cfg.get("auto", True))


def setup_services(name, a):
    provider, model = a["provider"], a["model"].strip()
    accounts.validate_model(provider, model)
    target = accounts.validate(a.get("name",name))
    create = a.get("create") is True
    if not create and target != name:
        raise Problem("请先切换到目标账号。")
    changed = not create and provider != accounts.describe(name)["provider"]
    values = {kind:a.get(kind+"Key","").strip() for kind in ("monid","model")}
    if (not create and not any(values.values()) and feed.enabled(name)
            and not changed and model == accounts.describe(name)["model"]):
        # Toggling automatic refill is a local preference, not a credential check.
        with db.db() as c:
            store.put(c,"discovery",dict(model=writer.model_settings(),auto=a.get("auto") is True))
        return profile(name)
    for kind,value in values.items():
        if value:
            secrets_local.validate(kind,value)
        elif create or (changed and kind=="model") or not secrets_local.key(kind):
            raise Problem("请先填写"+("Monid" if kind=="monid" else "模型")+" API Key。")
    # A key saved for a different provider must never be silently reused.
    if changed and secrets_local.key("model"):
        raise Problem("此账号已保存其他供应商的密钥。请先移除模型密钥或新建本机账号。")
    if create:
        accounts.add(target,provider,model)
    try:
        if create:
            store.init()
            flow._CACHE.clear()
        else:
            accounts.set_model(target,provider,model)
        for kind,value in values.items():
            if value:
                secrets_local.save(kind,value)
        accounts.set_mode(target,"api","monid")
        with db.db() as c:
            store.put(c,"discovery",dict(model=writer.model_settings(),auto=a.get("auto") is True))
    except Exception:
        if create:
            accounts.activate(name,remember=True)
        raise
    return profile(target)


# The desktop bridge handles one line at a time. Poll a single background
# worker so that local saves, navigation and reading evidence stay responsive.
_worker = ThreadPoolExecutor(max_workers=1,thread_name_prefix="discovery")
_job = {}
_trend_quote = {}


def trend_quote(name, channel):
    if not feed.enabled(name) or channel not in flow.TRENDS:
        raise Problem("请先配置服务并选择一个平台。")
    label, provider, endpoint, _, cap = flow.TRENDS[channel]
    _trend_quote.update(account=name, channel=channel, ticket=db.uid(), expires=time.monotonic()+120)
    return dict(label=label, provider=provider, endpoint=endpoint, cap=cap, ticket=_trend_quote["ticket"])


def run_discovery(name, args, progress, *, direct):
    with secrets_local.task_keys():
        return feed.discovery(name,args,progress,direct=direct)


def start_discovery(name, args):
    if not feed.enabled(name):
        raise Problem("请先在设置中启用 Monid 和模型服务。")
    if args.get("auto") and not store.get("discovery",{}).get("auto"):
        raise Problem("自动准备下一批已关闭。")
    if args.get("auto") and ("q" in args or "raw_id" in args):
        raise Problem("自动取卡不接受本地搜索词或指定档案。")
    if not isinstance(args.get("q",""),str) or len(args.get("q",""))>100:
        raise Problem("请输入 100 字以内的话题。")
    if args.get("channel") and args["channel"] not in flow.CHANNELS:
        raise Problem("未知的检索平台。")
    if _job.get("future") and not _job["future"].done():
        raise Problem("正在准备另一批卡片，请稍后再试。")
    direct = "trend_ticket" in args
    if direct:
        quote = _trend_quote.copy()
        _trend_quote.clear()
        if (set(args) - {"account","channel","trend_ticket","samples"} or quote.get("account") != name
                or quote.get("channel") != args.get("channel") or quote.get("ticket") != args["trend_ticket"]
                or quote["expires"] < time.monotonic()):
            raise Problem("请重新确认本次热门接口及费用。")
    _job.update(id=db.uid(), account=name, stage="正在检索公开讨论")
    def progress(stage):
        _job["stage"] = stage
    _job["future"] = _worker.submit(run_discovery,name,args,progress,direct=direct)
    return {"job":_job["id"]}


def check_discovery(name, args):
    if _job.get("account") != name or args.get("job") != _job.get("id"):
        raise Problem("任务已结束，请从本机档案查看。")
    future = _job["future"]
    if not future.done():
        return {"pending":True,"stage":_job["stage"]}
    try:
        return future.result()
    finally:
        _job.clear()


def sync_stamp():
    return (db.DATA/"workbench.sqlite3").stat().st_mtime_ns


def dispatch(op, a):
    name = accounts.current()
    if op in ("boot","switch","configure","setup_services","forget","pause_services"):
        _trend_quote.clear()
    busy = _job.get("future") and not _job["future"].done()
    if busy and op in ("boot","switch","configure","setup_services","forget","pause_services"):
        raise Problem("正在准备卡片，完成后可更改配置。")
    if op == "boot":
        activate(name)
    if a.get("account",name) != name or db.DATA != accounts.folder(name):
        # An external 'account use' must not redirect a pending write to the new profile.
        if op == "tick":
            return {"switched":True}
        raise Problem("账号已切换，请重新打开工作台。")
    if op == "boot":
        return {**store.snapshot(), "profile":profile(name), "open":store.take_selection()}
    if op == "tick":
        mode, source = accounts.access(name)
        return {"open":store.take_selection(),"stamp":str(sync_stamp()),"mode":mode,"source":source,"enabled":feed.enabled(name)}
    if op == "setup_services":
        return setup_services(name,a)
    if op == "pause_services":
        accounts.set_mode(name,"agent","agent")
        with db.db() as c:
            store.put(c,"discovery",{})
        return profile(name)
    if op == "trend_quote":
        return trend_quote(name,a.get("channel"))
    if op == "discovery_start":
        return start_discovery(name,a)
    if op == "discovery_status":
        return check_discovery(name,a)
    if op == "snapshot":
        return store.snapshot()
    if op == "save":
        return store.save(a["projects"],a.get("ui"))
    if op == "agent_start":
        return agent.begin()
    if op == "agent_status":
        return agent.status()
    if op == "profile":
        return profile(name)
    if op=="collect":
        accounts.require_api(name, "monid")
    if op=="forget":
        accounts.require_api(name, a.get("kind"))
    if op in ("search", "analyze", "research", "deepen"):
        accounts.require_api(name)
    if op == "settings":
        if not accounts.enabled_keys(*accounts.access(name)):
            raise Problem("当前搜索和分析均使用 Agent，没有启用 API。")
        # This is the explicit "check stored keys" action, not opening settings.
        try:
            return profile(name,True)
        except Problem as e:
            return {**profile(name),"keys":{},"keyError":str(e)}
    if op == "switch":
        accounts.activate(a["name"], remember=True)
        return True
    if op == "configure":
        target = accounts.validate(a["name"])
        mode = a.get("mode")
        source = a.get("source", "monid" if mode=="api" else "agent")
        if mode not in accounts.MODES or source not in accounts.SOURCES:
            raise Problem("请选择接入方式。")
        if not a.get("create") and target != name:
            raise Problem("请先切换到该账号。")
        if a.get("create"):
            if mode=="agent":
                accounts.add(target,"deepseek","deepseek-chat")
            else:
                accounts.add(target,a["provider"],a["model"])
        elif mode=="api":
            accounts.set_model(name, profile(name)["provider"], a["model"])
        for kind in accounts.enabled_keys(mode,source):
            if a.get(kind+"Key"):
                secrets_local.save(kind,a[kind+"Key"])
        accounts.set_mode(target, mode, source)
        return True
    if op == "forget":
        secrets_local.forget(a["kind"])
        with db.db() as c:
            store.put(c,"discovery",{})
        return True
    if op == "collect":
        from providers.collector import collect, source
        body = a["body"]
        if body.get("url"):
            for trip in store.get("ui",{}).get("trips",[]):
                if any(row.get("url")==body["url"] and row.get("platform")==body.get("platform") and
                       row.get("key")==body.get("key") for row in trip["rows"]):
                    body["key"]=source(body["platform"],body["url"])
                    break
        result = collect(body)
        if body.get("q") and result.get("groups") and a.get("archive"):
            result["rid"] = store.capture(body["q"],result["groups"])
        return result
    if op == "next_batch":
        accounts.require_api(name, "monid")
        return feed.next_batch(a)
    if op == "raw_search":
        # Use the same zero-price, source-gated path as the CLI. Never invoke a model.
        q = a.get("q", "")
        if not isinstance(q,str) or len(q)>100:
            raise Problem("请使用 100 字以内的话题。")
        args = cli.parser().parse_args(["--account",name,"search","--raw","--",q.strip()])
        rec = cli.run(args)
        return {"id":rec["id"],"skipped":rec["data"].get("coverage",{}).get("skipped",[])}
    if op == "paste_agent":
        text = a.get("text")
        if not isinstance(text,str) or not text.strip():
            raise Problem("请先粘贴 Agent 返回的 JSON。")
        batch = a.get("batch")
        if batch is None:
            if accounts.access(name)[1]!="agent":
                raise Problem("当前使用 Monid 搜索，请先选择原文批次。")
        elif accounts.mode(name)!="agent" or not isinstance(batch,str) or not batch:
            raise Problem("请重新打开待分析的原文批次。")
        result = agent.import_cards(io.StringIO(text),raw_only=batch is None,batch_id=batch)
        return {"id":result["id"]}
    if op == "get":
        return cli.run(cli.parser().parse_args(["show",a["id"],"--sources"]))
    if op == "search":
        args = ["search","--",a["q"]]
    elif op == "analyze":
        args = ["analyze",a["id"]]
    elif op == "research":
        args = ["research",a["id"]] + (["--local"] if a.get("local") else [])
    elif op == "deepen":
        args = ["deepen"] + (["--local"] if a.get("local") else []) + [a["id"],a["section"],"--",a["question"]]
    else:
        raise Problem("不支持此操作。")
    with secrets_local.task_keys():
        return cli.run(cli.parser().parse_args(["--account",name]+args))


def main():
    os.umask(0o077)
    if sys.platform == "win32" and sys.stdin and not sys.stdin.isatty():
        # Windows pipes may contain an initial BOM from PowerShell or .NET.
        sys.stdin.reconfigure(encoding="utf-8-sig")
    if sys.argv[1:] != ["--desktop-pipe"]:
        return cli.main()
    for line in sys.stdin:
        try:
            req=json.loads(line)
            out={"value":dispatch(req["op"],req.get("args",{}))}
        except Problem as e:
            out={"error":str(e)}
        except (Exception,SystemExit):
            out={"error":"本机操作未完成，请检查账号配置、文件权限和资料格式。"}
        print(json.dumps(out,ensure_ascii=False,separators=(",",":")),flush=True)
    return 0


if __name__=="__main__":
    sys.exit(main())
