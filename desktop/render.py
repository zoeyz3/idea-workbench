"""Compose the desktop page from the same UI and packaged source snapshots."""
import base64
import hashlib
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from mvp import build


def read(file):
    return (root / 'desktop' / file).read_text(encoding="utf-8")


def render(platform="mac"):
    if platform not in ("mac", "windows"):
        raise ValueError(platform)
    html = build.build()
    js = "\n".join(read(file) for file in ("frontend.js", "access.js", "guide.js"))
    css = read("frontend.css")
    if platform == "windows":
        js = read("windows/bridge.js") + "\n" + js
        html = html.replace("⌘ K", "Ctrl K")
        css += '\n:root{--ui:"Segoe UI","Microsoft YaHei UI",sans-serif}.search kbd{white-space:nowrap}'
    html = html.replace('</style>', css + '</style>', 1)
    html = html.replace("function stage(){", js + "\nfunction stage(){", 1)
    html = html.replace("收藏和草稿只存在当前浏览器。", "收藏与草稿保存在本机账号中。")
    assert 'async function macBoot()' in html and 'id="accountPane"' in html
    assert html.count("<script>") == 1
    script = html.split("<script>", 1)[1].split("</script>", 1)[0]
    digest = base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode()
    policy = f"""<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">"""
    return html.replace('<head>', '<head>' + policy, 1)


if __name__ == '__main__':
    Path(sys.argv[1]).write_text(render(), encoding="utf-8")
