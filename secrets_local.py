"""Account credentials. The Mac desktop and CLI use the same private local files."""
import os
import secrets
import stat
import sys
from contextlib import contextmanager
from contextvars import ContextVar

from appkit import Problem
from storage import db

SERVICE = "IdeaWorkbench.local"
NAMES = ("monid", "model")
_reads = ContextVar("task_key_reads", default=None)


def validate(name, value):
    if (name not in NAMES or not isinstance(value, str) or not value.strip()
            or len(value) > 2048 or not value.strip().isascii()
            or any(c.isspace() for c in value.strip())):
        raise Problem("密钥格式无效。")


@contextmanager
def _directory(create=False):
    """Pin the private directory while operating on fixed, account-local names."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    if create:
        db.DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    root = os.open(db.DATA, flags)
    try:
        if create:
            try:
                os.mkdir("credentials", 0o700, dir_fd=root)
            except FileExistsError:
                pass
        directory = os.open("credentials", flags, dir_fd=root)
    finally:
        os.close(root)
    try:
        info = os.fstat(directory)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise Problem("本机密钥目录权限异常，请检查当前账号的 credentials 目录。")
        yield directory
    finally:
        os.close(directory)


def _file(name):
    if name not in NAMES:
        raise Problem("未知的接口。")
    return name + ".key"


def _check(info):
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
            or info.st_mode & 0o077 or not info.st_mode & stat.S_IRUSR):
        raise Problem("本机密钥文件权限异常，请在设置中重新保存。")


class LocalFiles:
    def present(self, name):
        try:
            with _directory() as directory:
                info = os.stat(_file(name), dir_fd=directory, follow_symlinks=False)
                _check(info)
                return 0 < info.st_size <= 2048
        except (OSError, Problem):
            return False

    def get_password(self, service, name):
        try:
            with _directory() as directory:
                fd = os.open(_file(name), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
                with os.fdopen(fd, "rb") as stream:
                    _check(os.fstat(fd))
                    value = stream.read(2049).decode("ascii")
                    validate(name, value)
                    return value.strip()
        except FileNotFoundError:
            return ""

    def set_password(self, service, name, value):
        filename = _file(name)
        with _directory(create=True) as directory:
            tmp = "." + secrets.token_hex(16)
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
            try:
                with os.fdopen(fd, "wb") as stream:
                    os.fchmod(fd, 0o600)
                    stream.write(value.encode("ascii"))
                    stream.flush()
                    os.fsync(fd)
                os.replace(tmp, filename, src_dir_fd=directory, dst_dir_fd=directory)
            finally:
                try:
                    os.unlink(tmp, dir_fd=directory)
                except FileNotFoundError:
                    pass

    def delete_password(self, service, name):
        try:
            with _directory() as directory:
                os.unlink(_file(name), dir_fd=directory)
        except FileNotFoundError:
            pass


if sys.platform == "win32":
    from keyring.backends.Windows import WinVaultKeyring
    from keyring.errors import KeyringError

    def Keyring():
        backend = WinVaultKeyring()
        backend.persist = "local machine"
        return backend

    VAULT = "Windows 凭据管理器"
    ERRORS = (KeyringError, OSError, RuntimeError)
else:
    Keyring = LocalFiles
    VAULT = "本机密钥文件"
    ERRORS = (OSError, UnicodeError, RuntimeError)


def local_status():
    """Check metadata alone. Opening the app never reads a credential."""
    if sys.platform != "win32":
        backend = Keyring()
        return {name:backend.present(name) for name in NAMES}
    return None


@contextmanager
def task_keys():
    values = {}
    token = _reads.set(values)
    try:
        yield
    finally:
        values.clear()
        _reads.reset(token)


def key(name):
    if name not in NAMES:
        raise Problem("未知的接口。")
    values = _reads.get()
    item = (SERVICE, name)
    if values is not None and item in values:
        return values[item]
    try:
        value = Keyring().get_password(*item) or ""
    except ERRORS:
        raise Problem(f"无法读取{VAULT}，请在设置中重新保存。") from None
    if values is not None:
        values[item] = value
    return value


def save(name, value):
    validate(name, value)
    try:
        Keyring().set_password(SERVICE, name, value.strip())
    except ERRORS:
        raise Problem(f"{VAULT}写入失败。") from None


def forget(name):
    if name not in NAMES:
        raise Problem("未知的接口。")
    try:
        if sys.platform != "win32" or key(name):
            Keyring().delete_password(SERVICE, name)
    except ERRORS:
        raise Problem(f"{VAULT}删除失败。") from None
