"""Local CLI. Commands use the same evidence, versions and service clients as the desktop app."""
import argparse
import json
import os
import sqlite3
import sys
import subprocess
from pathlib import Path
from desktop import store, agent

import accounts
import secrets_local
from appkit import ROOT, SECTIONS, Problem, now
from models import writer
from research import flow, workspace
from storage import db


def parser():
    p = argparse.ArgumentParser(prog="idea", description="灵感工作台 · 本机 CLI",
        epilog="自己的 Agent  ./idea agent    自配 API  ./idea setup personal    离线试用  ./idea demo")
    p.add_argument("--json", action="store_true", help="以 JSON 输出")
    p.add_argument("--account", help="仅本次使用的账号")
    cmds = p.add_subparsers(dest="cmd", title="工作台")
    setup = cmds.add_parser("setup", help="创建或切换账号，隐藏输入两把 API 密钥")
    setup.add_argument("name", nargs="?")
    acct = cmds.add_parser("account", help="管理本机 API 账号和密钥")
    sub = acct.add_subparsers(dest="action", required=True)
    sub.add_parser("list", help="列出账号，星号为当前账号")
    status = sub.add_parser("status", help="查看账号和接入方式，默认不读取密钥")
    status.add_argument("--check-keys", action="store_true", help="检查已启用服务的本机密钥，只返回有无")
    mode = sub.add_parser("mode", help="选择分析方式和数据来源")
    mode.add_argument("mode", choices=accounts.MODES)
    mode.add_argument("--source", choices=accounts.SOURCES, help="默认 Agent 自搜，模型 API 配 Monid")
    add = sub.add_parser("add", help="创建并切换到独立账号")
    add.add_argument("name")
    add.add_argument("--provider", choices=writer.HOSTS, default="deepseek")
    add.add_argument("--model", help="模型 ID，非 DeepSeek 必填")
    sub.add_parser("use", help="切换当前账号").add_argument("name")
    sub.add_parser("model", help="更换同一供应商的模型 ID").add_argument("model")
    key = sub.add_parser("key", help="隐藏输入或替换一把 API 密钥")
    key.add_argument("kind", choices=secrets_local.NAMES)
    key.add_argument("--stdin", action="store_true", help="从管道读取密钥")
    forget = sub.add_parser("forget", help="移除账号的一把本机密钥，保留档案")
    forget.add_argument("kind", choices=secrets_local.NAMES)
    forget.add_argument("--yes", action="store_true", required=True)
    agent_cmd = cmds.add_parser("agent",help="查看本机 Agent 用法，或向应用发送测试回执")
    agent_actions = agent_cmd.add_subparsers(dest="agent_action")
    agent_actions.add_parser("check",help="发送一次测试回执").add_argument("code")
    ingest = agent_actions.add_parser("import",help="从标准输入接收 JSON 卡组或原始资料")
    form = ingest.add_mutually_exclusive_group()
    form.add_argument("--from", dest="batch_id", help="仅引用指定原始批次的证据编号")
    form.add_argument("--raw",action="store_true",help="只导入原文，留待模型分析")
    demo = cmds.add_parser("demo", help="离线查看实测样本，不调用 API")
    demo.add_argument("--save", action="store_true", help="加入当前账号的本地库")
    ask = cmds.add_parser("ask", help="直接调用当前模型，可能计费")
    ask.add_argument("question")
    search = cmds.add_parser("search", help="搜三平台，已配置模型时自动提炼灵感")
    search.add_argument("topic", nargs="?", default="", help="不填则从公开求助和讨论中探索新问题")
    search.add_argument("--raw", action="store_true", help="按原词检索，不调用模型")
    cmds.add_parser("list", help="列出本机档案")
    show = cmds.add_parser("show", help="查看卡片或四格，可使用 ID 前缀")
    show.add_argument("id")
    show.add_argument("--sources", action="store_true", help="附全部已收集原文和出处")
    show.add_argument("--version", type=int, help="打开指定版本")
    cmds.add_parser("analyze", help="只用已采集资料调用模型，另存新卡").add_argument("id")
    board = cmds.add_parser("board", help="从一个想法或一张卡片建四格草稿，不联网")
    board.add_argument("title")
    board.add_argument("--from", dest="source", metavar="ID", help="来源卡组")
    board.add_argument("--card", type=int, default=1, help="第几张卡，从 1 开始")
    research = cmds.add_parser("research", help="调用模型建立四格首轮分析")
    research.add_argument("id")
    research.add_argument("--local", action="store_true", help="仅分析已有证据，仍调用模型")
    deep = cmds.add_parser("deepen", help="仅补查指定格，新增一个版本")
    deep.add_argument("id")
    deep.add_argument("section", choices=SECTIONS, help=" / ".join(k+" "+v for k,v in SECTIONS.items()))
    deep.add_argument("question")
    deep.add_argument("--local", action="store_true", help="只用已有证据调用模型，不再抓取")
    cmds.add_parser("open",help="在桌面应用中打开指定草稿或卡组").add_argument("id",nargs="?")
    edit = cmds.add_parser("edit",help="编辑四格或创作草稿，留下新版本")
    edit.add_argument("id")
    edit.add_argument("--section",choices=SECTIONS)
    edit.add_argument("--text")
    edit.add_argument("--note")
    edit.add_argument("--version",type=int,help="仅当版本匹配时写入")
    return p


def account_cmd(a, name):
    if a.action == "list":
        return {"active":accounts.current(), "accounts":accounts.names()}
    if a.action in ("add", "use"):
        if a.account:
            raise Problem("add / use 请直接指定账号名称，勿同时指定 --account。")
        if a.action == "add":
            accounts.add(a.name, a.provider, a.model or ("deepseek-chat" if a.provider=="deepseek" else ""))
        else:
            accounts.activate(a.name, remember=True)
        return accounts.describe(a.name)
    accounts.activate(name)
    if a.action == "status":
        return accounts.describe(name, check_keys=a.check_keys)
    if a.action == "mode":
        accounts.set_mode(name, a.mode, a.source)
        return accounts.describe(name)
    accounts.require_api(name, getattr(a,"kind","model"))
    if a.action == "model":
        accounts.set_model(name, accounts.describe(name)["provider"], a.model)
        return accounts.describe(name)
    if a.action == "key":
        secrets_local.save(a.kind, accounts.read_key(a.kind, a.stdin))
    else:
        secrets_local.forget(a.kind)
    return {"account":name, "key":a.kind, "configured":a.action=="key"}


def demo(save):
    base = ROOT / "samples"
    rows = json.loads((base/"findings.json").read_text(encoding="utf-8"))
    sources = {r["key"]:r for r in json.loads((base/"batch.json").read_text(encoding="utf-8"))["dataset"]}
    evidence, cards = {}, []
    for row in rows:
        refs = []
        for k,n,*_ in row["refs"]:
            s = sources[k]
            c = s["comments"][n] if n is not None else None
            quote = c["text"] if c else s.get("title") or s["caption"]
            e = db.evidence(s["platform"], (c or s)["id"], s["url"], quote,
                            title=s.get("title") or s.get("caption",""), source=s["url"],
                            published=(c or s).get("postedAt"), discussion=s["total"],
                            likes=(c or s).get("likes"), replies=(c or {}).get("replies"))
            e["collected"] = s["at"]
            evidence[e["id"]] = e
            refs.append(e["id"])
        cards.append({"text":row["title"].replace("\n","")+"。"+row["text"],
                      "pitch":row["idea"], "refs":refs, "limit":row["limit"]})
    rec = {"kind":"signal","title":"离线样本 · 2026-12-18","saved":False,
           "data":{"created":now(),"cards":flow._support(cards,evidence),"evidence":list(evidence),"sample":True}}
    if save:
        rec["id"] = db.uid()
        db.add_evidence(evidence.values())
        flow._save(rec)
    return rec


def record(prefix):
    if len(prefix)==32:
        return db.record(prefix)
    matches = [r["id"] for r in db.listing() if prefix and r["id"].startswith(prefix)]
    if len(matches) != 1:
        raise Problem("档案编号不存在或前缀不唯一，请用 idea list 核对。")
    return db.record(matches[0])


def ready(kind):
    if not secrets_local.key(kind):
        raise Problem(f"还未配置 {kind}，请运行 idea account key {kind}。")


def check_agent(code, name):
    path = db.DATA / "workbench.sqlite3"
    try:
        path.stat()
        return agent.acknowledge(code, name)
    except FileNotFoundError:
        raise Problem("请先在桌面版打开「Agent 接入」。") from None
    except (PermissionError, sqlite3.Error) as exc:
        # SQLite keeps the primary result in the low byte of an extended code.
        reason = getattr(exc, "sqlite_errorcode", 0) & 0xff
        denied = isinstance(exc, PermissionError) or reason in (sqlite3.SQLITE_READONLY, sqlite3.SQLITE_PERM)
        if reason in (sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_IOERR):
            denied = not (os.access(path, os.R_OK | os.W_OK) and os.access(db.DATA, os.W_OK))
        if not denied:
            raise
        raise Problem(
            f"无法写入测试回执。请检查工作台目录「{db.DATA}」及数据库的读写权限。"
            "如果 Agent 受沙盒限制，请仅授权本次 agent check 命令后重试。"
            "测试码过期后请在「Agent 接入」中点「重新生成」。"
        ) from None


def run(a):
    name = a.account or accounts.current()
    if a.cmd == "setup":
        return accounts.setup(a.name or name)
    if a.cmd == "account":
        return account_cmd(a, name)
    accounts.activate(name)
    if a.cmd == "agent":
        if a.agent_action == "import":
            if sys.stdin.isatty():
                raise Problem("请用 idea --json agent import < cards.json 导入卡组。")
            return agent.import_cards(sys.stdin, raw_only=a.raw, batch_id=a.batch_id)
        if a.agent_action == "check":
            return check_agent(a.code, name)
        mode, source = accounts.access(name)
        return dict(agent.guide(name), mode=mode, source=source)
    if a.cmd=="search":
        accounts.require_api(name,"monid")
    if a.cmd in ("ask","research","analyze","deepen"):
        accounts.require_api(name)
        if a.cmd in ("research","deepen") and not a.local:
            accounts.require_api(name,"monid")
    if a.cmd == "ask":
        prompt = workspace.require(a.question, "问题")
        result = writer.call('以中文简洁回答创作问题，区分事实和推测。只输出 JSON 对象，answer 字段为答复。', prompt, 1500)
        if not isinstance(result.get("answer"), str) or not result["answer"].strip():
            raise Problem("模型未返回有效回答。")
        return {"answer":result["answer"], "account":name, "model":writer.model_settings()["name"]}
    if a.cmd == "demo" and not a.save:
        return demo(False)
    if a.cmd=="show":
        if not (db.DATA / "workbench.sqlite3").is_file():
            raise Problem("当前账号还没有本机档案。")
    else:
        db.init(recover=False)
    if a.cmd == "demo":
        return demo(True)
    if a.cmd == "open":
        if name != accounts.current():
            raise Problem("请先用 account use 切换到对应桌面账号。")
        if sys.platform == "win32":
            path = ROOT.parent / "IdeaWorkbench.exe"
            if not path.is_file():
                raise Problem("请先解压完整的 Windows 版，保留应用与运行环境的目录结构。")
        else:
            path = Path.home() / "Applications" / "灵感工作台.app"
            if getattr(sys, "frozen", False):
                path = next((p for p in Path(sys.executable).parents if p.suffix==".app"),path)
            if not path.is_dir():
                raise Problem("请先将灵感工作台.app 安装到用户的 Applications 文件夹。")
        if a.id:
            item=record(a.id)
            if item["saved"] or item["kind"] not in ("signal","idea") or item["data"].get("closed"):
                raise Problem("请选择使用中的卡组或草稿。")
            store.select_record(item["id"])
        if sys.platform == "win32":
            os.startfile(path)
        elif subprocess.run(["/usr/bin/open",str(path)]).returncode:
            raise Problem("无法打开桌面应用。")
        return {"opened":str(path),"id":a.id}
    if a.cmd == "list":
        return db.listing()
    if a.cmd == "search":
        ready("monid")
        raw = a.raw or accounts.mode(name)=="agent" or not secrets_local.key("model")
        rec, _ = flow.radar(a.topic, raw=raw)
    elif a.cmd == "board":
        if not a.source and a.card != 1:
            raise Problem("选择卡片需要指定 --from。")
        return workspace.new_draft(a.title, record(a.source)["id"] if a.source else None, a.card-1)
    else:
        rec = record(a.id)
    if a.cmd == "edit":
        return store.change(rec,a.section,a.text,a.note,a.version)
    data = rec["data"]
    if a.cmd == "show" and a.version is not None:
        rec = workspace.snapshot(rec, a.version)
    if a.cmd == "analyze":
        if rec["kind"] != "signal":
            raise Problem("请选择搜到的灵感卡组。")
        items = db.evidence_map(data["evidence"])
        if not items:
            raise Problem("没有可分析的素材。")
        result = writer.signals(rec["title"], items, scenes=data.get("coverage",{}).get("scenes"))
        result.update(created=now(), evidence=list(items), source=rec["id"], raw_only=False)
        flow._support(result["cards"], items)
        return flow._save(dict(id=db.uid(), kind="signal", title=rec["title"], saved=False, data=result))
    if a.cmd in ("research","deepen"):
        if rec["kind"] != "idea" or rec["saved"]:
            raise Problem("请选择可编辑的四格草稿。")
        initial = a.cmd=="research"
        if initial and any(v.get("note") in ("首轮收集","首轮建档","定向补查") for v in data["versions"]):
            raise Problem("已有分析版本，请用 deepen 指定要补查的一格。")
        local = a.local
        ready("model")
        if not local:
            ready("monid")
        return workspace.update({"id":rec["id"], "v":data["versions"][-1]["v"],
            "local":local, "op":"initial" if initial else "reanalyze" if local else "collect",
            "section":"" if initial else a.section,
            "question":rec["title"] if initial else workspace.require(a.question,"追查问题")})
    if getattr(a,"sources",False) or data.get("raw_only"):
        rec["sources"] = db.evidence_map(rec["data"]["evidence"])
    return rec


def display(r):
    if isinstance(r, list):
        return "\n".join(f"{x['id'][:10]}  {x['kind']:6}  {x['title']}" for x in r) or "暂无档案。可运行 ./idea demo --save 导入样本。"
    if "protocol" in r:
        if r.get("ok"):
            return "已发送本机测试回执 · " + r["account"]
        return "\n".join(["灵感工作台 · 本机 Agent 接入",r["check"],*r["offline"],*r["notes"]])
    if "opened" in r:
        return r["opened"]
    if "accounts" in r:
        return "\n".join(("* " if n==r["active"] else "  ")+n for n in r["accounts"])
    if "answer" in r:
        return r["answer"]
    if "account" in r:
        if "key" in r:
            return f"{r['account']} · {r['key']} "+("已保存" if r["configured"] else "已移除")
        label = ("Monid" if r["source"]=="monid" else "Agent") + " 搜索 · " + ("Agent 分析" if r["mode"]=="agent" else f"{r['provider']} / {r['model']} 分析")
        lines = [f"{r['account']} · {label}", r["directory"]]
        lines.extend(k+(" 已配置" if v else " 未配置") for k,v in r.get("keys",{}).items())
        return "\n".join(lines)
    d = r["data"]
    lines = [r["title"]+"  "+r.get("id","")]
    ids = d.get("evidence",[])
    def render(row):
        refs = " ".join(f"[{ids.index(i)+1}]" for i in row.get("refs",[]) if i in ids)
        return row.get("text","")+" "+refs
    if d.get("analysis_note"):
        lines.append(d["analysis_note"])
    for n,row in enumerate(d.get("cards",[]),1):
        lines.append(f"\n{n}. {render(row)}")
        if row.get("pitch"):
            lines.append("   灵感一闪 · "+row["pitch"])
        if row.get("limit"):
            lines.append("   证据范围 · "+row["limit"])
    if d.get("versions"):
        v = d["versions"][-1]
        if v.get("desktop",{}).get("text"):
            lines.append("创作草稿 · "+v["desktop"]["text"])
        lines.append(f"v{v['v']} · {v.get('note','')}")
        for k,rows in v["sections"].items():
            lines.append("\n"+k+" · "+(v.get("labels") or SECTIONS).get(k,k))
            lines.extend("  "+render(row) for row in rows)
            if not rows:
                lines.append("  暂无结论")
            lines.extend("  可追查 · "+render(row) for row in v.get("cardLeads",{}).get(k,[]))
    for ref,e in r.get("sources",{}).items():
        i = ids.index(ref) + 1
        lines.append(f"\n[{i}] {e['platform']} · {e['quote']}\n    {e['url']}")
    if ids and not r.get("sources") and r.get("id"):
        lines.append(f"\n查看依据  ./idea show {r['id'][:10]} --sources")
    return "\n".join(lines)


def main(argv=None):
    p = parser()
    a = p.parse_args(argv)
    if not a.cmd:
        p.print_help()
        return 0
    try:
        result = run(a)
        if a.json:
            print(json.dumps(result, ensure_ascii=False))
        else:
            # Treat text from public posts as data, including terminal control sequences.
            print("".join(c for c in display(result) if c.isprintable() or c in "\n\t"))
        return 0
    except (Problem, OSError, sqlite3.Error, ValueError, EOFError, KeyboardInterrupt) as exc:
        message = str(exc) if isinstance(exc, Problem) else "操作取消或本地数据读写异常，请核对环境。"
        print(json.dumps({"error":message},ensure_ascii=False) if a.json else message, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
