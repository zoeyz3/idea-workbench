"""Build the Windows x64 portable ZIP on a machine with Python 3.12+ and .NET 8."""
from pathlib import Path
import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

SRC = Path(__file__).resolve().parent
ROOT = SRC.parents[1]
sys.path.insert(0, str(ROOT))
from desktop.render import render

NAME = "IdeaWorkbench-0.3.1-Windows-x64"
ENGINE = (
    "cli.py", "accounts.py", "appkit.py", "secrets_local.py", "storage/db.py",
    "config/research.json", "prompts/board.txt", "prompts/radar.txt", "prompts/screen.txt", "models/writer.py",
    "providers/monid.py", "research/filter.py", "research/flow.py", "research/sources.py",
    "research/workspace.py", "desktop/__init__.py", "desktop/engine.py", "desktop/store.py",
    "desktop/agent.py", "desktop/feed.py", "providers/collector.py", "samples/batch.json", "samples/findings.json",
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dependencies(cache):
    cache.mkdir(parents=True, exist_ok=True)
    for line in (SRC / "packages.lock").read_text("ascii").splitlines():
        checksum, url = line.split()
        path = cache / url.split("/")[-1]
        if not path.exists():
            with urllib.request.urlopen(url, timeout=120) as src:
                payload = src.read()
            if hashlib.sha256(payload).hexdigest() != checksum:
                raise ValueError(f"Checksum mismatch: {url}")
            path.write_bytes(payload)
        if digest(path) != checksum:
            raise ValueError(f"Checksum mismatch: {path}")
        yield path


def build(out, cache, wheels=None):
    out.mkdir(parents=True, exist_ok=True)
    compiler, refs, webview, runtime = dependencies(cache)
    with tempfile.TemporaryDirectory(dir=out) as work:
        temp = Path(work)
        dest = temp / NAME
        for sub in ("runtime", "app", "ui"):
            (dest / sub).mkdir(parents=True)
        with zipfile.ZipFile(compiler) as z:
            z.extractall(temp, [n for n in z.namelist() if n.startswith("tasks/netcore/bincore/")])
        with zipfile.ZipFile(refs) as z:
            z.extractall(temp)
        with zipfile.ZipFile(webview) as z:
            for component in ("Core", "WinForms"):
                f = "Microsoft.Web.WebView2." + component + ".dll"
                (dest / f).write_bytes(z.read("lib/net462/" + f))
            (dest / "WebView2Loader.dll").write_bytes(z.read("runtimes/win-x64/native/WebView2Loader.dll"))
            for notice in ("LICENSE.txt", "NOTICE.txt"):
                (dest / ("WebView2-" + notice)).write_bytes(z.read(notice))
        with zipfile.ZipFile(runtime) as z:
            z.extractall(dest / "runtime")
        (dest / "runtime/python313._pth").write_text("python313.zip\n.\n../app\n../packages\n", "ascii")
        subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                        "--only-binary=:all:", "--require-hashes", "--no-compile", "--no-deps",
                        "--platform", "win_amd64", "--python-version", "3.13", "--target", str(dest / "packages"),
                        *(["--no-index", "--find-links", str(wheels)] if wheels else []),
                        "-r", str(SRC / "requirements.txt")], check=True)
        for path in ("packages/bin", "packages/Scripts"):
            if (dest / path).exists():
                shutil.rmtree(dest / path)
        for name in ENGINE:
            target = dest / "app" / name
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(ROOT / name, target)
        (dest / "ui/index.html").write_bytes(render("windows").encode())
        (dest / "README.txt").write_text((SRC / "guide.txt").read_text("utf-8"), encoding="utf-8-sig", newline="\r\n")
        # One 256x256 PNG icon from the desktop app, in a Windows ICO container.
        png = (ROOT / "docs/screenshots/app-icon.png").read_bytes()
        assert struct.unpack(">II", png[16:24]) == (256, 256)
        icon = temp / "app.ico"
        icon.write_bytes(struct.pack("<HHHBBBBHHII", 0,1,1,0,0,0,0,1,32,len(png),22) + png)
        framework = temp / "build/.NETFramework/v4.8"
        for gui in (True, False):
            libs = ["mscorlib", "System", "System.Core"]
            if gui:
                libs.extend(["System.Windows.Forms", "System.Drawing"])
            exe = "IdeaWorkbench.exe" if gui else "idea.exe"
            subprocess.run(["dotnet", str(temp / "tasks/netcore/bincore/csc.dll"),
                            "-nologo", "-noconfig", "-nostdlib+", "-optimize+", "-deterministic+",
                            "-platform:x64", "-target:" + ("winexe" if gui else "exe"),
                            "-win32icon:" + str(icon), "-out:" + str(dest / exe),
                            *(["-win32manifest:" + str(SRC / "app.manifest")] if gui else []),
                            *["-r:" + str(framework / (lib + ".dll")) for lib in libs],
                            *(["-r:" + str(lib) for lib in sorted(dest.glob("Microsoft.*.dll"))] if gui else []),
                            str(SRC / "Runtime.cs"), str(SRC / ("Workbench.cs" if gui else "Cli.cs"))], check=True)
        archive = out / (NAME + ".zip")
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for p in sorted(dest.rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(temp))
        checksum = digest(archive)
        archive.with_suffix(".zip.sha256").write_text(checksum + "  " + archive.name + "\n", "ascii")
        print(archive, checksum)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--wheels", type=Path)
    args = parser.parse_args()
    build(args.out.resolve(), (args.cache or args.out / "cache").resolve(), args.wheels)
