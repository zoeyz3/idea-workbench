"""Private stdio transport. A bundled CLI can also be run directly by a local agent."""
import json
import os
import sys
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
from desktop import store, agent
from research import flow
from storage import db


def activate(name):
    accounts.activate(name)
    store.init()
    flow._CACHE.clear()


def profile(name, keys=False):
    return dict(**accounts.describe(name, check_keys=keys), accounts=accounts.names(), cli=agent.cli_path())


def sync_stamp():
    return (db.DATA/"workbench.sqlite3").stat().st_mtime_ns


def dispatch(op, a):
    name = accounts.current()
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
        return {"open":store.take_selection(),"stamp":str(sync_stamp()),"mode":accounts.mode(name)}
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
    if op in ("settings", "forget", "collect", "search", "analyze", "research", "deepen"):
        accounts.require_api(name)
    if op == "settings":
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
        if mode not in accounts.MODES:
            raise Problem("请选择接入方式。")
        if not a.get("create") and target != name:
            raise Problem("请先切换到该账号。")
        if mode == "agent":
            if a.get("create"):
                accounts.add(target,"deepseek","deepseek-chat")
            accounts.set_mode(target, mode)
            return True
        if a.get("create"):
            accounts.add(target,a["provider"],a["model"])
        else:
            accounts.set_model(name, profile(name)["provider"], a["model"])
        for kind in secrets_local.NAMES:
            if a.get(kind+"Key"):
                secrets_local.save(kind,a[kind+"Key"])
        accounts.set_mode(target, mode)
        return True
    if op == "forget":
        secrets_local.forget(a["kind"])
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
    if op == "get":
        return cli.run(cli.parser().parse_args(["show",a["id"],"--sources"]))
    if op == "search":
        args = ["search","--",a["q"]]
    elif op == "analyze":
        args = ["analyze",a["id"]]
    elif op == "research":
        args = ["research",a["id"]]
    elif op == "deepen":
        args = ["deepen"] + (["--local"] if a.get("local") else []) + [a["id"],a["section"],"--",a["question"]]
    else:
        raise Problem("不支持此操作。")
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
