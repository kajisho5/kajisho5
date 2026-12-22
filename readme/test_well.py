"""断面図と図枠のテスト。数字が増えた先でも、文字が重ならないことを確かめる。"""
import copy, datetime, json, pathlib, random, sys, unittest
import xml.dom.minidom
from collections import Counter

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import sheet, well
from draw import W

SAMPLE = json.loads((pathlib.Path(__file__).parent / 'sample.json').read_text(encoding='utf-8'))


def later(last, per_day):
    """見本データを last の日まで続けたもの。数えるのは直近365日だけ。"""
    d, r = copy.deepcopy(SAMPLE), random.Random(last)
    day, end = datetime.date(2026, 12, 19), datetime.date.fromisoformat(last)
    while day <= end:
        d['days'][day.isoformat()] = per_day
        for _ in range(per_day // 6): d['releases']['items'].insert(0, dict(repo=r.choice(['sample-app', 'sample-tool-with-a-very-long-name.skill']), tag='v12.34.56', lang='Go', date=day.isoformat()))
        day += datetime.timedelta(1)
    d['since'] = (end - datetime.timedelta(365)).isoformat()
    d['days'] = {k: v for k, v in d['days'].items() if k >= d['since']}
    d['months'] = {}
    for k, v in d['days'].items():
        for _ in range(v):
            m, lang = d['months'].setdefault(k[:7], {}), r.choice(['Python', 'HTML', 'Rust', 'Go', 'Zig', 'Other'])
            m[lang] = m.get(lang, 0) + 1
    langs = Counter()
    for m in d['months'].values(): langs.update({k: v for k, v in m.items() if k != 'Other'})
    d.update(commits=sum(d['days'].values()), languages=langs.most_common(), stars=dict(total=1234567, featured=1234567))
    d['releases']['total'] = len(d['releases']['items'])
    return d


CASES = {'見本': SAMPLE, '年が明けた直後': later('2027-01-01', 3), '半年後': later('2027-06-20', 30), '1年後': later('2027-12-19', 60), '3年後': later('2029-12-19', 200)}


class Layout(unittest.TestCase):
    def test_words_on_the_right_never_overlap(self):
        for name, d in CASES.items():
            s = well.Section(d)
            with self.subTest(name):
                items = d['releases']['items']
                heads = well.month_labels(s, Counter(r['date'][:7] for r in items))
                self.assertEqual(heads[-1][0]['month'], max(d['days'])[:7], '今月の見出しは必ず出す')
                boxes = [h[3] for h in heads]
                for label, day, y in well.milestones(s, Counter(r['date'] for r in items), items, boxes):
                    boxes.append((well.RIGHT - well.width(label, well.MEDIUM, 25), y - 11, well.RIGHT, y + 12))
                for i, a in enumerate(boxes):
                    self.assertGreater(a[0], well.BAR_X + well.BAR_MAX, '横棒にかからない')
                    for b in boxes[:i]: self.assertFalse(well.overlaps(a, b), (a, b))

    def test_fossils_keep_their_distance(self):
        for name, d in CASES.items():
            s = well.Section(d)
            with self.subTest(name):
                spots = well.fossil_spots(s)
                self.assertTrue(all(b - a >= 200 for a, b in zip(spots, spots[1:])), spots)
                self.assertTrue(well.GROUND + 74 <= spots[0] and spots[-1] + 96 < s.bottom, spots)
                for y in spots:
                    self.assertTrue(all(abs(s.y(c) - (y + 76)) >= 20 for c in well.ticks(s)[1]), '名前が目盛りの数字と重ならない')

    def test_layers_reach_the_bottom(self):
        for name, d in CASES.items():
            s = well.Section(d)
            with self.subTest(name):
                self.assertEqual(s.layers[-1]['bottom'], s.total)
                self.assertEqual(list(s.days.values())[-1][1], s.total)
                self.assertTrue(all(s.edge(a['bottom'], x) <= s.edge(b['bottom'], x) for a, b in zip(s.layers, s.layers[1:]) for x in range(0, W + 1, 20)), '地層の境目が入れ替わらない')

    def test_images_are_well_formed(self):
        for name, d in CASES.items():
            s = well.Section(d)
            with self.subTest(name):
                for image in (well.well(d), sheet.sheet(d)):
                    xml.dom.minidom.parseString(image)
                    self.assertNotIn('nan', image)
                    self.assertLess(len(image), 600_000)
        for label, _, share in sheet.LINKS: xml.dom.minidom.parseString(sheet.link(label, share))

    def test_links_line_up_with_the_table(self):
        """README.md に書いた幅と、画像の幅がずれると、リンクの境目が上の表とそろわない。"""
        readme = (pathlib.Path(__file__).parent.parent / 'README.md').read_text(encoding='utf-8')
        for _, name, share in sheet.LINKS: self.assertIn(f'src="assets/{name}.svg" width="{share}%"', readme)

    def test_one_row_per_repository(self):
        rows = sheet.latest([dict(repo='sample-app', tag='v2', date='2026-12-02'), dict(repo='sample-app', tag='v1', date='2026-12-01'), dict(repo='sample-kit', tag='v1', date='2026-11-30')])
        self.assertEqual([(r['repo'], r['tag']) for r in rows], [('sample-app', 'v2'), ('sample-kit', 'v1')])


if __name__ == '__main__':
    unittest.main()
