"""CLI profile selection. One Python process serves one account only."""
import getpass
import json
import os
import re
import sys
import tempfile
import warnings
from pathlib import Path

from appkit import Problem
from models import writer
import secrets_local
from storage import db

ROOT = db.DATA
SERVICE = secrets_local.SERVICE
DEFAULT = "default"
PROFILES = "accounts"
ACTIVE = "active-account"
MODES = ("agent", "api")


SOURCES = ("agent", "monid")


def access(name):
    # Preserve old single-word presets. Unknown values never opt into services.
    path = folder(name) / "access-mode"
    value = path.read_text(encoding="utf-8").strip() if path.is_file() else "agent"
    if value == "api":
        return "api", "monid"
    if value in ("agent+monid", "api+agent"):
        return tuple(value.split("+"))
    return "agent", "agent"


def mode(name):
    return access(name)[0]


def set_mode(name, value, source=None):
    if source is None:
        source = "monid" if value == "api" else "agent"
    if value not in MODES or source not in SOURCES:
        raise Problem("请选择数据来源和分析方式。")
    preset = (value, source) in (("agent","agent"), ("api","monid"))
    write(folder(name) / "access-mode", (value if preset else value+"+"+source) + "\n")


def enabled_keys(mode, source):
    return [k for k,on in (("monid",source=="monid"),("model",mode=="api")) if on]


def require_api(name, kind="model"):
    if kind not in enabled_keys(*access(name)):
        if kind == "monid":
            raise Problem("当前由 Agent 自主搜索。请在「数据来源」选择 Monid 并保存。")
        raise Problem("当前由 Agent 分析。调用模型前请在「分析方式」选择模型 API 并保存。")


def validate(name):
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", name):
        raise Problem("账号名限 1–40 个小写字母、数字、下划线或连字符，首位用字母或数字。")
    if sys.platform == "win32" and re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", name):
        raise Problem("该名称是 Windows 保留名称，请换一个账号名。")
    return name


def current():
    path = ROOT / ACTIVE
    return validate(path.read_text(encoding="utf-8").strip()) if path.exists() else DEFAULT


def folder(name):
    validate(name)
    if name == DEFAULT:
        return ROOT
    parent = ROOT / PROFILES
    path = parent / name
    if any(p.is_symlink() or (sys.platform == "win32" and p.is_junction()) for p in (parent, path)):
        raise Problem("账号目录不能是符号链接。")
    return path


def names():
    parent = ROOT / PROFILES
    result = [DEFAULT]
    if parent.is_dir():
        for p in sorted(parent.iterdir()):
            if not p.is_symlink() and p.name != DEFAULT and (p / "model.json").is_file():
                result.append(validate(p.name))
    return result


def write(path, contents):
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False)
    try:
        with tmp:
            tmp.write(contents)
        # On Windows a file must be closed before replacing its destination.
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def activate(name, remember=False):
    directory = folder(name)
    if name != DEFAULT and not (directory / "model.json").is_file():
        raise Problem("该账号不存在，可用 idea account list 查看。")
    db.DATA = directory
    secrets_local.SERVICE = SERVICE if name == DEFAULT else f"{SERVICE}.cli.{name}"
    if remember:
        write(ROOT / ACTIVE, name + "\n")


def validate_model(provider, model):
    if provider not in writer.HOSTS or not re.fullmatch(r"[A-Za-z0-9][\w.:/@+-]{0,159}", model, re.ASCII):
        raise Problem("请选择支持的供应商并填写模型 ID。")


def set_model(name, provider, model):
    validate_model(provider,model)
    data = {"base":writer.HOSTS[provider]+"/v1", "name":model}
    write(folder(name) / "model.json", json.dumps(data))


def add(name, provider, model):
    path = folder(name)
    if name == DEFAULT or path.exists():
        raise Problem("账号已存在。请用 account use 切换，或另选账号名。")
    set_model(name, provider, model)
    activate(name, remember=True)


def describe(name, check_keys=False):
    cfg = writer.model_settings()
    provider = next(k for k, host in writer.HOSTS.items() if host + "/v1" == cfg["base"])
    analysis, source = access(name)
    result = {"account":name, "mode":analysis, "source":source, "provider":provider, "model":cfg["name"], "directory":str(db.DATA)}
    if check_keys:
        kinds = enabled_keys(analysis, source)
        if not kinds:
            raise Problem("当前搜索和分析均使用 Agent，没有启用 API。")
        result["keys"] = {k:bool(secrets_local.key(k)) for k in kinds}
    return result


def read_key(kind, stdin=False):
    if stdin:
        if sys.stdin.isatty():
            raise Problem("--stdin 只接受管道，交互输入请去掉该参数。")
        return sys.stdin.readline(2050).rstrip("\r\n")
    if not sys.stdin.isatty():
        raise Problem("请在交互终端输入密钥，或使用 --stdin 从管道读取。")
    # Refuse getpass's echoing fallback when /dev/tty is unavailable.
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return getpass.getpass(("Monid" if kind == "monid" else "模型") + " API Key（隐藏输入）> ")
        except getpass.GetPassWarning:
            raise Problem("当前终端无法隐藏输入。") from None


def setup(name):
    if not sys.stdin.isatty():
        raise Problem("首次向导需要交互终端。自动化请使用 account add 和 account key --stdin。")
    if name not in names():
        provider = input("供应商 deepseek / openai / openrouter [deepseek] > ").strip() or "deepseek"
        model = input("模型 ID" + (" [deepseek-chat]" if provider == "deepseek" else "") + " > ").strip()
        add(name, provider, model or ("deepseek-chat" if provider == "deepseek" else ""))
    else:
        activate(name, remember=True)
    info = describe(name)
    print(f"当前账号 {name} · {info['provider']} / {info['model']}。密钥留空可跳过。", file=sys.stderr)
    for k in secrets_local.NAMES:
        value = read_key(k)
        if value:
            secrets_local.save(k, value)
    set_mode(name, "api")
    return describe(name)
