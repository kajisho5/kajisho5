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


class JapaneseDate(unittest.TestCase):
    """日付は日本時間で数える。自動更新は 03:17 JST なので、世界標準時のままだと前日の日付になる。"""

    def test_date(self):
        self.assertEqual(build.jst_date('2026-12-18T14:59:59Z'), '2026-12-18')
        self.assertEqual(build.jst_date('2026-12-18T15:00:00Z'), '2026-12-19')

    def test_today_cell_is_drawn(self):
        """23日 03:20 JST に作った画像には、23日のマスまである。"""
        def cells(generated):
            item = dict(repo='sample-repo', tag='v1.0.0', date='2026-12-01')
            return build.timeline(dict(generated=generated, releases=dict(total=1, items=[item]))).count('height="16"')
        self.assertEqual(cells('2026-12-22T18:20:00Z'), 23)


if __name__ == '__main__':
    unittest.main()
