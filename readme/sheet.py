"""sheet.svg: 断面図の下につく図枠(模様の凡例、最新のリリース、件数)と、その下のリンク3枚。"""
import random
from collections import Counter

from draw import (BOLD, INK, MEDIUM, PAPER, REGULAR, SUB, W, assign_patterns, fit, mix, n1, num, pattern, svg, text, width)
from well import MONTHS, TONES, tone

EDGE = 48                                   # 左右の余白
# リンク: (表示名, ファイル名, README.md での幅の%)。合計を100未満にして、3枚が必ず1行に並ぶようにする
LINKS = [('seventh-well.com', 'link-web', 41.9), ('X', 'link-x', 24.7), ('LinkedIn', 'link-linkedin', 33.3)]
COLUMNS = (0, W * .419, W * .666)           # 上の表の区切り。下に並ぶリンクの境目とそろえる
LATEST = 5
WOOD, GROOVE, TAG = '#c9965a', '#1b2238', '#f7f3e6'


def legend(d, patterns, defs, y):
    """岩の模様と言語の対応。割合はコミット数で出す。"""
    total, share = sum(v for _, v in d['languages']), dict(d['languages'])
    o, col = [], (W - 2 * EDGE) / 3
    for i, (lang, name) in enumerate(patterns.items()):
        x, yy = EDGE + (i % 3) * col, y + (i // 3) * 76
        defs.append(pattern(f'k{name}', name, '#7a4c05'))
        o.append(f'<rect x="{n1(x)}" y="{yy}" width="66" height="50" fill="{MONTHS[9][1]}"/><rect x="{n1(x)}" y="{yy}" width="66" height="50" fill="url(#k{name})" stroke="{INK}" stroke-width="2.5"/>')
        label, size = fit(lang, MEDIUM, 25, col - 90)
        o.append(text(label, MEDIUM, size, x + 80, yy + 22, INK) + text(f'{share[lang] / total * 100:.0f}%', REGULAR, 24, x + 80, yy + 50, SUB))
    return o, y + ((len(patterns) + 2) // 3) * 76 - 26


def latest(items):
    """リポごとに最新の1件だけを、新しい順に選ぶ(同じリポの連続した更新で埋まらないように)。"""
    out, seen = [], set()
    for r in items:
        if r['repo'] in seen: continue
        seen.add(r['repo']); out.append(r)
        if len(out) == LATEST: break
    return out


def core_box(d, patterns, defs, y):
    """最新のリリースを、掘り出した岩の芯を並べる木箱として描く。芯の色は月、模様は言語。"""
    items = latest(d['releases']['items'])
    x0, x1, row, pad = EDGE, W - EDGE, 66, 12
    h = pad * 2 + row * len(items) - 8
    o = [f'<rect x="{x0}" y="{y}" width="{x1-x0}" height="{h}" rx="4" fill="{WOOD}" stroke="{INK}" stroke-width="3"/>',
         '<path d="' + ''.join(f'M{x0+30+q*171} {y+h-5}h{38+q*9}M{x0+84+q*163} {y+6}h{52-q*6}' for q in range(4)) + f'" stroke="{mix(WOOD, INK, .25)}" stroke-width="2" stroke-linecap="round"/>']
    order = list(patterns)
    for i, r in enumerate(items):
        ry, rh = y + pad + i * row, row - 8
        cx, cy, ch = x0 + pad + 8, ry + 6, rh - 12
        name, color, dark = MONTHS[int(r['date'][5:7])]
        lang = r.get('lang')
        fill = tone(color, TONES[order.index(lang) % len(TONES)] if lang in order else TONES[-1])
        o.append(f'<rect x="{x0+pad}" y="{ry}" width="{x1-x0-pad*2}" height="{rh}" fill="{GROOVE}"/>')
        core = f'x="{cx}" y="{cy}" width="{x1-pad-8-cx}" height="{ch}" rx="5"'
        o.append(f'<rect {core} fill="{fill}"/>')
        if lang in patterns:
            defs.append(pattern(f'c{i}', patterns[lang], mix(fill, dark, .8))); o.append(f'<rect {core} fill="url(#c{i})"/>')
        o.append(f'<rect {core} fill="url(#round)"/>')
        rnd = random.Random(f'{r["repo"]} {r["tag"]}')   # 割れ目の位置は、リリースごとに決まった形にする
        for q in (rnd.uniform(44, 86), rnd.uniform(118, 168)):
            pts = ''.join(f'l{rnd.uniform(3, 8) * (1 if k % 2 else -1):.0f} {ch / 4:.1f}' for k in range(4))
            o.append(f'<path d="M{cx + q:.0f} {cy}{pts}" fill="none" stroke="{GROOVE}" stroke-width="3.4"/>')
        # 荷札: リポ名、バージョン、日付
        tx, right = x0 + 214, x1 - pad - 14
        o.append(f'<path d="M{tx+14} {ry+7}H{right}V{ry+rh-7}H{tx+14}L{tx} {ry+rh/2+8:.0f}V{ry+rh/2-8:.0f}Z" fill="{TAG}" stroke="{INK}" stroke-width="2.5" stroke-linejoin="round"/><circle cx="{tx+16}" cy="{ry+rh/2:.0f}" r="4" fill="{GROOVE}"/>')
        date = r['date'][5:].replace('-', '/')
        limit = right - 16 - width(date, REGULAR, 24) - 20 - (tx + 32)
        tag, tsize = fit(r['tag'], REGULAR, 24, limit * .4)
        repo, size = fit(r['repo'], MEDIUM, 27, limit - 12 - width(tag, REGULAR, tsize))
        base = ry + rh / 2 + 9
        o += [text(repo, MEDIUM, size, tx + 32, base, INK), text(tag, REGULAR, tsize, tx + 44 + width(repo, MEDIUM, size), base, SUB), text(date, REGULAR, 24, right - 16, base, SUB, 'end')]
    return o, y + h


def table(d, y):
    """件数の表。公開リポだけを数えている。"""
    prs, issues = d['prs'], d['issues']
    cells = [(num(sum(prs.values())), 'pull requests', f'{num(prs["merged"])} merged', f'{num(prs["open"])} open, {num(prs["closed"])} closed'),
             (num(sum(issues.values())), 'issues', f'{num(issues["closed"])} closed', f'{num(issues["open"])} open'),
             (num(d['repositories']), 'repositories', 'public only', f'{num(d["stars"]["total"])} stars in all')]
    bottom = y + 154
    o = [f'<path d="M0 {y}H{W}M0 {bottom}H{W}' + ''.join(f'M{n1(c)} {y}V{bottom}' for c in COLUMNS[1:]) + f'" stroke="{INK}" stroke-width="2.5"/>']
    for c, right, (value, unit, *notes) in zip(COLUMNS, (*COLUMNS[1:], W), cells):
        x = c + (EDGE if not c else 28)
        o += [text(value, BOLD, 33, x, y + 44, INK), text(unit, REGULAR, 24, x, y + 74, INK)]
        for i, note in enumerate(notes):
            note, size = fit(note, REGULAR, 24, right - x - 12)
            o.append(text(note, REGULAR, size, x, y + 104 + i * 30, SUB))
    return o, bottom


def sheet(d):
    patterns, defs = assign_patterns([k for k, _ in d['languages']]), []
    defs.append('<linearGradient id="round" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".12"/><stop offset=".22" stop-color="#fff" stop-opacity=".38"/>'
                '<stop offset=".5" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".45"/></linearGradient>')
    key, y = legend(d, patterns, defs, 46)
    how = 'Depth: commits. Layers: months. Bars: releases per day.'
    o = [*key, text(how, REGULAR, 25, EDGE, y + 46, INK)]
    y += 86
    if d['releases']['items']:
        o += [f'<path d="M0 {y}H{W}" stroke="{INK}" stroke-width="2.5"/>', text('Latest releases', BOLD, 33, EDGE, y + 56, INK), text(f'{num(d["releases"]["total"])} in total', REGULAR, 25, W - EDGE, y + 55, SUB, 'end')]
        box, y = core_box(d, patterns, defs, y + 80)
        o += box; y += 40
    cells, y = table(d, y)
    o += cells
    title = 'Legend of the section, the latest releases, and counts of pull requests, issues and public repositories.'
    return svg(W, round(y), title, f'<rect width="{W}" height="{round(y)}" fill="{PAPER}"/><path d="M0 2H{W}" stroke="{INK}" stroke-width="4"/>' + ''.join(o), defs=''.join(defs))


def link(label, share):
    """リンク1枚。左端の縦線は、上の表の区切りの続き。"""
    w = n1(W * share / 100)
    first = label == LINKS[0][0]
    x = EDGE if first else 28
    ax = x + width(label, BOLD, 27) + 12
    css = '.go{animation:go 1.8s ease-in-out infinite}@keyframes go{50%{transform:translate(4px,-4px)}}'
    line = f'<path d="M0 86.5H{w}{"" if first else "M0 0V88"}" stroke="{INK}" stroke-width="3"/>'
    return svg(w, 88, label, f'<rect width="{w}" height="88" fill="{PAPER}"/>{line}{text(label, BOLD, 27, x, 52, INK)}'
               f'<path class="go" d="M{n1(ax)} 50l15 -15m-12 0h12v12" fill="none" stroke="{INK}" stroke-width="3.6"/>', css)
