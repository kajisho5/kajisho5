"""画像づくりの共通部品: 文字のアウトライン化、ロゴ書体、色の計算、SVGの外枠。

READMEの画像は外部のフォントを読めないので、文字はすべてパスにして埋め込む。
"""
import json, math, pathlib, re
import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

HERE = pathlib.Path(__file__).resolve().parent
W = 840                      # 画像の幅。README の表示幅に合わせて縮む(スマホでは約0.43倍)
REGULAR, MEDIUM, BOLD, MONO = 'Geist-Regular.ttf', 'Geist-Medium.ttf', 'Geist-Bold.ttf', 'GeistMono-Regular.ttf'
INK, SUB, PAPER, YELLOW = '#121a30', '#44506b', '#dbe7e3', '#ffd60a'
LOGO = json.loads((HERE / 'goodtimes.json').read_text(encoding='utf-8'))
CAP = 727                    # ロゴ書体の、元データでの字の高さ

_fonts = {}


def n1(v):
    """小数第1位まで。余分な0は落とす。"""
    s = f'{v:.1f}'
    return s.rstrip('0').rstrip('.') if '.' in s else s


def num(n): return f'{n:,}'


# ---------------------- 本文の書体(Geist) ----------------------
def _shape(s, font, size):
    if font not in _fonts:
        path = HERE / 'fonts' / font
        if not path.exists():
            raise SystemExit(f'フォントがありません: {path}')
        _fonts[font] = (TTFont(path), hb.Font(hb.Face(path.read_bytes())))
    tt, hbf = _fonts[font]
    buf = hb.Buffer(); buf.add_str(s); buf.guess_segment_properties(); hb.shape(hbf, buf)
    k, x, runs = size / tt['head'].unitsPerEm, 0.0, []
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        runs.append((tt.getGlyphOrder()[info.codepoint], x + pos.x_offset * k, -pos.y_offset * k))
        x += pos.x_advance * k
    return tt.getGlyphSet(), k, runs, x


def width(s, font, size): return _shape(s, font, size)[3]


def text(s, font, size, x, y, fill, anchor='start'):
    """文字列をパスにする。y は文字の下端(ベースライン)。"""
    glyphs, k, runs, w = _shape(s, font, size)
    pen = SVGPathPen(glyphs, ntos=n1)
    for name, gx, gy in runs:
        glyphs[name].draw(TransformPen(pen, (k, 0, 0, -k, gx, gy)))
    x -= {'start': 0, 'middle': w / 2, 'end': w}[anchor]
    return f'<path transform="translate({n1(x)} {n1(y)})" d="{pen.getCommands()}" fill="{fill}"/>'


def fit(s, font, size, limit, floor=19):
    """limit に収まる文字の大きさを返す。floor まで縮めても収まらなければ、末尾を省く。"""
    while size > floor and width(s, font, size) > limit: size -= 1
    if width(s, font, size) > limit:
        while len(s) > 1 and width(s + '…', font, size) > limit: s = s[:-1]
        s += '…'
    return s, size


# ---------------------- ロゴ書体(Good Times) ----------------------
def _letters(s):
    """[(字の形, x)] と全体の幅。登録してある単語は1つの形として、数字は1字ずつ並べる。"""
    if s in LOGO: return [(LOGO[s], 0)], LOGO[s]['w']
    out, x = [], 0
    for i, ch in enumerate(s):
        g = LOGO[ch]
        x += g['l'] if i else 0
        out.append((g, x)); x += g['w'] + (g['r'] if i < len(s) - 1 else 0)
    return out, x


def logo_width(s, cap): return _letters(s)[1] * cap / CAP
def logo_cap(s, w): return w * CAP / _letters(s)[1]


def logo(s, x, y, cap, fill, anchor='start', extra=''):
    """ロゴ書体の文字列。y は文字の上端、cap は字の高さ。"""
    letters, w = _letters(s)
    k = cap / CAP
    x -= {'start': 0, 'middle': w * k / 2, 'end': w * k}[anchor]
    body = ''.join(f'<path transform="translate({n1(gx)} 0)" d="{g["d"]}"/>' if gx else f'<path d="{g["d"]}"/>' for g, gx in letters)
    return f'<g transform="translate({n1(x)} {n1(y)}) scale({k:.5f})" fill="{fill}" {extra}>{body}</g>'


# ---------------------- 図形と色 ----------------------
def ring(cx, cy, r):
    """7つの点の輪。0番が真上で、時計回り。6番(7つ目)が白抜きの井戸。"""
    return [(cx + r * math.cos(math.radians(-90 + i * 360 / 7)), cy + r * math.sin(math.radians(-90 + i * 360 / 7))) for i in range(7)]


def star(cx, cy, r):
    pts = [(cx + q * math.sin(i * math.pi / 5), cy - q * math.cos(i * math.pi / 5)) for i in range(10) for q in [r if i % 2 == 0 else r * .45]]
    return 'M' + 'L'.join(f'{n1(x)} {n1(y)}' for x, y in pts) + 'Z'


def rgb(h): return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def mix(a, b, t):
    """色 a を、色 b へ t(0〜1)だけ寄せる。"""
    return '#' + ''.join(f'{round(p + (q - p) * t):02x}' for p, q in zip(rgb(a), rgb(b)))


def _light(h):
    c = [v / 255 for v in rgb(h)]
    c = [v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4 for v in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


def contrast(a, b):
    hi, lo = sorted((_light(a), _light(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def readable(bg):
    """その地の色の上で読みやすい方の文字色(濃紺か白)。"""
    return INK if contrast(INK, bg) >= contrast('#ffffff', bg) else '#ffffff'


# ---------------------- 言語ごとの岩の模様 ----------------------
PATTERNS = {
    'dots': (24, '<circle cx="6" cy="6" r="2.1"/><circle cx="18" cy="15" r="1.7"/><circle cx="9" cy="20" r="1.3"/>', ''),
    'brick': (36, '', '<path d="M0 1H36M0 19H36M9 1V19M27 19V37" stroke-width="2"/>'),
    'chevron': (28, '', '<path d="M3 9l6 6l6 -6M17 22l6 6l6 -6" stroke-width="2.4"/>'),
    'wave': (40, '', '<path d="M0 10q5 -7 10 0t10 0t10 0t10 0M-10 30q5 -7 10 0t10 0t10 0t10 0t10 0" stroke-width="2.2"/>'),
    'plus': (28, '', '<path d="M8 3v10M3 8h10M22 17v10M17 22h10" stroke-width="2.4"/>'),
    'dash': (26, '', '<path d="M4 4v9M17 15v9" stroke-width="2.6"/>'),
    'ring': (30, '', '<circle cx="8" cy="8" r="4.2" stroke-width="2.2"/><circle cx="23" cy="22" r="4.2" stroke-width="2.2"/>'),
    'hatch': (22, '', '<path d="M-2 13L13 -2M9 24L24 9" stroke-width="2.2"/>'),
    'diamond': (30, '', '<path d="M8 2l5 6l-5 6l-5 -6zM23 16l5 6l-5 6l-5 -6z" stroke-width="2"/>'),
}
LANGUAGE_PATTERN = {'Python': 'dots', 'HTML': 'brick', 'Rust': 'chevron', 'Swift': 'wave', 'C++': 'plus', 'TypeScript': 'dash',
                    'JavaScript': 'ring', 'C#': 'hatch', 'Go': 'diamond'}


def assign_patterns(languages, limit=6):
    """割合の多い順に limit 個の言語へ模様を割り当てる。決めていない言語には、空いている模様を使う。"""
    top = languages[:limit]
    used = {LANGUAGE_PATTERN[k] for k in top if k in LANGUAGE_PATTERN}
    spare = [p for p in PATTERNS if p not in used]
    return {k: LANGUAGE_PATTERN[k] if k in LANGUAGE_PATTERN else spare.pop(0) for k in top}


def pattern(pid, name, color):
    size, solid, lines = PATTERNS[name]
    return (f'<pattern id="{pid}" width="{size}" height="{size}" patternUnits="userSpaceOnUse">'
            + (f'<g fill="{color}">{solid}</g>' if solid else '') + (f'<g fill="none" stroke="{color}">{lines}</g>' if lines else '') + '</pattern>')


# ---------------------- SVGの外枠 ----------------------
def svg(w, h, title, body, css='', defs='', still=''):
    """css の動きは「視差効果を減らす」設定では止まる。still は止めたときに足す指定。"""
    style = f'<style>{re.sub(chr(10) + " *", "", css)}@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}{still}}}</style>' if css else ''
    # 表示の大きさが1画素に満たない端数で丸められると、縦横比を保つために端へ細い隙間ができる。none にして枠いっぱいに描く
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" preserveAspectRatio="none" role="img" aria-label="{title}">'
            f'<title>{title}</title>{style}{f"<defs>{defs}</defs>" if defs else ""}{body}</svg>\n')
