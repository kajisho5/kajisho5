"""readme/build.py のテスト。使い方: python3 -m unittest discover -s readme"""
import contextlib, io, json, os, pathlib, sys, unittest, urllib.error
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import build


def reply(data):
    r = mock.MagicMock()
    r.__enter__.return_value = io.BytesIO(json.dumps(data).encode())
    return r


def http_error(code):
    return urllib.error.HTTPError('https://api.github.com/graphql', code, 'error', {}, io.BytesIO(b''))


class Retry(unittest.TestCase):
    """GitHubが一時的に 502 を返しても、その日の更新を落とさない。"""

    def call(self, replies):
        with mock.patch.dict(os.environ, {'GITHUB_TOKEN': 'dummy'}), \
             mock.patch('urllib.request.urlopen', side_effect=replies) as opened, mock.patch('time.sleep') as slept, \
             contextlib.redirect_stdout(io.StringIO()):
            try:
                return build.graphql('{x}'), opened.call_count, slept.call_count
            except urllib.error.HTTPError as e:
                return e.code, opened.call_count, slept.call_count

    def test_502_then_ok(self):
        self.assertEqual(self.call([http_error(502), http_error(502), reply({'data': {'x': 1}})]), ({'x': 1}, 3, 2))

    def test_gives_up_when_it_never_recovers(self):
        self.assertEqual(self.call([http_error(502)] * 9), (502, 5, 4))

    def test_does_not_retry_a_wrong_token(self):
        self.assertEqual(self.call([http_error(401)] * 9), (401, 1, 0))


# GitHubの代わりに返す、架空のリポの中身
REPOS = {
    'ffmpeg-skill': dict(lang='Python', stars=900, commits=['2026-11-30T14:59:59Z', '2026-11-30T15:00:00Z'], releases=[('v1.0.0', '2026-12-22T18:20:00Z')]),
    'sample-app': dict(lang='Swift', stars=1, commits=['2026-12-01T00:00:00Z'], releases=[('v9.0.0', '2026-12-02T00:00:00Z')]),
    'sample-ios': dict(lang='TypeScript', stars=0, commits=['2026-12-01T00:00:00Z'], releases=[('v8.0.0', '2026-12-02T00:00:00Z')], workflows=['testflight.yml']),
    'tower': dict(lang='TypeScript', stars=0, commits=[], releases=[('v7.0.0', '2026-12-02T00:00:00Z')]),
    'sample-notes': dict(lang=None, stars=0, commits=['2026-12-03T00:00:00Z'], releases=[('untagged-0123', '2026-12-03T00:00:00Z'), ('v0.1.0', '2026-12-03T00:00:00Z')]),
}


def github(query, name=None, **_):
    page = lambda nodes: dict(nodes=nodes, pageInfo=dict(hasNextPage=False, endCursor=None))
    if 'rateLimit' in query: return dict(rateLimit=dict(limit=1000, used=1))
    if name is None and 'repositories(' in query:
        return dict(user=dict(repositories=page([dict(name=k, stargazerCount=r['stars'], primaryLanguage=r['lang'] and dict(name=r['lang'])) for k, r in REPOS.items()])))
    if name is None and 'r0:' in query:
        return {f'r{i}': dict(defaultBranchRef=dict(target=dict(history=dict(totalCount=len(r['commits'])))), pullRequests=dict(totalCount=0), issues=dict(totalCount=0),
                              releases=dict(totalCount=len(r['releases'])), wf=dict(entries=[dict(name=w) for w in r.get('workflows', [])])) for i, r in enumerate(REPOS.values())}
    if name is None: return dict(user=dict(id='U1'))
    if 'history(' in query:
        return dict(repository=dict(defaultBranchRef=dict(target=dict(history=page([dict(committedDate=c) for c in REPOS[name]['commits']])))))
    return dict(repository=dict(releases=page([dict(tagName=t, publishedAt=at, isDraft=False) for t, at in REPOS[name]['releases']])))


class Fetch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with mock.patch.object(build, 'graphql', side_effect=github), contextlib.redirect_stdout(io.StringIO()):
            cls.d = build.fetch()

    def test_dates_are_japanese(self):
        """自動更新は 03:17 JST。世界標準時のままだと、コミットもリリースも前日の日付になる。"""
        self.assertEqual(self.d['days'], {'2026-11-30': 1, '2026-12-01': 3, '2026-12-03': 1})
        self.assertEqual(self.d['releases']['items'][0]['date'], '2026-12-23')

    def test_depth_adds_up(self):
        """深さ(合計)、日ごと、月と言語ごとの件数が、同じ数になる。"""
        self.assertEqual(self.d['commits'], 5)
        self.assertEqual(sum(self.d['days'].values()), 5)
        self.assertEqual(self.d['months'], {'2026-11': {'Python': 1}, '2026-12': {'Python': 1, 'Swift': 1, 'TypeScript': 1, 'Other': 1}})

    def test_private_side_repos_stay_out_of_releases(self):
        """基盤、Appleのアプリ、TestFlightへ送るリポ、タグの無いリリースは出さない。"""
        self.assertEqual([(r['repo'], r['tag'], r['lang']) for r in self.d['releases']['items']], [('ffmpeg-skill', 'v1.0.0', 'Python'), ('sample-notes', 'v0.1.0', None)])


if __name__ == '__main__':
    unittest.main()
