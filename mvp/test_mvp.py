"""Replay the local snapshot. This suite never uses a real key or network API."""
import json
import unittest
from unittest.mock import patch
if __package__:
    from . import serve, build
else:
    import serve, build

BATCH = json.loads(build.read('batch.json'))
DATA = BATCH['dataset']


def replay(host, path, token, body=None):
    if path == '/v1/inspect':
        return {'price':{'type':'PER_CALL','amount':{'value':0}}}
    assert host == serve.HOST and token == 'TEST' and path == '/v1/run'
    assert body['maxCost'] == 0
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
        self.assertEqual(build.build(),build.read('index.html'))
        self.assertEqual(len(DATA),53)
        self.assertEqual(sum(len(s['comments']) for s in DATA),113)
        self.assertTrue(all(l['usd']==0 for l in BATCH['logs']))

    @patch.object(serve.secrets_local,'key',return_value='TEST')
    @patch.object(serve,'request_json',side_effect=replay)
    def test_replay(self,api,key):
        for topic in ('cozy games','digicam'):
            groups = serve.collect({'q':topic})['groups']
            self.assertEqual(len(groups),3)
            for group in groups:
                s=next(s for s in group['items'] if any(r['url']==s['url'] and r['selected'] for r in DATA))
                rows=serve.collect(s)['comments']
                self.assertTrue(rows and rows[0]['text'])
                self.assertIn('error',serve.collect(dict(s,key='invalid')))
                self.assertIn('error',serve.collect(dict(s,url='https://example.com/')))
        self.assertEqual(api.call_count,24)

    def test_paid(self):
        with patch.object(serve,'request_json',return_value={'price':{'type':'PER_CALL','amount':1}}) as api:
            self.assertIn('error',serve.search('TEST','reddit','game'))
            self.assertEqual(api.call_count,1)


if __name__ == '__main__':
    unittest.main()
