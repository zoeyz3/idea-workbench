"""Replay the local snapshot. This suite never uses a real key or network API."""
import unittest
import io
import json
import urllib.error
from appkit import Problem, request_json
from unittest.mock import patch

from desktop import render
from providers import collector

BATCH, FINDINGS = render.samples()
DATA = BATCH['dataset']


def replay(host, path, token, body=None):
    if path == '/v1/inspect':
        return {'price':{'type':'PER_CALL','amount':{'value':0}}}
    assert host == collector.HOST and token == 'TEST' and path == '/v1/run'
    assert body['maxCost'] == 0
    assert set(body) == {'provider','endpoint','input','maxCost'}
    _, _, platform, action = body['endpoint'].split('/')
    args = body['input']['body']
    if action == 'search':
        name = 'posts' if platform=='reddit' else 'videos'
        rows = [dict(r, text=r.get('caption'), comments=r['total']) for r in DATA
                if r['platform']==platform and r['topic']==(1 if args['query']=='cozy games' else 2)]
    else:
        name = 'comments'
        url = args.get('post') or args.get('video')
        rows = next(r['comments'] for r in DATA if r['url']==url)
    return {'status':'COMPLETED','output':{name:rows}}


class LocalTests(unittest.TestCase):
    def test_snapshot(self):
        for platform in ("mac", "windows"):
            page = render.render(platform)
            self.assertIn("const batch=" + render.encode(BATCH), page)
            self.assertIn("findings=" + render.encode(FINDINGS), page)
            self.assertNotIn("fetch('/collect'", page)
            self.assertNotIn("localStorage", page)
        self.assertEqual(len(DATA),53)
        self.assertEqual(sum(len(s['comments']) for s in DATA),113)
        self.assertTrue(all(l['usd']==0 for l in BATCH['logs']))

    @patch.object(collector.secrets_local,'key',return_value='TEST')
    @patch.object(collector,'request_json',side_effect=replay)
    def test_replay(self,api,key):
        for topic in ('cozy games','digicam'):
            groups = collector.collect({'q':topic})['groups']
            self.assertEqual(len(groups),3)
            for group in groups:
                s=next(s for s in group['items'] if any(r['url']==s['url'] and r['selected'] for r in DATA))
                rows=collector.collect(s)['comments']
                self.assertTrue(rows and rows[0]['text'])
                self.assertIn('error',collector.collect(dict(s,key='invalid')))
                self.assertIn('error',collector.collect(dict(s,url='https://example.com/')))
        self.assertEqual(api.call_count,24)

    @patch("urllib.request.build_opener")
    def test_direct_http_submission(self,opener):
        opened = opener.return_value.open
        opened.return_value.__enter__.return_value.read.return_value = b'{"status":"COMPLETED"}'
        body = {"provider":"sft","endpoint":"/free/youtube/search",
                "input":{"body":{"query":"example","limit":5}},"maxCost":0}
        request_json(collector.HOST, "/v1/inspect", "TEST", {"provider":"sft","endpoint":body["endpoint"]})
        self.assertNotIn("idempotency-key", {k.lower() for k in opened.call_args.args[0].headers})
        headers = set()
        for _ in range(2):
            request_json(collector.HOST, "/v1/run", "TEST", body)
            req = opened.call_args.args[0]
            self.assertEqual(json.loads(req.data),body)
            headers.add(dict((k.lower(),v) for k,v in req.header_items())["idempotency-key"])
        self.assertEqual(len(headers),2)

    @patch("urllib.request.build_opener")
    def test_bad_request_safe_hint(self, opener):
        error=urllib.error.HTTPError("https://api.monid.ai/v1/run",400,"invalid",{},
            io.BytesIO(b'{"error":"Unknown field idempotencyKey. secret XYZ"}'))
        opener.return_value.open.side_effect=error
        with self.assertRaises(Problem) as caught:
            request_json(collector.HOST,"/v1/run","TEST",{})
        self.assertIn("idempotencyKey",str(caught.exception))
        self.assertNotIn("XYZ",str(caught.exception))
        self.assertEqual(opener.return_value.open.call_count,1)

    def test_paid(self):
        with patch.object(collector,'request_json',return_value={'price':{'type':'PER_CALL','amount':1}}) as api:
            self.assertIn('error',collector.search('TEST','reddit','game'))
            self.assertEqual(api.call_count,1)


if __name__ == '__main__':
    unittest.main()
