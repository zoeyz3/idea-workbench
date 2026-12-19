from pathlib import Path
import sys
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from mvp import build

def render():
    html = build.build()
    js = "\n".join((root/'desktop'/file).read_text() for file in ("frontend.js","access.js","guide.js"))
    css = (root/'desktop/frontend.css').read_text()
    policy = """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">"""
    html = html.replace('<head>','<head>'+policy,1).replace('</style>',css+'</style>',1)
    html = html.replace("function stage(){",js+"\nfunction stage(){",1)
    html = html.replace("收藏和草稿只存在当前浏览器。","收藏与草稿保存在本机账号中。")
    assert 'async function macBoot()' in html and 'id="accountPane"' in html
    return html

if __name__=='__main__':
    Path(sys.argv[1]).write_text(render())
