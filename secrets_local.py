import sys

if sys.platform == "win32":
    from keyring.backends.Windows import WinVaultKeyring

    def Keyring():
        backend = WinVaultKeyring()
        backend.persist = "local machine"
        return backend

    VAULT = "Windows 凭据管理器"
else:
    from keyring.backends.macOS import Keyring
    VAULT = "macOS 钥匙串"

from keyring.errors import KeyringError
from appkit import Problem

SERVICE = "IdeaWorkbench.local"
NAMES = ("monid", "model")

def key(name):
    try:
        return Keyring().get_password(SERVICE, name) or ""
    except (KeyringError, OSError, RuntimeError):
        raise Problem(f"无法读取{VAULT}，请允许本机应用访问该项目。") from None

def save(name, value):
    if name not in NAMES or not value.strip() or len(value) > 2048 or not value.strip().isascii() or any(c.isspace() for c in value.strip()):
        raise Problem("密钥格式无效。")
    try:
        Keyring().set_password(SERVICE, name, value.strip())
    except (KeyringError, OSError, RuntimeError):
        raise Problem(f"{VAULT}写入失败。") from None

def forget(name):
    if name not in NAMES:
        raise Problem("未知的接口。")
    if key(name):
        try:
            Keyring().delete_password(SERVICE, name)
        except (KeyringError, OSError, RuntimeError):
            raise Problem(f"{VAULT}删除失败。") from None
