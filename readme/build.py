#!/usr/bin/env python3
"""プロフィールREADMEの画像(assets/*.svg)を作る。

- hero.svg     動くロゴと3つの計器。数字なし
- stats.svg    公開リポから数えた数字の枠(過去12か月のコミット・言語・PR・Issue、スター、リポ数)
- timeline.svg 公開リポのリリース履歴(月ごとの行に日ごとのマス)。載せないリポは RELEASE_EXCLUDE の説明を参照
- link-*.svg / footer.svg  リンクと末尾

READMEの画像は外部のフォントを読めないので、文字はすべてアウトライン(パス)にして埋め込む。
数字の枠は .github/workflows/readme.yml が毎日作り直す。手で更新する所はない。

ロゴの下とスターの内訳で名前を出すリポは ffmpeg-skill だけ。
リリースの履歴には、基盤とAppleのアプリを除いた公開リポの名前が出る。

使い方:
    pip install fonttools uharfbuzz
    GITHUB_TOKEN=... python3 readme/build.py           # GitHubから取って作る
    python3 readme/build.py --data readme/sample.json  # 手元の見本データで作る(確認用)
    python3 readme/build.py --dump data.json           # 取ったデータを書き出す

ロゴ文字(Good Times)はフォントを配らず、単語の形だけを readme/goodtimes.json に入れてある。
本文の書体 Geist は SIL Open Font License(readme/fonts/OFL.txt)。
"""
import datetime, json, math, os, pathlib, random, re, sys, time, urllib.error, urllib.request
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

ROOT = pathlib.Path(__file__).resolve().parent.parent
GT = json.loads((ROOT / 'readme' / 'goodtimes.json').read_text(encoding='utf-8'))
FONT_DIR = ROOT / 'readme' / 'fonts'
USER = 'kajisho5'
FEATURED = 'ffmpeg-skill'   # ロゴの下とスターの内訳で名前を出すリポ
# リリースの履歴に載せないリポ。載せるのは「下のどれにも当たらない公開リポ」だけ。
#   1) ここに名前を書いたもの(配布やインフラ用の基盤)
#   2) 主な言語が Swift のもの(Appleのアプリ)
#   3) TestFlight へ送るワークフローを持つもの(iPhoneアプリ)
# 2) に当たるが載せたいリポは RELEASE_INCLUDE に名前を書く。
RELEASE_EXCLUDE = {'tower', 'runway', 'hangar', 'kajisho5'}
RELEASE_INCLUDE = set()
W, H = 840, 800
SANS, BOLD, MONO = 'Geist-Regular.ttf', 'Geist-Bold.ttf', 'GeistMono-Regular.ttf'
G2, G3 = "#6b7079", "#454a52"   # 2番目・3番目の区分の灰色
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
            raise SystemExit(f"フォントがありません: {path}")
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


def hero():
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


# ====================== GitHubのデータ ======================
def graphql(query, **variables):
    token = os.environ.get('GITHUB_TOKEN')
    if not token:
        raise SystemExit("GITHUB_TOKEN がありません(手元で確かめるときは --data readme/sample.json)")
    req = urllib.request.Request('https://api.github.com/graphql',
                                 data=json.dumps(dict(query=query, variables=variables)).encode(),
                                 headers={'Authorization': f'bearer {token}', 'User-Agent': f'{USER}-profile-readme'})
    # GitHubは、混んでいるときや重い問い合わせに 502 などを返すことがある。時間を置いてやり直す。
    # 全部だめなら例外のまま止める(画像は前日のものが残り、実行は失敗として記録される)。
    for wait in (*RETRY_WAITS, None):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                res = json.loads(r.read())
            break
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            code = getattr(e, 'code', None)
            if wait is None or (code is not None and code not in RETRY_CODES): raise
            print(f"GitHubの一時的なエラー({code or e})。{wait}秒後にやり直します", flush=True)
            time.sleep(wait)
    if res.get('errors') or not res.get('data'):
        raise SystemExit(f"GitHubの応答がエラーです: {json.dumps(res.get('errors'), ensure_ascii=False)[:600]}")
    return res['data']


RETRY_CODES = {429, 500, 502, 503, 504}
RETRY_WAITS = (5, 15, 45, 90)   # やり直すまでの秒数
JST = datetime.timezone(datetime.timedelta(hours=9))


def jst_date(iso):
    """GitHubの時刻(世界標準時)を、日本時間の日付にする。"""
    return datetime.datetime.fromisoformat(iso.replace('Z', '+00:00')).astimezone(JST).date().isoformat()


def pages(query, path, **variables):
    """GraphQLの一覧を最後までたどり、nodes を順に返す。path は一覧までのキーの並び。"""
    cursor = None
    while True:
        d = graphql(query, cursor=cursor, **variables)
        for k in path: d = d[k]
        yield from d['nodes']
        if not d['pageInfo']['hasNextPage']: return
        cursor = d['pageInfo']['endCursor']


def fetch():
    """公開リポだけから数える。戻り値にはリポの名前を入れない(FEATURED を除く)。

    プロフィールの活動を非公開にしていると、GitHubの「活動の合計」と作者での検索は0件になる。
    そのため合計には頼らず、公開リポのコミット・PR・Issueを1件ずつ数える。
    """
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    since = now - datetime.timedelta(days=365)
    iso = lambda d: d.strftime('%Y-%m-%dT%H:%M:%SZ')
    uid = graphql('query($l:String!){user(login:$l){id}}', l=USER)['user']['id']
    repos = list(pages('''query($l:String!,$cursor:String){user(login:$l){
      repositories(ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC,first:100,after:$cursor){
        pageInfo{hasNextPage endCursor} nodes{name stargazerCount primaryLanguage{name}}}}}''', ['user', 'repositories'], l=USER))
    stars_total = sum(r['stargazerCount'] for r in repos)
    featured = next((r['stargazerCount'] for r in repos if r['name'] == FEATURED), None)
    if featured is None:
        raise SystemExit(f"{FEATURED} が公開リポの一覧にありません")
    # 1) リポごとの件数をまとめて取る(中身をたどるのは、0件でないリポだけ)
    totals = {}
    for i in range(0, len(repos), 10):   # まとめすぎると、GitHub側の制限時間を超えて 502 になる
        chunk = repos[i:i + 10]
        parts = ''.join(f'''r{k}:repository(owner:$l,name:{json.dumps(r["name"])}){{
          defaultBranchRef{{target{{... on Commit{{history(since:$since,author:{{id:$id}}){{totalCount}}}}}}}}
          pullRequests{{totalCount}} issues(filterBy:{{createdBy:$l}}){{totalCount}} releases{{totalCount}}
          wf:object(expression:"HEAD:.github/workflows"){{... on Tree{{entries{{name}}}}}}}}''' for k, r in enumerate(chunk))
        d = graphql(f'query($l:String!,$since:GitTimestamp!,$id:ID!){{{parts}}}', l=USER, since=iso(since), id=uid)
        for k, r in enumerate(chunk):
            n = d[f'r{k}']
            ref = n['defaultBranchRef']
            totals[r['name']] = dict(commits=ref['target']['history']['totalCount'] if ref else 0,
                                     prs=n['pullRequests']['totalCount'], issues=n['issues']['totalCount'],
                                     releases=n['releases']['totalCount'],
                                     testflight=any('testflight' in e['name'].lower() for e in ((n['wf'] or {}).get('entries') or [])))
    # 2) コミットの日付(週ごとの段と言語の割合に使う)
    start = (now.astimezone(JST).date() - datetime.timedelta(days=(now.astimezone(JST).weekday() + 1) % 7 + 52 * 7))
    weeks = [dict(start=(start + datetime.timedelta(days=7 * i)).isoformat(), count=0) for i in range(53)]
    langs, commits = {}, 0
    for r in repos:
        n = totals[r['name']]['commits']
        if not n: continue
        got = 0
        for c in pages('''query($l:String!,$name:String!,$since:GitTimestamp!,$id:ID!,$cursor:String){repository(owner:$l,name:$name){
          defaultBranchRef{target{... on Commit{history(since:$since,author:{id:$id},first:100,after:$cursor){
            pageInfo{hasNextPage endCursor} nodes{committedDate}}}}}}}''',
                       ['repository', 'defaultBranchRef', 'target', 'history'], l=USER, name=r['name'], since=iso(since), id=uid):
            got += 1
            day = datetime.datetime.fromisoformat(c['committedDate'].replace('Z', '+00:00')).astimezone(JST).date()
            idx = (day - start).days // 7
            if 0 <= idx < 53: weeks[idx]['count'] += 1
        commits += got
        lang = (r['primaryLanguage'] or {}).get('name')
        if lang: langs[lang] = langs.get(lang, 0) + got
    # 3) 自分が作ったPRとIssue(過去12か月)
    prs = dict(merged=0, open=0, closed=0)
    issues = dict(closed=0, open=0)
    for r in repos:
        if totals[r['name']]['prs']:
            for n in pages('''query($l:String!,$name:String!,$cursor:String){repository(owner:$l,name:$name){
              pullRequests(first:100,after:$cursor,orderBy:{field:CREATED_AT,direction:DESC}){
                pageInfo{hasNextPage endCursor} nodes{createdAt state author{login}}}}}''', ['repository', 'pullRequests'], l=USER, name=r['name']):
                if n['createdAt'] < iso(since): break   # 新しい順なので、ここから先は期間外
                if (n['author'] or {}).get('login', '').lower() == USER.lower(): prs[n['state'].lower()] += 1
        if totals[r['name']]['issues']:
            for n in pages('''query($l:String!,$name:String!,$cursor:String){repository(owner:$l,name:$name){
              issues(first:100,after:$cursor,filterBy:{createdBy:$l},orderBy:{field:CREATED_AT,direction:DESC}){
                pageInfo{hasNextPage endCursor} nodes{createdAt state}}}}''', ['repository', 'issues'], l=USER, name=r['name']):
                if n['createdAt'] < iso(since): break
                issues[n['state'].lower()] += 1
    def shown(r):
        if r['name'] in RELEASE_INCLUDE: return True
        if r['name'] in RELEASE_EXCLUDE or totals[r['name']]['testflight']: return False
        return (r['primaryLanguage'] or {}).get('name') != 'Swift'
    releases = []
    for r in repos:
        if not totals[r['name']]['releases'] or not shown(r): continue
        got = [n for n in pages('''query($l:String!,$name:String!,$cursor:String){repository(owner:$l,name:$name){
          releases(first:100,after:$cursor,orderBy:{field:CREATED_AT,direction:DESC}){
            pageInfo{hasNextPage endCursor} nodes{tagName publishedAt isDraft}}}}''', ['repository', 'releases'], l=USER, name=r['name'])
               if n['publishedAt'] and not n['isDraft'] and not n['tagName'].startswith('untagged-')]   # タグの無いリリースは名前を出せない
        releases += [dict(repo=r['name'], tag=n['tagName'], date=jst_date(n['publishedAt']), at=n['publishedAt']) for n in got]
        if got: print(f"releases: {r['name']} {len(got)}")
    releases.sort(key=lambda x: x['at'], reverse=True)
    for x in releases: del x['at']
    return dict(generated=iso(now), commits=commits, weeks=weeks, languages=sorted(langs.items(), key=lambda kv: -kv[1]),
                prs=prs, issues=issues, stars=dict(total=stars_total, featured=featured), repositories=len(repos),
                releases=dict(total=len(releases), items=releases))


# ====================== 部品 ======================
def svg(h, body, title, css=''):
    style = f'<style>{css}@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>' if css else ''
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}" role="img" aria-label="{title}">'
            f'<title>{title}</title>{style}<rect width="{W}" height="{h}" fill="{BG}"/>{body}</svg>\n')


def txt(s, font, size, x, y, fill, anchor="start"):
    return outline(s, font, size, x, y, fill, anchor)[0]


def rule(y): return f'<path d="M32 {y} H{W-32}" stroke="{LINE}" stroke-width="1.5"/>'
def num(n): return f'{n:,}'


def head(title, right, y=0):
    return txt(title, BOLD, 34, 32, y + 60, INK) + (txt(right, SANS, 21, W - 32, y + 60, DIM, "end") if right else '') + rule(y + 86)


def split_bar(y, parts, delay=0.0):
    """区分つきの横棒。parts は (値, 色)。合計が0なら地の色の棒だけ。左から伸びて現れる。"""
    total = sum(v for v, _ in parts)
    full = W - 64
    if not total:
        return f'<rect x="32" y="{y}" width="{full}" height="10" fill="{LINE}"/>'
    out, x = [], 32.0
    live = [(v, c) for v, c in parts if v]
    for i, (v, c) in enumerate(live):
        w = full * v / total
        out.append(f'<rect x="{x:.1f}" y="{y}" width="{max(w - (3 if i < len(live) - 1 else 0), 1.5):.1f}" height="10" fill="{c}"/>')
        x += w
    return f'<g class="grow" style="animation-delay:{delay:.2f}s">' + ''.join(out) + '</g>'


def legend(y, items, x=32):
    """■ 名前 値 を横に並べる。右端を越えたら折り返す。戻り値は (断片, 使った高さ)。"""
    out, cx, line = [], x, 0
    for name, val, col in items:
        f1, w1, _ = outline(name, SANS, 21, 0, 0, DIM)
        f2, w2, _ = outline(val, MONO, 21, 0, 0, INK)
        need = 24 + w1 + 10 + w2
        if cx + need > W - 32 and cx > x:
            cx, line = x, line + 1
        yy = y + line * 36
        out.append(f'<rect x="{cx:.1f}" y="{yy - 14}" width="13" height="13" fill="{col}"/>')
        out.append(txt(name, SANS, 21, cx + 24, yy, DIM)); out.append(txt(val, MONO, 21, cx + 24 + w1 + 10, yy, INK))
        cx += need + 36
    return ''.join(out), (line + 1) * 36


# ====================== 数字の枠 ======================
def stats(d):
    o = [head("GitHub", f"@{USER}")]
    y = 86
    # 過去12か月の活動: 週ごとの段(メーターと同じ緑・黄・赤)
    o.append(txt("Commits in the last year", SANS, 22, 32, y + 46, INK))
    o.append(txt(num(d['commits']), MONO, 24, W - 32, y + 46, INK, "end"))
    weeks = d['weeks'][-53:]
    peak = max([w['count'] for w in weeks] + [1])
    bw, base, segs = (W - 64) / len(weeks), y + 180, 12
    cells = []
    first_lit = next((k for k, w in enumerate(weeks) if w['count']), 0)
    for i, w in enumerate(weeks):
        lit = 0 if not w['count'] else max(1, round(w['count'] / peak * segs))
        x = 32 + i * bw
        if not lit:
            cells.append(f'<rect x="{x+1.5:.1f}" y="{base-6}" width="{bw-3:.1f}" height="6" fill="{LINE}"/>')
        else:   # 1本ずつ、左から順に下から立ち上がる
            cells.append(f'<g class="col" style="animation-delay:{0.3 + (i-first_lit)*0.05:.2f}s">' + ''.join(
                f'<rect x="{x+1.5:.1f}" y="{base-(k+1)*9+3}" width="{bw-3:.1f}" height="6" fill="{GREEN if k < 8 else AMBER if k < 11 else RED}"/>' for k in range(lit)) + '</g>')
    o.append(''.join(cells))
    last = None
    for i, w in enumerate(weeks):   # 月の数字は、その月が始まる週の位置に置く
        m = int(w['start'][5:7])
        if m != last and (i == 0 or int(w['start'][8:10]) <= 7):
            nxt = next((j for j in range(i + 1, len(weeks)) if int(weeks[j]['start'][5:7]) != m), len(weeks))
            if i or nxt - i >= 3:   # 左端の半端な月は、次の月の数字と重なるので出さない
                o.append(txt(str(m), MONO, 19, 32 + i * bw, base + 32, DIM))
        last = m
    y = base + 56; o.append(rule(y))
    # よく使う言語
    o.append(txt("Top languages by commit", SANS, 22, 32, y + 46, INK))
    langs = d['languages'][:5]
    lt = sum(v for _, v in d['languages'])
    cols = [GREEN, "#00c8c8", AMBER, "#c800c8", DIM]
    o.append(split_bar(y + 68, [(v, cols[i]) for i, (_, v) in enumerate(langs)], 1.9))
    if langs:
        half = (len(langs) + 1) // 2
        for i, (name, v) in enumerate(langs):
            cx, cy = (32 if i < half else W / 2 + 12), y + 122 + (i if i < half else i - half) * 40
            o.append(f'<rect x="{cx}" y="{cy-14}" width="13" height="13" fill="{cols[i]}"/>')
            o.append(txt(name, SANS, 22, cx + 26, cy, INK))
            o.append(txt(f"{v/lt*100:.1f}%", MONO, 22, (W / 2 - 12 if i < half else W - 32), cy, DIM, "end"))
        y += 122 + (half - 1) * 40 + 30
    else:
        o.append(txt("No public commits in this period", SANS, 21, 32, y + 122, DIM)); y += 152
    o.append(rule(y))
    # 件数
    o.append(txt("Stats, public repositories", SANS, 22, 32, y + 46, DIM)); y += 62
    p, s_, st = d['prs'], d['issues'], d['stars']
    rows = [("Pull requests", sum(p.values()), [("Merged", p['merged'], GREEN), ("Open", p['open'], G2), ("Closed", p['closed'], G3)]),
            ("Issues", sum(s_.values()), [("Closed", s_['closed'], GREEN), ("Open", s_['open'], G2)]),
            ("Stars", st['total'], [(FEATURED, st['featured'], GREEN), ("Others", st['total'] - st['featured'], G2)]),
            ("Repositories", d['repositories'], None)]
    for i, (name, total, parts) in enumerate(rows):
        if i: o.append(rule(y))
        o.append(txt(name, SANS, 22, 32, y + 50, INK)); o.append(txt(num(total), MONO, 34, W - 32, y + 54, INK, "end"))
        if parts is None:
            y += 84; continue
        o.append(split_bar(y + 76, [(v, col) for _, v, col in parts], 2.2 + i * 0.25))
        frag, h = legend(y + 122, [(n, num(v), col) for n, v, col in parts]); o.append(frag)
        y += 122 + h - 4
    css = (f".col{{transform-origin:0 {base}px;animation:rise 12s cubic-bezier(.2,.8,.2,1) infinite backwards}}"
           f"@keyframes rise{{0%{{transform:scaleY(0)}}5%,100%{{transform:scaleY(1)}}}}"
           f".grow{{transform-origin:32px 0;animation:grow 12s cubic-bezier(.6,0,.2,1) infinite backwards}}"
           f"@keyframes grow{{0%{{transform:scaleX(0)}}7%,100%{{transform:scaleX(1)}}}}")
    return svg(y + 16, ''.join(o), "GitHub activity in public repositories, last year", css)


# ====================== リリースの履歴 ======================
def timeline(d):
    rel = d['releases']
    items = rel['items']
    o = [head("Releases", f"{num(rel['total'])} releases")]
    y = 86
    today = jst_date(d['generated'])
    this_year = int(today[:4])
    if not items:
        o.append(txt("No releases yet", SANS, 22, 32, y + 56, DIM))
        return svg(y + 96, ''.join(o), "Releases")
    # 月ごとの行に、日ごとのマスを並べる(最初のリリースの月から今月まで。長くなったら直近12か月)
    per_day = {}
    for i in items: per_day[i['date']] = per_day.get(i['date'], 0) + 1
    peak = max(per_day.values())
    first = min(i['date'] for i in items)
    months, (yy_, mm_) = [], (this_year, int(today[5:7]))
    while (yy_, mm_) >= (int(first[:4]), int(first[5:7])) and len(months) < 12:
        months.append((yy_, mm_))
        yy_, mm_ = (yy_, mm_ - 1) if mm_ > 1 else (yy_ - 1, 12)
    months.reverse()
    x0, pitch, ch, rowp = 138, 20, 16, 24   # マスは正方形(16x16)
    for day in (1, 5, 10, 15, 20, 25, 30):
        w = outline(str(day), MONO, 17, 0, 0, DIM)[1]
        o.append(txt(str(day), MONO, 17, x0 + (day - 1) * pitch + (pitch - 4 - w) / 2, y + 52, DIM))
    shades = [LINE, "#1f6b4c", "#2aa06b", GREEN]
    for r, (yr, mo) in enumerate(months):
        yy = y + 68 + r * rowp
        o.append(txt(f"{yr}-{mo:02d}", MONO, 19, 32, yy + 15, INK))
        last_day = (datetime.date(yr + (mo == 12), mo % 12 + 1, 1) - datetime.timedelta(days=1)).day
        total = 0
        for day in range(1, last_day + 1):
            key = f"{yr}-{mo:02d}-{day:02d}"
            if key > today: break   # まだ来ていない日は描かない
            n = per_day.get(key, 0); total += n
            lvl = 0 if not n else 1 + min(2, int((n - 1) / max(peak - 1, 1) * 2.999))
            anim = f' class="cell" style="animation-delay:{(day-1)*0.05 + r*0.12:.2f}s"' if lvl else ''
            o.append(f'<rect{anim} x="{x0 + (day-1)*pitch}" y="{yy}" width="{pitch-4}" height="{ch}" fill="{shades[lvl]}"/>')
        o.append(txt(num(total), MONO, 19, W - 32, yy + 15, INK, "end"))
    o.append(f'<rect class="scan" x="{x0-3}" y="{y+62}" width="2" height="{len(months)*rowp+4}" fill="{INK}"/>')
    y += 68 + len(months) * rowp + 10
    lx = W - 32
    for label, col in (("More", None), (None, shades[3]), (None, shades[2]), (None, shades[1]), (None, shades[0]), ("Less", None)):
        if label:
            f, w, _ = outline(label, SANS, 19, 0, 0, DIM); lx -= w; o.append(txt(label, SANS, 19, lx, y + 20, DIM)); lx -= 10
        else:
            lx -= 18; o.append(f'<rect x="{lx}" y="{y+5}" width="18" height="18" fill="{col}"/>'); lx -= 6
    y += 56
    o.append(txt("Latest", SANS, 22, 32, y + 20, DIM)); y += 40; o.append(rule(y))
    for k, i in enumerate(items[:6]):
        if not k: o.append(f'<circle class="tally" cx="{W-38}" cy="{y+35}" r="6" fill="{RED}"/>')
        o.append(txt(i['date'], MONO, 21, 32, y + 42, DIM)); o.append(txt(f"{i['repo']} {i['tag']}"[:44], SANS, 23, 250, y + 42, INK))
        y += 64; o.append(rule(y))
    css = (f".cell{{animation:lit 10s linear infinite backwards}}@keyframes lit{{0%{{opacity:.2}}3%,100%{{opacity:1}}}}"
           f".scan{{opacity:0;animation:scan 10s linear infinite}}"
           f"@keyframes scan{{0%{{transform:translateX(0);opacity:.7}}16%{{transform:translateX({31*pitch}px);opacity:.7}}17%,100%{{transform:translateX({31*pitch}px);opacity:0}}}}"
           f".tally{{animation:tally 1.6s steps(1) infinite}}@keyframes tally{{50%{{opacity:.15}}}}")
    return svg(y + 28, ''.join(o), "Releases", css)


# ====================== リンクと末尾 ======================
def link(label):
    w, h = 272, 84
    f, tw, _ = outline(label, SANS, 22, 24, 52, INK)
    ax, ay, s = w - 24 - 14, 50, 14
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{label}"><title>{label}</title>'
            f'<rect width="{w}" height="{h}" fill="{BG}"/><rect x=".75" y=".75" width="{w-1.5}" height="{h-1.5}" fill="none" stroke="{LINE}" stroke-width="1.5"/>{f}'
            f'<style>.n{{animation:n 1.8s ease-in-out infinite}}@keyframes n{{50%{{transform:translate(4px,-4px)}}}}@media (prefers-reduced-motion:reduce){{.n{{animation:none}}}}</style>'
            f'<path class="n" d="M{ax} {ay} L{ax+s} {ay-s} M{ax+2} {ay-s} H{ax+s} V{ay-2}" stroke="{DIM}" stroke-width="2.2" fill="none" stroke-linecap="square"/></svg>\n')


def footer():
    g = GT['SEVENTHWELL']
    cx, cy, rr = 32 + 18, 62, 15
    pts = ring_pts(cx, cy, rr)
    wx, wy = pts[6]
    o = []
    for i, (x, y) in enumerate(pts):
        o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.2" fill="none" stroke="{INK}" stroke-width=".9"/>' if i == 6 else f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.7" fill="{INK}"/>')
    o.append(f'<circle class="fill" cx="{wx:.1f}" cy="{wy:.1f}" r="1.5" fill="{GLOW}"/>')
    o.append(f'<circle class="orbit" cx="{cx}" cy="{cy-rr}" r="2.7" fill="{GLOW}"/>')
    o.append(gt_path(g['d'], g['x'], 32 + 50, 50, 24, 'SEVENTHWELL', INK))
    o.append(rule(108))
    o.append(txt("© SEVENTHWELL", SANS, 20, 32, 152, DIM)); o.append(txt("seventh-well.com", SANS, 20, W - 32, 152, DIM, "end"))
    turn = 360 * 6 / 7
    css = (f".orbit{{opacity:0;transform-origin:{cx}px {cy}px;animation:orbit 7s linear infinite}}"
           f"@keyframes orbit{{0%{{transform:rotate(0);opacity:1}}70%{{transform:rotate({turn:.2f}deg);opacity:1}}72%,100%{{transform:rotate({turn:.2f}deg);opacity:0}}}}"
           f".fill{{transform-origin:{wx:.1f}px {wy:.1f}px;animation:fill 7s ease-out infinite}}"
           f"@keyframes fill{{0%,69%{{transform:scale(0)}}74%{{transform:scale(1.4)}}80%,92%{{transform:scale(1)}}100%{{transform:scale(0)}}}}")
    return svg(188, ''.join(o), "SEVENTHWELL", css)


LINKS = [("seventh-well.com", "link-web"), ("X", "link-x"), ("LinkedIn", "link-linkedin")]


def main(argv):
    if '--data' in argv:
        data = json.loads(pathlib.Path(argv[argv.index('--data') + 1]).read_text(encoding='utf-8'))
    else:
        data = fetch()
    if '--dump' in argv:
        pathlib.Path(argv[argv.index('--dump') + 1]).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    out = ROOT / 'assets'
    out.mkdir(exist_ok=True)
    files = {'hero.svg': hero(), 'stats.svg': stats(data), 'timeline.svg': timeline(data), 'footer.svg': footer()}
    files.update({f'{name}.svg': link(label) for label, name in LINKS})
    for name, body in files.items():   # 全部作れてから書く(途中で止まったら前日の画像を残す)
        (out / name).write_text(body, encoding='utf-8')
        print(f"assets/{name}: {len(body):,} bytes")


if __name__ == '__main__':
    main(sys.argv[1:])
