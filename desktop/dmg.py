"""Make a drag-to-Applications image from an already built Mac bundle."""
import argparse
import hashlib
from pathlib import Path
import plistlib
import subprocess

from dmgbuild import build_dmg


def package(app):
    app = app.resolve()
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    if info["CFBundleIdentifier"] != "com.zoya.IdeaWorkbench":
        raise ValueError("请选择灵感工作台的应用包。")
    version = info["CFBundleShortVersionString"]
    image = app.parent / f"IdeaWorkbench-{version}-macOS-arm64.dmg"
    digest = image.with_suffix(".dmg.sha256")
    if image.exists() or digest.exists():
        raise FileExistsError("此构建目录已有安装包，请使用新的构建目录。")
    subprocess.run(["codesign", "--verify", "--strict", "--deep", app], check=True)
    subprocess.run(["lipo", app/"Contents/MacOS/Workbench", "-verify_arch", "arm64"], check=True)
    build_dmg(str(image), f"灵感工作台 {version}", settings={
        "format": "UDZO",
        "filesystem": "HFS+",
        "files": [str(app)],
        "symlinks": {"Applications": "/Applications"},
        "background": "builtin-arrow",
        "icon": str(app / "Contents/Resources/Workbench.icns"),
        "window_rect": ((170, 160), (640, 240)),
        "icon_locations": {app.name: (145, 106), "Applications": (495, 106)},
        "icon_size": 116,
        "text_size": 14,
    })
    subprocess.run(["hdiutil", "verify", "-quiet", image], check=True)
    with image.open("rb") as f:
        checksum = hashlib.file_digest(f, "sha256").hexdigest()
    digest.write_text(f"{checksum}  {image.name}\n")
    print(image)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    package(parser.parse_args().app)
