import hashlib
import json
import os
import sys
import shutil
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from appkit import now, Problem, https

def user_root():
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
        if not base.is_absolute():
            raise Problem("无法确定当前 Windows 用户的本地数据目录。")
        return base / "IdeaWorkbench"
    return Path.home() / "Library/Application Support/IdeaWorkbench"


DATA = user_root()
SCHEMA_VERSION = 1

@contextmanager
def db():
    conn = sqlite3.connect(DATA / "workbench.sqlite3", timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()

def _version(c):
    return c.execute("PRAGMA user_version").fetchone()[0]

def init(*, recover=True):
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = DATA / "workbench.sqlite3"
    if target.exists():
        with db() as c:
            version = _version(c)
        if version < SCHEMA_VERSION:
            # 表结构升级前先备份旧库文件，升级失败也能原样退回。
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            shutil.copy2(target, DATA / f"workbench.sqlite3.backup-{stamp}")
    with db() as c:
        version = _version(c)
        if version > SCHEMA_VERSION:
            raise Problem("数据库版本较新，请使用对应的新版工作台。")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, kind TEXT NOT NULL,
          title TEXT NOT NULL, saved INTEGER NOT NULL DEFAULT 0, data TEXT NOT NULL, touched TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS evidence (id TEXT PRIMARY KEY, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, data TEXT NOT NULL);
        PRAGMA user_version=1;
        """)
        if not recover:  # Another process may still own these runs.
            return
        for row in c.execute("SELECT id,data FROM runs").fetchall():
            run = json.loads(row["data"])
            if run["state"] in ("running","queued"):
                run.update(state="interrupted", message="上次关闭前未完成。已取得的原话及上游运行号保留在记录中。")
                set_run(c, run)

def uid():
    return uuid.uuid4().hex

def digest(*values):
    return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()[:32]

def evidence(platform, external, url, quote, **metadata):
    if not https(url) or not isinstance(quote,str) or not quote.strip():
        return None
    quote = quote.strip()[:3000]
    item = dict(platform=platform, external=str(external), url=url, quote=quote, collected=now(), **metadata)
    item["id"] = digest(platform, external, url, quote)
    return item

def add_evidence(items):
    with db() as c:
        c.executemany("INSERT OR IGNORE INTO evidence VALUES (?,?)",
                      [(e["id"], json.dumps(e,ensure_ascii=False)) for e in items])

def evidence_map(ids):
    ids = list(dict.fromkeys(ids))
    found = {}
    with db() as c:
        for start in range(0, len(ids), 500):
            batch = ids[start:start + 500]
            slots = ",".join("?" for _ in batch)
            for row in c.execute(f"SELECT id,data FROM evidence WHERE id IN ({slots})",batch):
                found[row["id"]] = json.loads(row["data"])
    return {i:found[i] for i in ids if i in found}


def put(c, rec):
    c.execute("""INSERT INTO records VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
        data=excluded.data, title=excluded.title, touched=excluded.touched""",
        (rec["id"],rec["kind"],rec["title"],int(rec.get("saved",False)),json.dumps(rec["data"], ensure_ascii=False),now()))

def record(i):
    with db() as c:
        row = c.execute("SELECT * FROM records WHERE id=?",(i,)).fetchone()
    if not row:
        raise Problem("档案不存在。")
    return dict(dict(row),data=json.loads(row["data"]))

def listing():
    with db() as c:
        return [dict(r) for r in c.execute("SELECT id,kind,title,saved,touched FROM records ORDER BY touched DESC,rowid DESC")]

def flag(i, saved):
    with db() as c:
        c.execute("UPDATE records SET saved=?, touched=? WHERE id=?", (int(bool(saved)), now(), i))
        if c.execute("SELECT changes()").fetchone()[0] == 0:
            raise Problem("档案不存在。")

def drop(i):
    with db() as c:
        c.execute("DELETE FROM records WHERE id=?", (i,))
        if c.execute("SELECT changes()").fetchone()[0] == 0:
            raise Problem("档案不存在。")

def set_run(c, run):
    c.execute("INSERT OR REPLACE INTO runs VALUES (?,?)",(run["id"],json.dumps(run,ensure_ascii=False)))

def write_run(run):
    with db() as c:
        set_run(c,run)

def runs():
    with db() as c:
        return [json.loads(r[0]) for r in c.execute("SELECT data FROM runs ORDER BY rowid DESC LIMIT 30")]

def calls_today():
    """统计今天已向上游提交的调用次数，用于免费额度守卫。"""
    today = datetime.now(timezone.utc).date().isoformat()
    total = 0
    with db() as c:
        for row in c.execute("SELECT data FROM runs"):
            run = json.loads(row["data"])
            if str(run.get("started", ""))[:10] != today:
                continue
            total += sum(1 for step in run.get("steps", []) if step.get("state") == "提交中")
    return total


def calls_past_hour():
    """统计过去 60 分钟已向上游提交的调用次数（本地近似，供额度展示）。"""
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(timespec="seconds")
    total = 0
    with db() as c:
        for row in c.execute("SELECT data FROM runs"):
            run = json.loads(row["data"])
            total += sum(1 for step in run.get("steps", [])
                         if step.get("state") == "提交中" and str(step.get("at") or "") >= cutoff)
    return total

def backup():
    with db() as c:
        c.execute("BEGIN")
        return {"format":"idea-workbench","version":1,
                "records":[dict(dict(r),data=json.loads(r["data"])) for r in c.execute("SELECT * FROM records")],
                "evidence":[json.loads(r[0]) for r in c.execute("SELECT data FROM evidence")],
                "runs":[json.loads(r[0]) for r in c.execute("SELECT data FROM runs")]}

def restore(bundle):
    if not isinstance(bundle,dict) or bundle.get("format")!="idea-workbench" or bundle.get("version")!=1:
        raise Problem("请选择工作台导出的版本 1 JSON 备份。")
    imported = 0
    with db() as c:
        for e in bundle["evidence"]:
            if not https(e["url"]) or e["id"] != digest(e["platform"],e["external"],e["url"],e["quote"]):
                raise Problem("备份含无效证据，未导入。")
            c.execute("INSERT OR IGNORE INTO evidence VALUES (?,?)",(e["id"],json.dumps(e)))
        for r in bundle["records"]:
            if r["kind"] not in ("idea","signal","legacy") or not isinstance(r["data"],dict):
                raise Problem("备份含未知档案格式。")
            existing = c.execute("SELECT data FROM records WHERE id=?",(r["id"],)).fetchone()
            if existing:
                if json.loads(existing[0]) != r["data"]:
                    raise Problem("与现有档案版本冲突，请在空资料库恢复该备份。")
                continue
            if any(not c.execute("SELECT 1 FROM evidence WHERE id=?",(eid,)).fetchone() for eid in r["data"].get("evidence",[])):
                raise Problem("备份缺少引用的证据。")
            put(c,r)
            imported += 1
        for run in bundle.get("runs",[]):
            if run.get("state") in ("queued","running"):
                run = dict(run,state="interrupted",message="从备份恢复，未重新提交。")
            c.execute("INSERT OR IGNORE INTO runs VALUES (?,?)",(run["id"],json.dumps(run)))
    return imported

def import_legacy(entries):
    if not isinstance(entries,list) or not all(isinstance(e,dict) and e.get("type") in ("whiteboard","signal") for e in entries):
        raise Problem("请选择旧版导出的收藏数组。")
    with db() as c:
        count = 0
        for item in entries:
            # Whitelist the historical display fields. Never import old API settings.
            title = str(item.get("title") or "历史收藏")[:320]
            snapshot = item.get("sessionSnapshot") or {}
            sections = snapshot.get("sections",{}) if isinstance(snapshot,dict) else {}
            selected = {k:item[k] for k in ("painAndStatusQuo","productConception","sourceMeta","evidence") if k in item}
            content = json.dumps({"信号": selected, "白板":sections, "追查记录":snapshot.get("turns",[]) if isinstance(snapshot,dict) else []},ensure_ascii=False,indent=2)
            rid = digest("legacy",item.get("id"),title)
            if not c.execute("SELECT 1 FROM records WHERE id=?",(rid,)).fetchone():
                put(c,dict(id=rid,kind="legacy",title=title,saved=True,data={"text":content,"evidence":[]}))
                count += 1
        return count
