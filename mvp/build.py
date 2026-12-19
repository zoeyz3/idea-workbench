"""Build a self-contained local demo from the verified collection snapshot."""
import json
from pathlib import Path
from urllib.parse import urlsplit
import re

ROOT = Path(__file__).resolve().parent

def read(name):
    return (ROOT/name).read_text(encoding="utf-8")

def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',',':')).replace('<','\\u003c')

def build():
    batch=json.loads(read('batch.json'))
    findings=json.loads(read('findings.json'))
    idx={item['key']:item for item in batch['dataset']}
    assert len(idx)==len(batch['dataset'])
    for key,item in idx.items():
        url=urlsplit(item['url'])
        assert url.scheme=='https' and url.hostname=='www.'+item['platform']+'.com', key
    for row in findings:
        for key,n,*rest in row['refs']:
            s=idx[key]
            if n is not None:
                assert 0<=n<len(s['comments']) and s['comments'][n]['text'] not in ['[deleted]','[removed]']
    data=f"const batch={encode(batch)},findings={encode(findings)};\n"
    script=data+'\n'.join(read(name+'.js') for name in ('app','notes','controls','live','board'))
    return read('theme.html').replace('/*__DESIGN__*/',read('design.css')).replace('/*__APP__*/',script)

if __name__=='__main__':
    page=build()
    dest=ROOT/'index.html'
    dest.write_text(page, encoding='utf-8')
    print(dest, len(page))
