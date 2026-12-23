"""Build the self-contained WebView page used by both desktop apps."""
import base64
import hashlib
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

root = Path(__file__).resolve().parents[1]
UI = root / "desktop/ui"
SAMPLES = root / "samples"
MODULES = ("app", "notes", "controls", "live", "feed", "board", "frontend", "access", "guide", "pool")


def samples():
    batch = json.loads((SAMPLES / "batch.json").read_text(encoding="utf-8"))
    findings = json.loads((SAMPLES / "findings.json").read_text(encoding="utf-8"))
    index = {item["key"]: item for item in batch["dataset"]}
    assert len(index) == len(batch["dataset"])
    for item in index.values():
        url = urlsplit(item["url"])
        assert url.scheme == "https" and url.hostname == "www." + item["platform"] + ".com"
    for finding in findings:
        for key, number, *_ in finding["refs"]:
            source = index[key]
            if number is not None:
                assert 0 <= number < len(source["comments"])
                assert source["comments"][number]["text"] not in ("[deleted]", "[removed]")
    return batch, findings


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def render(platform="mac"):
    if platform not in ("mac", "windows"):
        raise ValueError(platform)
    batch, findings = samples()
    merchant = json.loads((root / "config/research.json").read_text(encoding="utf-8"))["merchant_pattern"]
    scripts = [f"const batch={encode(batch)},findings={encode(findings)};",
               f"const merchantPattern=new RegExp({encode(merchant)},'i');"]
    html = (UI / "theme.html").read_text(encoding="utf-8")
    css = (UI / "design.css").read_text(encoding="utf-8") + (UI / "frontend.css").read_text(encoding="utf-8")
    if platform == "windows":
        scripts.append((root / "desktop/windows/bridge.js").read_text(encoding="utf-8"))
        html = html.replace("⌘ K", "Ctrl K")
        css += '\n:root{--ui:"Segoe UI","Microsoft YaHei UI",sans-serif}.search kbd{white-space:nowrap}'
    scripts.extend((UI / (name + ".js")).read_text(encoding="utf-8") for name in MODULES)
    html = html.replace("/*__DESIGN__*/", css, 1).replace("/*__APP__*/", "\n".join(scripts), 1)
    assert 'async function macBoot()' in html and 'id="accountPane"' in html
    assert html.count("<script>") == 1
    script = html.split("<script>", 1)[1].split("</script>", 1)[0]
    digest = base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode()
    policy = f"""<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">"""
    return html.replace('<head>', '<head>' + policy, 1)


if __name__ == '__main__':
    Path(sys.argv[1]).write_text(render(), encoding="utf-8")
