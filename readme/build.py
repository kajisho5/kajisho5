#!/usr/bin/env python3
"""プロフィールREADMEの画像 assets/profile.svg を作る。

READMEの画像は外部のフォントを読めないので、文字はすべてアウトライン(パス)にして埋め込む。
動きはSVGの中のCSSアニメーションだけで付ける。数字や日付は入れていないので、定期的な作り直しは要らない。

使い方:
    pip install fonttools uharfbuzz
    GEIST_DIR=<Geist-Regular.ttf / Geist-Bold.ttf / GeistMono-Regular.ttf のあるフォルダ> python3 readme/build.py

ロゴ文字(Good Times)はフォントを配らず、単語の形だけを readme/goodtimes.json に入れてある。
"""
import json, math, os, pathlib, random, re
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

ROOT = pathlib.Path(__file__).resolve().parent.parent
GT = json.loads((ROOT / 'readme' / 'goodtimes.json').read_text(encoding='utf-8'))
FONT_DIR = pathlib.Path(os.environ.get('GEIST_DIR', pathlib.Path.home() / '.fonts'))
W, H = 840, 800
BG, INK, DIM, LINE, GLOW = "#14161a", "#f2f0ea", "#8d929b", "#2a2e35", "#f5c542"
GREEN, AMBER, RED = "#39d98a", "#f5c542", "#ff5a4f"
BARS = ["#c8c8c8", "#c8c800", "#00c8c8", "#00c800", "#c800c8", "#c80000", "#0000c8"]
LOOP = 9  # 全体が1周する秒数

_fonts = {}


def outline(s, font_file, size, x, y, fill, anchor="start"):
    """文字列をパスにして返す。戻り値は (SVGの断片, 幅, 1文字ごとの送り幅)。"""
    if font_file not in _fonts:
        path = FONT_DIR / font_file
        if not path.exists():
            raise SystemExit(f"フォントがありません: {path}（GEIST_DIR で場所を指定してください）")
        _fonts[font_file] = (TTFont(path), hb.Font(hb.Face(path.read_bytes())))
    tt, hbf = _fonts[font_file]
    buf = hb.Buffer(); buf.add_str(s); buf.guess_segment_properties(); hb.shape(hbf, buf)
    k = size / tt['head'].unitsPerEm
    gs, order = tt.getGlyphSet(), tt.getGlyphOrder()
    pen = SVGPathPen(gs, ntos=lambda v: f"{v:.1f}".rstrip('0').rstrip('.'))
    cx, adv = 0.0, []
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        gs[order[info.codepoint]].draw(TransformPen(pen, (k, 0, 0, -k, cx + pos.x_offset * k, -pos.y_offset * k)))
        cx += pos.x_advance * k; adv.append(pos.x_advance * k)
    ox = x - cx if anchor == "end" else x
    return f'<path transform="translate({ox:.2f} {y})" d="{pen.getCommands()}" fill="{fill}"/>', cx, adv


def subpaths(d):
    """パスを輪郭ごとに分け、左端と右端のxを求める(命令は絶対座標の M L H V Q Z だけ)。"""
    out = []
    for sp in re.findall(r'M[^M]*', d):
        xs, x = [], 0
        for cmd, args in re.findall(r'([MLHVQZ])([^MLHVQZ]*)', sp):
            n = [float(v) for v in re.findall(r'-?\d+\.?\d*', args)]
            if cmd in 'MLQ':
                xs += n[0::2]; x = n[-2]
            elif cmd == 'H':
                xs += n; x = n[-1]
            elif cmd == 'V':
                xs.append(x)
        out.append((min(xs), max(xs), sp))
    return out


def split_words(key, gap):
    """輪郭の間が gap より広い所で単語に分ける(合言葉を VIDEO. / SOUND. / CODE. に分ける)。"""
    words, cur, right = [], [], None
    for lo, hi, sp in sorted(subpaths(GT[key]['d']), key=lambda s: s[0]):
        if right is not None and lo - right > gap:
            words.append(cur); cur = []
        cur.append((lo, hi, sp)); right = hi if right is None else max(right, hi)
    words.append(cur)
    if len(words) != 3:
        raise SystemExit(f"合言葉を3語に分けられませんでした: {len(words)}語")
    return [dict(x=min(s[0] for s in w), d=''.join(s[2] for s in w)) for w in words]


def gt_path(d, gx, x, y, cap, key, fill):
    s = cap / GT[key]['h']
    return f'<g transform="translate({x - gx*s:.2f} {y}) scale({s:.5f})"><path d="{d}" fill="{fill}"/></g>'


def ring_pts(cx, cy, r):
    return [(cx + r*math.cos(math.radians(-90 + i*360/7)), cy + r*math.sin(math.radians(-90 + i*360/7))) for i in range(7)]


def meter_keyframes(name, seed):
    """メーターの振れ。区切り(30個)の途中で止まらないよう、値は 1/30 刻みにする。"""
    r, v, out, n = random.Random(seed), 18, [], 16
    for i in range(n):
        v = max(8, min(29, v + r.choice([-6, -4, -2, 3, 5, 7])))
        out.append(f"{i*100/n:.2f}%{{transform:scaleX({v/30:.4f})}}")
    return f"@keyframes {name}{{{''.join(out)}}}"


def build():
    o = [f'<rect width="{W}" height="{H}" fill="{BG}"/>']
    # --- ロゴ: 7つの点の輪 + SEVENTHWELL ---
    wx0 = 32 + 104
    g = GT['SEVENTHWELL']
    cap = (W - 32 - wx0) * g['h'] / g['w']
    o.append(f'<clipPath id="wm"><rect class="wipe" x="{wx0}" y="60" width="{W-32-wx0}" height="{cap+20:.0f}"/></clipPath>')
    o.append('<g clip-path="url(#wm)">' + gt_path(g['d'], g['x'], wx0, 76, cap, 'SEVENTHWELL', INK) + '</g>')
    rcx, rcy, rr = 32 + 36, 76 + cap / 2, 31
    pts = ring_pts(rcx, rcy, rr)
    wx, wy = pts[6]
    for k in range(3):   # 井戸から広がる波紋
        o.append(f'<circle class="rip r{k}" cx="{wx:.1f}" cy="{wy:.1f}" r="10" fill="none" stroke="{GLOW}" stroke-width="2" vector-effect="non-scaling-stroke"/>')
    for i, (x, y) in enumerate(pts[:6]):
        o.append(f'<circle class="d{i}" cx="{x:.1f}" cy="{y:.1f}" r="5.4" fill="{INK}"/>')
    o.append(f'<circle cx="{wx:.1f}" cy="{wy:.1f}" r="4.6" fill="{BG}" stroke="{INK}" stroke-width="1.8"/>')
    o.append(f'<circle class="fill" cx="{wx:.1f}" cy="{wy:.1f}" r="3" fill="{GLOW}"/>')
    o.append(f'<g class="orbit"><circle cx="{rcx}" cy="{rcy-rr:.1f}" r="11" fill="{GLOW}" opacity=".22"/><circle cx="{rcx}" cy="{rcy-rr:.1f}" r="4.6" fill="{GLOW}"/></g>')
    # --- 3つの計器 ---
    y0, rowh, xi = 76 + cap + 62, 150, 250
    for i, wd in enumerate(split_words('VIDEO. SOUND. CODE.', 250)):
        y = y0 + i * rowh
        o.append(f'<path d="M32 {y:.1f} H{W-32}" stroke="{LINE}" stroke-width="1.5"/>')
        o.append(gt_path(wd['d'], wd['x'], 32, y + 62, 22, 'VIDEO. SOUND. CODE.', INK))
    # VIDEO: 波形モニター
    y, tr = y0, []
    for k in range(0, 541, 6):
        a = k / 540
        v = math.sin(a*math.pi*5)*0.55*math.sin(a*math.pi) + math.sin(a*math.pi*23)*0.12 + (0.25 if 0.42 < a < 0.58 else 0)
        tr.append(f'{xi+k},{y + 76 - v*52:.1f}')
    for gy in (30, 76, 122):
        o.append(f'<path d="M{xi} {y+gy:.1f} H{xi+540}" stroke="{LINE}" stroke-width="1" stroke-dasharray="2 6"/>')
    o.append(f'<polyline class="trace" points="{" ".join(tr)}" fill="none" stroke="{GREEN}" stroke-width="2.5" stroke-linejoin="round" pathLength="100"/>')
    # SOUND: レベルメーター2本
    y, seg, sw, gap = y0 + rowh, 30, 14, 4
    for ch in range(2):
        yy = y + 46 + ch * 38
        cell = lambda s, c: f'<rect x="{xi + s*(sw+gap)}" y="{yy:.1f}" width="{sw}" height="22" fill="{c}"/>'
        o.append(''.join(cell(s, LINE) for s in range(seg)))
        lit = ''.join(cell(s, GREEN if s < 20 else AMBER if s < 26 else RED) for s in range(seg))
        o.append(f'<clipPath id="m{ch}"><rect class="lv{ch}" x="{xi}" y="{yy:.1f}" width="{seg*(sw+gap)}" height="22"/></clipPath><g clip-path="url(#m{ch})">{lit}</g>')
    # CODE: 打ち込まれるコマンド
    y, cmd = y0 + 2 * rowh, "npx ffmpeg-skill setup"
    o.append(outline("$", 'GeistMono-Regular.ttf', 30, xi, y + 86, DIM)[0])
    frag, cmd_w, adv = outline(cmd, 'GeistMono-Regular.ttf', 30, xi + 36, y + 86, INK)
    if len(adv) != len(cmd) or max(adv) - min(adv) > 0.01:
        raise SystemExit("コマンドの文字幅がそろっていません(等幅フォントか確かめてください)")
    o.append(f'<clipPath id="ty"><rect class="type" x="{xi+36}" y="{y+50:.1f}" width="{cmd_w:.1f}" height="50"/></clipPath><g clip-path="url(#ty)">{frag}</g>')
    o.append(f'<rect class="cur" x="{xi+36}" y="{y+58:.1f}" width="16" height="34" fill="{INK}"/>')
    # --- ffmpeg-skill ---
    yb = y0 + 3 * rowh
    o.append(f'<path d="M32 {yb:.1f} H{W-32}" stroke="{LINE}" stroke-width="1.5"/>')
    o.append(outline("ffmpeg-skill", 'Geist-Bold.ttf', 44, 32, yb + 66, INK)[0])
    o.append(outline("A local video editor for coding agents", 'Geist-Regular.ttf', 22, 32, yb + 104, DIM)[0])
    ax, ay, s = W - 32 - 22, yb + 70, 22
    o.append(f'<path class="nudge" d="M{ax} {ay:.1f} L{ax+s} {ay-s:.1f} M{ax+3} {ay-s:.1f} H{ax+s} V{ay-3:.1f}" stroke="{INK}" stroke-width="3" fill="none" stroke-linecap="square"/>')
    # --- カラーバー(最前面): 最初は大きく、すぐ細い帯に畳まれる ---
    bw = W / 7
    o.append('<g class="bars">' + ''.join(f'<rect x="{i*bw:.1f}" y="0" width="{bw+1:.1f}" height="200" fill="{c}"/>' for i, c in enumerate(BARS)) + '</g>')

    n = len(cmd)
    passes = []
    for i in range(6):   # 光が通った点が順に光る
        a = 28 + i * 34 / 6
        passes.append(f".d{i}{{animation:p{i} {LOOP}s linear infinite}}@keyframes p{i}{{0%,{a-2:.1f}%{{fill:{INK}}}{a+.6:.1f}%{{fill:{GLOW}}}{a+6:.1f}%,100%{{fill:{INK}}}}}")
    turn = 360 * 6 / 7
    css = f"""
.bars{{transform-origin:0 0;animation:bars {LOOP}s cubic-bezier(.7,0,.2,1) infinite}}
@keyframes bars{{0%,9%{{transform:scaleY(1)}}16%,96%{{transform:scaleY(.05)}}100%{{transform:scaleY(1)}}}}
.wipe{{transform-origin:{wx0}px 0;animation:wipe {LOOP}s cubic-bezier(.7,0,.2,1) infinite}}
@keyframes wipe{{0%,12%{{transform:scaleX(0)}}26%,100%{{transform:scaleX(1)}}}}
.orbit{{transform-origin:{rcx}px {rcy:.1f}px;animation:orbit {LOOP}s linear infinite}}
@keyframes orbit{{0%,26%{{transform:rotate(0);opacity:0}}28%{{transform:rotate(0);opacity:1}}62%{{transform:rotate({turn:.2f}deg);opacity:1}}64%,100%{{transform:rotate({turn:.2f}deg);opacity:0}}}}
.fill{{transform-origin:{wx:.1f}px {wy:.1f}px;animation:fill {LOOP}s ease-out infinite}}
@keyframes fill{{0%,61%{{transform:scale(0)}}65%{{transform:scale(1.3)}}70%,92%{{transform:scale(1)}}100%{{transform:scale(0)}}}}
.rip{{transform-origin:{wx:.1f}px {wy:.1f}px;opacity:0;animation:rip {LOOP}s cubic-bezier(.2,.6,.3,1) infinite}}
.r1{{animation-delay:.3s}}.r2{{animation-delay:.6s}}
@keyframes rip{{0%,62%{{transform:scale(1);opacity:0}}63%{{opacity:.85}}93%,100%{{transform:scale(34);opacity:0}}}}
{''.join(passes)}
.trace{{stroke-dasharray:100;animation:trace 3s linear infinite}}
@keyframes trace{{0%{{stroke-dashoffset:100}}70%,100%{{stroke-dashoffset:0}}}}
.lv0,.lv1{{transform-origin:{xi}px 0}}
.lv0{{animation:lv0 2.25s step-end infinite}}.lv1{{animation:lv1 3s step-end infinite}}
{meter_keyframes('lv0', 3)}{meter_keyframes('lv1', 8)}
.type{{transform-origin:{xi+36}px 0;animation:type {LOOP}s steps({n}) infinite}}
@keyframes type{{0%,30%{{transform:scaleX(0)}}60%,100%{{transform:scaleX(1)}}}}
.cur{{animation:cur {LOOP}s steps({n}) infinite,blink 1s steps(1) infinite}}
@keyframes cur{{0%,30%{{transform:translateX(0)}}60%,100%{{transform:translateX({cmd_w:.1f}px)}}}}
@keyframes blink{{50%{{opacity:0}}}}
.nudge{{animation:nudge 1.8s ease-in-out infinite}}
@keyframes nudge{{50%{{transform:translate(5px,-5px)}}}}
/* 「視差効果を減らす」設定では止めて、出来上がった絵を見せる */
@media (prefers-reduced-motion:reduce){{
*{{animation:none!important}}
.bars{{transform:scaleY(.05)}}.orbit{{opacity:0}}.cur{{transform:translateX({cmd_w:.1f}px)}}
.lv0{{transform:scaleX(.6)}}.lv1{{transform:scaleX(.7)}}.trace{{stroke-dasharray:none}}
}}
"""
    css = re.sub(r'\n+', '', css)
    title = "SEVENTHWELL. VIDEO. SOUND. CODE. ffmpeg-skill: a local video editor for coding agents."
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{title}">'
            f'<title>{title}</title><style>{css}</style>{"".join(o)}</svg>\n')


if __name__ == '__main__':
    out = ROOT / 'assets' / 'profile.svg'
    out.parent.mkdir(exist_ok=True)
    out.write_text(build(), encoding='utf-8')
    print(f"{out.relative_to(ROOT)}: {out.stat().st_size:,} bytes")
