"""well.svg: 井戸の断面図。

ロゴの7つの点を「上から見た7本の井戸」とし、白抜きの7本目を縦に切った図にする。
深さ=コミット数、地層=月、岩の模様=言語、右の横棒=その日のリリース数、底の水=ffmpeg-skill のスター。
図の高さはほぼ一定で、数字が増えるほど1コミットあたりの厚みが薄くなる。

動くのは、輪を回って井戸へ落ちる光と、その光が通った所だけ。
動く部品を小さく保つのは、スマホでも滑らかに見せるため(動いた範囲だけが描き直される)。
"""
import datetime, json, math, random
from collections import Counter

from draw import (BOLD, HERE, INK, MEDIUM, MONO, PAPER, REGULAR, W, YELLOW, assign_patterns, logo, logo_cap, logo_width, mix, n1, num,
                  pattern, readable, ring, star, svg, text, width)

MAP_BOTTOM, GROUND = 508, 792                      # 平面図の下端、地表
RX, RY, RR = 420, 208, 112                         # 7つの点の輪
SHAFT, MOUTH = ring(RX, RY, RR)[6]                 # 竪穴の中心は、平面図の7本目の真下に来る
HALF = 44                                          # 竪穴の幅の半分
RIGHT = W - 44                                     # 右側の文字の右端
BAR_X, BAR_MAX = SHAFT + HALF + 16, 152            # 横棒の左端と、最大の長さ
SKY, ROCK, PALE = '#aed6e2', '#0c1230', '#e8f4ff'
MONTHS = {  # 月: (表示名, 地層の色, 模様の色)。隣り合う月の色が離れるように並べる
    1: ('JAN', '#8fbcd0', '#4b7f98'), 2: ('FEB', '#8a4560', '#4f1f33'), 3: ('MAR', '#9aad52', '#5f6f24'),
    4: ('APR', '#dd8f8c', '#a0504f'), 5: ('MAY', '#3f7f5a', '#1c4a31'), 6: ('JUN', '#e6cf94', '#a98d47'),
    7: ('JUL', '#c4473c', '#7c211a'), 8: ('AUG', '#2a5d80', '#123450'), 9: ('SEP', '#f2bd3d', '#b9811a'),
    10: ('OCT', '#e2683f', '#9c3a1c'), 11: ('NOV', '#2b8189', '#10484f'), 12: ('DEC', '#2c4687', '#131f4a')}
TONES = (0, .16, -.1, .08, -.16, .22, -.06)        # 同じ月の中で、言語ごとに少しずつ変える明るさ
ORBIT, FALL = 4.2, 8.4                             # 光が輪を回って次に落ちるまでの秒数、水面まで落ちる秒数
DROP_AT = .76                                      # 1周のうち、光が7本目に着く時点


def tone(color, t): return mix(color, '#ffffff', t) if t >= 0 else mix(color, '#000000', -t)


class Section:
    """断面図の寸法。コミット数と縦の位置の対応、月と言語ごとの層、日ごとの深さを持つ。"""

    def __init__(self, d):
        self.total = sum(d['days'].values())
        if not self.total:
            raise SystemExit('コミットが0件です。データの取得に失敗していないか確かめてください')
        months = [(m, d['months'][m]) for m in sorted(d['months']) if sum(d['months'][m].values())]
        self.depth = max(1500, 130 * len(months))
        self.bottom = GROUND + self.depth
        self.water = self.bottom + 246
        self.end = self.bottom + 604
        self.patterns = assign_patterns([k for k, _ in d['languages']])
        self.layers, c = [], 0
        for m, langs in months:
            n = sum(langs.values())
            thick = lambda v: v / self.total * self.depth
            parts = [(k, langs[k]) for k in self.patterns if thick(langs.get(k, 0)) >= 9]   # 薄すぎる言語は「その他」にまとめる
            rest = n - sum(v for _, v in parts)
            if rest: parts.append((None, rest))
            name, color, dark = MONTHS[int(m[5:])]
            self.layers.append(dict(month=m, name=name, color=color, dark=dark, ink=readable(color), top=c, bottom=c + n, commits=n, parts=parts))
            c += n
        # 日ごとの深さ。コミットの無い日は、前の日の終わりと同じ深さになる
        first, last = min(d['days']), max([*d['days'], *(r['date'] for r in d['releases']['items'])])
        self.days, c = {}, 0
        for i in range((datetime.date.fromisoformat(last) - datetime.date.fromisoformat(first)).days + 1):
            day = (datetime.date.fromisoformat(first) + datetime.timedelta(days=i)).isoformat()
            n = d['days'].get(day, 0)
            self.days[day] = (c, c + n); c += n

    def y(self, c): return GROUND + self.depth * c / self.total

    def edge(self, c, x):
        """層の境目の高さ。竪穴の位置で正しい深さになり、離れるほど波打つ。地表の近くでは波を抑える。"""
        px = self.y(c) - GROUND
        f = px * .0045
        w = lambda q: 11 * math.sin(q / 118 + f) + 6 * math.sin(q / 47 + f * 2.3 + 1) + 9 * math.sin(q / 260 - f)
        return GROUND + px + (w(x) - w(SHAFT)) * min(1, px / 60)

    def room(self, layer):
        """右側の文字を置ける上端と下端。境目が波打つので、いちばん狭い所で測る。"""
        xs = range(560, 801, 12)
        return max(self.edge(layer['top'], x) for x in xs), min(self.edge(layer['bottom'], x) for x in xs)

    def layer_at(self, y):
        return next((l for l in self.layers if y <= self.y(l['bottom'])), self.layers[-1])


# ====================== 右側の文字と目盛りの置き場所 ======================
def overlaps(a, b, gap=0):
    return a[0] < b[2] + gap and b[0] < a[2] + gap and a[1] < b[3] + gap and b[1] < a[3] + gap


def month_labels(s, releases):
    """月の見出し。層の厚みに合わせて、大・中・1行の順に収まるものを選ぶ。戻り値は (層, 種類, y, 文字の範囲)。"""
    out = []
    for i, l in enumerate(s.layers):
        top, bottom = s.room(l)
        space = bottom - top
        kind, h = next(((k, h) for k, h, need in (('large', 124, 166), ('small', 86, 104), ('line', 22, 44)) if space >= need), (None, 22))
        if kind is None:
            if i < len(s.layers) - 1: continue
            kind, y = 'line', max(s.edge(s.total, x) for x in range(560, 801, 12)) + 26   # 始まったばかりの月は、下の岩盤に書く
            l = dict(l, ink='#ffffff')
        else:
            y = top + min(36, (space - h) / 2)
        a, b = f'{num(l["commits"])} commits', f'{num(releases[l["month"]])} releases'
        wide = {'large': max(logo_width(l['name'], 46), width(a, BOLD, 27), width(b, BOLD, 27)),
                'small': max(logo_width(l['name'], 30), width(a, BOLD, 23), width(b, BOLD, 23)),
                'line': logo_width(l['name'], 21) + 13 + width(a, MEDIUM, 22)}[kind]
        out.append((l, kind, y, (RIGHT - wide, y, RIGHT, y + h)))
    return out


def milestones(s, per_day, items, taken):
    """節目のリリース。月の見出しなどと重ならない所にだけ置く。戻り値は (文字, 日付, 文字の高さ)。"""
    asc = sorted(r['date'] for r in items)
    best = max(sorted(per_day), key=per_day.get)
    marks = [(f'{per_day[best]} in one day', best)] + [(f'{num(k)}th release', asc[k - 1])
             for k in (50000, 20000, 10000, 5000, 2000, 1000, 500, 100) if len(asc) >= k][:4]
    out, taken = [], list(taken)
    for label, day in marks:
        if day not in s.days: continue   # 図に入る期間より前
        y = s.y(sum(s.days[day]) / 2)
        top, bottom = s.room(s.layer_at(y))
        x0 = RIGHT - width(label, MEDIUM, 25)
        for off in sorted(range(-280, 281, 4), key=abs):
            box = (x0, y + off - 11, RIGHT, y + off + 12)
            if top + 8 <= box[1] and box[3] <= bottom - 8 and not any(overlaps(box, b, 20) for b in taken):
                out.append((label, day, y + off)); taken.append(box); break
    return out


def ticks(s):
    """深さの目盛り。数字の間隔が90px以上になる、きりのよい刻みを選ぶ。"""
    step = next(q for q in (m * 10 ** e for e in range(1, 9) for m in (1, 2, 5)) if s.depth * q / s.total >= 90)
    return step, [c for c in range(step, s.total + 1, step)]


def fossil_spots(s):
    """化石の高さ。名前の行が目盛りの数字と重ならず、月の境目をなるべくまたがず、化石どうしも離れる所を選ぶ。"""
    numbers = [s.y(c) for c in ticks(s)[1]]
    edges = [s.y(l['bottom']) for l in s.layers]
    spots = []
    for want in (.055, .277, .52):
        base = GROUND + s.depth * want
        lowest = spots[-1] + 200 if spots else GROUND + 74
        def cost(y):
            return (abs(y - base) + 5000 * (y < lowest) + 1000 * sum(abs(t - (y + 76)) < 26 for t in numbers)
                    + 300 * sum(y - 62 < e < y + 96 for e in edges))
        spots.append(min((base + q for q in range(-240, 361, 4)), key=cost))
    return spots


# ====================== 絵 ======================
def plan_view(css):
    """上から見た図: 等高線、7本の井戸、SEVENTHWELL。"""
    lines = json.loads((HERE / 'contours.json').read_text(encoding='utf-8'))
    o = [f'<rect width="{W}" height="{MAP_BOTTOM}" fill="{PAPER}"/><g fill="none" stroke-linejoin="round">',
         '<g stroke="#8db8ae" stroke-width="1.5">', *(f'<path d="{p}"/>' for p in lines['thin']), '</g>',
         '<g stroke="#5f978b" stroke-width="2.6">', *(f'<path d="{p}"/>' for p in lines['thick']), '</g></g>',
         f'<circle cx="{RX}" cy="{RY}" r="{RR+36}" fill="{PAPER}" fill-opacity=".82"/>',
         f'<path d="M{RX} {RY-10}v20M{RX-10} {RY}h20" stroke="{INK}" stroke-width="2"/>']
    o += [f'<circle cx="{n1(x)}" cy="{n1(y)}" r="19" fill="{INK}"/>' for x, y in ring(RX, RY, RR)[:6]]
    o.append(f'<path d="M{n1(SHAFT)} {n1(MOUTH+23)}V{MAP_BOTTOM}" stroke="{INK}" stroke-width="2.4" stroke-dasharray="13 8"/>')
    cap = logo_cap('SEVENTHWELL', W - 96)
    o.append(logo('SEVENTHWELL', 48, 396, cap, PAPER, extra=f'stroke="{PAPER}" stroke-width="{18/cap*727:.0f}" stroke-linejoin="round"'))
    o.append(logo('SEVENTHWELL', 48, 396, cap, INK))
    o.append(f'<circle cx="{n1(SHAFT)}" cy="{n1(MOUTH)}" r="16" fill="{PAPER}" stroke="{INK}" stroke-width="6.5"/>')
    name, x = 'The seventh well', SHAFT - 64
    halo = text(name, MEDIUM, 25, x, MOUTH - 39, PAPER, 'end').replace('/>', f' stroke="{PAPER}" stroke-width="7" stroke-linejoin="round"/>')
    o.append(f'<path d="M{n1(SHAFT-21)} {n1(MOUTH-8)}L{n1(x)} {n1(MOUTH-28)}H{n1(x-width(name, MEDIUM, 25))}" fill="none" stroke="{INK}" stroke-width="2.4"/>')
    o += [halo, text(name, MEDIUM, 25, x, MOUTH - 39, INK, 'end')]
    return o


def surface(s, d, css):
    """空、丘、地表。"""
    x = n1(SHAFT)
    o = [f'<rect y="{MAP_BOTTOM}" width="{W}" height="{GROUND-MAP_BOTTOM+30}" fill="{SKY}"/><path d="M0 {MAP_BOTTOM}H{W}" stroke="{INK}" stroke-width="3"/>',
         f'<path d="M{x} {MAP_BOTTOM+2}V{GROUND}" stroke="{mix(INK, SKY, .45)}" stroke-width="2.4" stroke-dasharray="13 8"/>']
    for color, up, amp, w, p in (('#93c3cf', 52, 18, 120, .6), ('#6fa9b3', 22, 12, 86, 2.2)):
        pts = ''.join(f'L{q} {n1(GROUND - up - amp * math.sin(q / w + p))}' for q in range(0, W + 1, 14))
        o.append(f'<path d="M0 {GROUND+20}{pts}L{W} {GROUND+20}Z" fill="{color}"/>')
    n = num(s.total)
    cap = min(74, logo_cap(n, 380))
    o.append(logo(n, W - 48, MAP_BOTTOM + 118 - cap, cap, INK, 'end'))
    o.append(text('commits deep', BOLD, 33, W - 48, MAP_BOTTOM + 160, INK, 'end'))
    first = datetime.date.fromisoformat(min(d['days']))
    started = (first - datetime.date.fromisoformat(d['since'])).days > 7   # 数え始めた日より後に最初のコミットがある
    o.append(text(f'Drilling since {first:%B} {first.day}' if started else 'in the last year', REGULAR, 25, W - 48, MAP_BOTTOM + 196, INK, 'end'))
    return o


def strata(s, defs):
    """地層。竪穴の裏には描かない(光が落ちるたびに地層まで描き直すのを避ける)。"""
    left, right = [*range(0, 300, 15), int(SHAFT) - 28], [int(SHAFT) + 28, *range(375, W, 15), W]
    line = lambda c, xs: ' '.join(f'{x} {n1(s.edge(c, x))}' for x in xs)
    o, made = [], set()
    for l in s.layers:
        c = l['top']
        for i, (lang, n) in enumerate(l['parts']):
            fill = tone(l['color'], TONES[i % len(TONES)])
            shapes = [f'M{line(c, xs)} {line(c + n, xs[::-1])}Z' for xs in (left, right)]
            o += [f'<path d="{p}" fill="{fill}"/>' for p in shapes]
            if lang:
                pid = f'p{l["month"][5:]}{s.patterns[lang]}'
                if pid not in made:
                    made.add(pid); defs.append(pattern(pid, s.patterns[lang], mix(fill, l['dark'], .72)))
                o += [f'<path d="{p}" fill="url(#{pid})"/>' for p in shapes]
            c += n
        o += [f'<path d="M{line(c, xs)}" fill="none" stroke="{INK}" stroke-width="3"/>' for xs in (left, right)]
    rnd = random.Random(3)
    grass = ''.join(f'M{x + rnd.uniform(-3, 3):.0f} {GROUND-3}l{rnd.uniform(-4, 4):.0f} {-rnd.uniform(6, 15):.0f}' for x in range(6, W, 9))
    o.append(f'<path d="M0 {GROUND}H{W}" stroke="{INK}" stroke-width="7"/><path d="{grass}" stroke="{INK}" stroke-width="2.4" stroke-linecap="round"/>')
    return o


def cave(s, d, css, defs):
    """岩盤と、底にたまった水。水の中に ffmpeg-skill のスターの数を置く。"""
    b, wy, end, x = s.bottom, s.water, s.end, SHAFT
    edge = ' '.join(f'{q} {n1(s.edge(s.total, q))}' for q in range(0, W + 1, 15))
    rnd = random.Random(5)
    chips = ''.join(f'M{rnd.randint(10, 800)} {rnd.randint(int(b) + 36, int(end) - 20)}l{rnd.randint(10, 22)} {rnd.randint(-16, -6)}l{rnd.randint(10, 20)} {rnd.randint(8, 20)}' for _ in range(64))
    shape = (f'M{n1(x-44)} {n1(b-6)}L{n1(x-52)} {n1(b+66)}C{n1(x-120)} {n1(b+92)} 96 {n1(b+110)} 64 {n1(wy-10)}C40 {n1(wy+90)} 60 {n1(end-120)} 190 {n1(end-74)}'
             f'C360 {n1(end-34)} 560 {n1(end-40)} 700 {n1(end-86)}C800 {n1(end-120)} 812 {n1(wy+30)} 764 {n1(wy-50)}C700 {n1(b+126)} 520 {n1(b+104)} {n1(x+58)} {n1(b+66)}L{n1(x+44)} {n1(b-6)}Z')
    defs.append(f'<radialGradient id="water" gradientUnits="userSpaceOnUse" cx="{n1(x)}" cy="{n1(wy)}" r="520"><stop offset="0" stop-color="#7feaff"/>'
                '<stop offset=".28" stop-color="#1ba8dc"/><stop offset=".62" stop-color="#0f4f98"/><stop offset="1" stop-color="#0b1c52"/></radialGradient>'
                f'<clipPath id="cave"><path d="{shape}"/></clipPath>')
    o = [f'<path d="M{edge}L{W} {n1(end)}L0 {n1(end)}Z" fill="{ROCK}"/><path d="{chips}" fill="none" stroke="#22305f" stroke-width="2.4"/>',
         f'<path d="{shape}" fill="#050a20"/><g clip-path="url(#cave)"><rect y="{n1(wy)}" width="{W}" height="{n1(end-wy)}" fill="url(#water)"/>']
    for k in range(2):   # 波紋は水面より下の半分だけ描く
        o.append(f'<path class="rp" style="animation-delay:{delay(land() + k * .34)}" d="M{n1(x-26)} {n1(wy)}a26 5 0 0 0 52 0" fill="none" stroke="#dffaff" stroke-width="2.6" vector-effect="non-scaling-stroke"/>')
    o.append(f'<path d="M0 {n1(wy)}H{W}" stroke="#c9f6ff" stroke-width="3"/>')
    waves = ''.join(f'<path d="M-60 {n1(wy+34+j*42)}' + ''.join(f'q{26+j*3} {-9-j} {52+j*6} 0t{52+j*6} 0' for _ in range(9)) + f'" stroke-opacity="{.3-.045*j:.2f}"/>' for j in range(5))
    o.append(f'<g class="wave" fill="none" stroke="#bff4ff" stroke-width="3">{waves}</g>')
    n = num(d['stars']['featured'])
    cap = min(84, logo_cap(n, 470))
    tx, ty = 236, wy + 56
    o.append(f'<path class="hit" d="{star(166, ty + cap / 2 + 2, 50)}" fill="#fff"/>')
    o.append(logo(n, tx, ty, cap, '#ffffff'))
    o.append(text('stars on ffmpeg-skill', BOLD, 33, tx, ty + cap + 48, '#ffffff'))
    o.append(text('A local video editor for coding agents', REGULAR, 25, tx, ty + cap + 84, '#e3f8ff'))
    command, by = 'npx ffmpeg-skill setup', ty + cap + 128
    o.append(text('$', MONO, 26, tx, by, '#8fd8f5') + text(command, MONO, 26, tx + 26, by, '#ffffff'))
    o.append(f'<rect class="cursor" x="{n1(tx + 26 + width(command, MONO, 26) + 5)}" y="{n1(by-21)}" width="13" height="27" fill="#fff"/>')
    o.append(f'</g><path d="{shape}" fill="none" stroke="#4a6bd0" stroke-width="3.5"/>')
    css.append(f'.rp{{opacity:0;transform-origin:{n1(x)}px {n1(wy)}px;animation:rp {ORBIT}s cubic-bezier(.15,.6,.3,1) infinite}}'
               '@keyframes rp{0%{transform:scale(1);opacity:1}56%,100%{transform:scale(14);opacity:0}}'
               '.wave{animation:wave 6s steps(54) infinite alternate}'   # ゆっくり動くので、毎秒10コマほどで足りる
               '@keyframes wave{from{transform:translateX(-24px)}to{transform:translateX(30px)}}'
               '.cursor{animation:cursor 1.1s step-end infinite}@keyframes cursor{50%{opacity:0}}'
               f'.hit{{transform-origin:166px {n1(ty+cap/2+2)}px;animation:hit {ORBIT}s ease-out {delay(land() + .5)} infinite}}'
               f'@keyframes hit{{0%{{transform:scale(1);fill:#fff}}5%{{transform:scale(1.16);fill:{YELLOW}}}26%,100%{{transform:scale(1);fill:#fff}}}}')
    return o


def shaft(s, css):
    """竪穴、鋼管、掘っているドリル。"""
    b, x, l, r = s.bottom, SHAFT, SHAFT - HALF, SHAFT + HALF
    cased = s.y(next((q['bottom'] for q in s.layers if q['bottom'] >= .4 * s.total), s.total))
    o = [f'<rect x="{n1(l)}" y="{GROUND-6}" width="{2*HALF}" height="{n1(b-GROUND+8)}" fill="#070b1c"/>',
         f'<path d="M{n1(l)} {n1(cased)}V{n1(b)}M{n1(r)} {n1(cased)}V{n1(b)}" stroke="#0a0f24" stroke-width="5"/>',
         f'<path d="M{n1(l)} {GROUND-14}V{n1(cased)}M{n1(r)} {GROUND-14}V{n1(cased)}" stroke="#e9eef6" stroke-width="7"/>',
         '<path d="' + ''.join(f'M{n1(l-7)} {y}h14M{n1(r-7)} {y}h14' for y in range(GROUND + 60, int(cased), 96)) + f'" stroke="{INK}" stroke-width="3"/>',
         f'<path d="M{n1(x)} {GROUND-150}V{n1(b-34)}" stroke="#7d8aa8" stroke-width="13"/><path d="M{n1(x-2)} {GROUND-150}V{n1(b-34)}" stroke="#cdd6e8" stroke-width="4"/>',
         '<path d="' + ''.join(f'M{n1(x-10)} {y}h20' for y in range(GROUND + 110, int(b) - 60, 118)) + '" stroke="#e9eef6" stroke-width="9"/>',
         f'<g transform="translate({n1(x)} {n1(b-34)})"><path d="M-13 -30H13L22 0H-22Z" fill="#aeb9d0"/><g class="bit"><path d="M-36 0L36 0L27 27L14 14L0 34L-14 14L-27 27Z" fill="{YELLOW}"/>'
         f'<path d="M-22 4l8 9M-4 4l8 13M14 4l8 9" stroke="{INK}" stroke-width="4"/></g></g>']
    css.append('.bit{animation:bit .28s steps(1) infinite}@keyframes bit{50%{transform:scaleX(-.86)}}')
    rnd = random.Random(9)
    for k in range(3):   # 掘りくず
        a = rnd.uniform(-34, 34)
        o.append(f'<rect class="dust{k}" x="{n1(x+a)}" y="{n1(b-22)}" width="5" height="5" fill="{YELLOW}"/>')
        css.append(f'.dust{k}{{animation:dust{k} {.8+.2*k:.1f}s steps(10) infinite}}@keyframes dust{k}{{0%{{transform:none;opacity:1}}100%{{transform:translate({a*.5:.0f}px,{-rnd.uniform(50, 110):.0f}px);opacity:0}}}}')
    return o


def rig(css):
    """やぐらと、大きさの手がかりになる中継車と人。"""
    base, top, wide, slim, n = GROUND - 6, MAP_BOTTOM + 44, 66, 17, 6
    at = lambda y, side: n1(SHAFT + side * (slim + (wide - slim) * (y - top) / (base - top)))
    ys = [base - (base - top) * (1 - (1 - i / n) ** 1.12) for i in range(n + 1)]
    legs = f'M{at(base, -1)} {base}L{at(top, -1)} {top}M{at(base, 1)} {base}L{at(top, 1)} {top}'
    braces = ''.join(f'M{at(a, -1)} {n1(a)}L{at(b, 1)} {n1(b)}M{at(a, 1)} {n1(a)}L{at(b, -1)} {n1(b)}M{at(b, -1)} {n1(b)}H{at(b, 1)}' for a, b in zip(ys, ys[1:]))
    css.append('.wheel{animation:wheel 3s linear infinite}@keyframes wheel{to{transform:rotate(360deg)}}')
    return [f'<g fill="none" stroke="{INK}" stroke-linejoin="round"><path d="{braces}" stroke-width="3.2"/><path d="{legs}" stroke-width="7" stroke-linecap="round"/></g>',
            f'<g transform="translate({n1(SHAFT)} {top-6})"><g class="wheel"><circle r="21" fill="{YELLOW}" stroke="{INK}" stroke-width="5"/>'
            f'<path d="M-18 0H18M0 -18V18M-13 -13L13 13M-13 13L13 -13" stroke="{INK}" stroke-width="3.4"/></g></g>',
            # 中継車(屋根にパラボラアンテナ)
            f'<g transform="translate(40 {GROUND-3})"><path d="M0 -11V-46H72V-38H88L101 -25V-11Z" fill="{INK}"/><path d="M77 -33H86L94 -25H77Z" fill="{SKY}"/>'
            f'<path d="M8 -36H60M8 -27H40" stroke="{YELLOW}" stroke-width="4"/><path d="M24 -46V-54" stroke="{INK}" stroke-width="5"/>'
            f'<path d="M7 -70A23 23 0 0 0 41 -53Z" fill="{PAPER}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/><path d="M24 -61L36 -74" stroke="{INK}" stroke-width="3" stroke-linecap="round"/>'
            f'<circle cx="21" cy="-9" r="9" fill="{INK}" stroke="{SKY}" stroke-width="3"/><circle cx="80" cy="-9" r="9" fill="{INK}" stroke="{SKY}" stroke-width="3"/></g>',
            f'<g transform="translate(176 {GROUND-4})" fill="{INK}"><circle cx="0" cy="-40" r="5.5"/><path d="M-7 -33H7L9 -16H6L5 0H1L0 -13L-1 0H-5L-6 -16H-9Z"/></g>']


FOSSILS = (  # 古い機材が化石になって埋まっている
    ('VIDEO.', '<g transform="rotate(-9)"><path d="M-20 -38L-6 -54M8 -38L22 -58" fill="none"/><rect x="-50" y="-38" width="100" height="78" rx="12"/><rect x="-38" y="-27" width="60" height="54" rx="14" fill="#2b3350"/>'
               '<circle cx="36" cy="-14" r="5"/><circle cx="36" cy="4" r="5"/><path d="M30 20h12M30 27h12" fill="none" stroke-width="3"/></g>'),
    ('SOUND.', '<g transform="rotate(8)"><rect x="-54" y="-36" width="108" height="72" rx="7"/><rect x="-40" y="-25" width="80" height="34" rx="5" fill="#fffaf2"/>'
               '<circle cx="-20" cy="-8" r="10" fill="{layer}"/><circle cx="20" cy="-8" r="10" fill="{layer}"/><path d="M-32 36l7 -18H25l7 18" fill="none"/></g>'),
    ('CODE.', '<g transform="rotate(-6)"><path d="M-44 -44H34L46 -32V44H-44Z"/><rect x="-24" y="-44" width="46" height="28" fill="{dark}"/><rect x="8" y="-39" width="8" height="18" fill="#fffaf2" stroke="none"/>'
              '<rect x="-32" y="0" width="64" height="44" fill="#fffaf2"/><path d="M-22 14H22M-22 26H10" fill="none" stroke-width="3.4"/></g>'))


def marks(s, d, css):
    """右の横棒と月の見出し、節目、左の目盛り、化石。"""
    items = d['releases']['items']
    per_day = Counter(r['date'] for r in items)
    peak = max((per_day[k] for k in s.days if k in per_day), default=1)
    length = lambda n: 12 + (n / peak) ** .72 * (BAR_MAX - 12)
    o = []
    groups = []   # 灯る単位。薄い日が続くときは、14px分ずつまとめて灯す
    for day, (c0, c1) in s.days.items():
        if not per_day[day]: continue
        y0, h = s.y(c0), max(2.4, s.y(c1) - s.y(c0) - 1.6)
        bar = f'M{n1(BAR_X)} {n1(y0)}h{n1(length(per_day[day]))}v{n1(h)}H{n1(BAR_X)}z'
        o.append(f'<path d="{bar}" fill="{INK if s.layer_at((y0 + s.y(c1)) / 2)["ink"] == INK else PALE}"/>')
        if groups and y0 < groups[-1][0] + 14: groups[-1][1] += bar
        else: groups.append([y0, bar])
    # 光が通ると棒が灯る。数が多いので、なめらかに消さずに点けて消すだけにする(1コマごとの描き直しを避ける)
    o += [f'<path class="lit" style="animation-delay:{delay(passing(s, y0))}" d="{bars}"/>' for y0, bars in groups]
    css.append(f'.lit{{fill:{YELLOW};opacity:0;animation:lit {ORBIT}s step-end infinite}}@keyframes lit{{0%{{opacity:1}}13%,100%{{opacity:0}}}}')
    heads = month_labels(s, Counter(r['date'][:7] for r in items))
    pair = lambda n, unit, size, y, ink: text(num(n), BOLD, size, RIGHT - width(' ' + unit, REGULAR, size - 2), y, ink, 'end') + text(' ' + unit, REGULAR, size - 2, RIGHT, y, ink, 'end')
    rel = Counter(r['date'][:7] for r in items)
    for l, kind, y, _ in heads:
        if kind == 'line':
            o.append(logo(l['name'], RIGHT, y, 21, l['ink'], 'end'))
            o.append(text(f'{num(l["commits"])} commits', MEDIUM, 22, RIGHT - logo_width(l['name'], 21) - 13, y + 19, l['ink'], 'end'))
        else:
            cap, size, y1, y2 = (46, 27, 88, 122) if kind == 'large' else (30, 23, 56, 84)
            o += [logo(l['name'], RIGHT, y, cap, l['ink'], 'end'), pair(l['commits'], 'commits', size, y + y1, l['ink']), pair(rel[l['month']], 'releases', size, y + y2, l['ink'])]
    if items:
        for label, day, ty in milestones(s, per_day, items, [h[3] for h in heads]):
            y = s.y(sum(s.days[day]) / 2)
            ink, x0, xt, xm = s.layer_at(y)['ink'], BAR_X + length(per_day[day]) + 6, RIGHT - width(label, MEDIUM, 25) - 14, BAR_X + BAR_MAX + 20
            lead = f'H{n1(xt)}' if abs(ty - y) < 1 else f'H{n1(xm)}V{n1(ty)}H{n1(xt)}'
            o.append(f'<path d="M{n1(x0)} {n1(y)}{lead}" fill="none" stroke="{ink}" stroke-width="2.4" stroke-linejoin="round"/><circle cx="{n1(x0)}" cy="{n1(y)}" r="5" fill="{YELLOW}" stroke="{ink}" stroke-width="2.4"/>')
            o.append(text(label, MEDIUM, 25, RIGHT, ty + 9, ink, 'end'))
    step, big = ticks(s)
    o.append(f'<path d="M34 {GROUND}V{n1(s.bottom)}" stroke="{INK}" stroke-width="3"/>')
    for i in range(1, s.total * 5 // step + 1):
        y, main = s.y(i * step / 5), i % 5 == 0
        ink = s.layer_at(y)['ink']
        o.append(f'<path d="M34 {n1(y)}h{22 if main else 11}" stroke="{ink}" stroke-width="{3 if main else 2}"/>')
    o += [logo(num(c), 64, s.y(c) - 8, 16, s.layer_at(s.y(c))['ink']) for c in big]
    for (label, body), y in zip(FOSSILS, fossil_spots(s)):
        l = s.layer_at(y)
        o.append(f'<g transform="translate(205 {n1(y)})" fill="{mix(l["color"], "#ffffff", .7)}" stroke="{l["ink"]}" stroke-width="4" stroke-linejoin="round" stroke-linecap="round">'
                 + body.replace('{layer}', l['color']).replace('{dark}', l['dark']) + '</g>')
        o.append(logo(label, 205, y + 66, 21, s.layer_at(y + 76)['ink'], 'middle'))
    return o


# ---------------------- 光の動き ----------------------
def fallen(s, y): return FALL * max(0, (y - MOUTH) / (s.water - MOUTH)) ** .8      # 井戸の口から y まで落ちるのにかかる秒数
def passing(s, y): return ORBIT * DROP_AT + fallen(s, y)                           # 光が y を通る時刻
def land(): return ORBIT * DROP_AT + FALL                                          # 光が水面に着く時刻
def delay(t): return f'{t % ORBIT - ORBIT:.2f}s'                                   # 開いた瞬間から動いているように、負の遅れにする


def light(s, css):
    """輪を回る光と、7本目から水面へ落ちる光。"""
    turn, drop = 360 * 6 / 7, s.water - MOUTH
    period = math.ceil((FALL + .4) / ORBIT) * ORBIT
    keys = ''.join(f'{fallen(s, MOUTH + drop * j / 20) / period * 100:.2f}%{{transform:translateY({drop * j / 20:.0f}px);opacity:1}}' for j in range(21))
    css.append(f'.orbit{{transform-origin:{RX}px {RY}px;animation:orbit {ORBIT}s linear infinite}}'
               f'@keyframes orbit{{0%{{transform:rotate(0);opacity:1}}{DROP_AT*100:.0f}%{{transform:rotate({turn:.2f}deg);opacity:1}}{DROP_AT*100+1:.0f}%,100%{{transform:rotate({turn:.2f}deg);opacity:0}}}}'
               f'@keyframes fall{{{keys}{FALL / period * 100 + .2:.2f}%,100%{{transform:translateY({drop:.0f}px);opacity:0}}}}')
    o = [f'<g class="orbit"><circle cx="{RX}" cy="{RY-RR}" r="25" fill="{YELLOW}" fill-opacity=".4"/><circle cx="{RX}" cy="{RY-RR}" r="11" fill="{YELLOW}" stroke="{INK}" stroke-width="3"/></g>']
    x, y = n1(SHAFT), n1(MOUTH)
    for k in range(round(period / ORBIT)):
        css.append(f'.fall{k}{{opacity:0;animation:fall {period:.2f}s linear {ORBIT * (DROP_AT + k) - period:.2f}s infinite}}')
        o.append(f'<g class="fall{k}"><path d="M{n1(SHAFT-7)} {y}L{x} {n1(MOUTH-110)}L{n1(SHAFT+7)} {y}Z" fill="{YELLOW}" fill-opacity=".55"/><circle cx="{x}" cy="{y}" r="20" fill="{YELLOW}" fill-opacity=".35"/>'
                 f'<circle cx="{x}" cy="{y}" r="10" fill="#fff8cc" stroke="{YELLOW}" stroke-width="4"/></g>')
    return o


def well(d):
    s, css, defs = Section(d), [], []
    parts = [plan_view(css), surface(s, d, css), strata(s, defs), cave(s, d, css, defs), shaft(s, css), marks(s, d, css), rig(css), light(s, css)]
    title = (f'SEVENTHWELL, a cross-section of the seventh well: {num(s.total)} commits deep, one layer per month, '
             f'with {num(d["stars"]["featured"])} stars on ffmpeg-skill at the bottom.')
    return svg(W, round(s.end), title, ''.join(q for p in parts for q in p), ''.join(css), ''.join(defs))
