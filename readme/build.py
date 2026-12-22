#!/usr/bin/env python3
"""プロフィールREADMEの画像(assets/*.svg)を、GitHubの公開データから作る。

- well.svg   井戸の断面図(絵は well.py)。深さ=コミット、地層=月、岩の模様=言語、横棒=日ごとのリリース
- sheet.svg  図枠(絵は sheet.py)。凡例、最新のリリース、PR・Issue・公開リポの件数
- link-*.svg リンク

数字はすべて .github/workflows/readme.yml が毎日取り直す。手で更新する所はない。

名前を出すリポは、ffmpeg-skill と「最新のリリース」の5件だけ。
リリースの件数と一覧からは、基盤とAppleのアプリを除いている(RELEASE_EXCLUDE の説明を参照)。

使い方:
    pip install fonttools uharfbuzz
    GITHUB_TOKEN=... python3 readme/build.py           # GitHubから取って作る
    python3 readme/build.py --data readme/sample.json  # 手元の見本データで作る(確認用)
    python3 readme/build.py --dump data.json           # 取ったデータを書き出す

ロゴ書体(Good Times)はフォントを配らず、使う単語の形だけを readme/goodtimes.json に入れてある。
2以外の数字と、月の名前に使う B・F・J は、同じ骨格に合わせて作ったもの。
本文の書体 Geist は SIL Open Font License(readme/fonts/OFL.txt)。
"""
import datetime, json, os, pathlib, sys, time, urllib.error, urllib.request

from sheet import LINKS, link, sheet
from well import well

ROOT = pathlib.Path(__file__).resolve().parent.parent
USER = 'kajisho5'
FEATURED = 'ffmpeg-skill'   # スターの数を出すリポ
# リリースの件数と一覧に入れないリポ。入れるのは「下のどれにも当たらない公開リポ」だけ。
#   1) ここに名前を書いたもの(配布やインフラ用の基盤)
#   2) 主な言語が Swift のもの(Appleのアプリ)
#   3) TestFlight へ送るワークフローを持つもの(iPhoneアプリ)
# 2) に当たるが入れたいリポは RELEASE_INCLUDE に名前を書く。
RELEASE_EXCLUDE = {'tower', 'runway', 'hangar', 'kajisho5'}
RELEASE_INCLUDE = set()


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
    # 2) コミットの日付(深さと地層に使う)。言語は、そのリポの主な言語で数える
    days, months = {}, {}
    langs, commits = {}, 0
    for r in repos:
        if not totals[r['name']]['commits']: continue
        got, lang = 0, (r['primaryLanguage'] or {}).get('name')
        for c in pages('''query($l:String!,$name:String!,$since:GitTimestamp!,$id:ID!,$cursor:String){repository(owner:$l,name:$name){
          defaultBranchRef{target{... on Commit{history(since:$since,author:{id:$id},first:100,after:$cursor){
            pageInfo{hasNextPage endCursor} nodes{committedDate}}}}}}}''',
                       ['repository', 'defaultBranchRef', 'target', 'history'], l=USER, name=r['name'], since=iso(since), id=uid):
            got += 1
            day = jst_date(c['committedDate'])
            days[day] = days.get(day, 0) + 1
            month = months.setdefault(day[:7], {})
            month[lang or 'Other'] = month.get(lang or 'Other', 0) + 1
        commits += got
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
        lang = (r['primaryLanguage'] or {}).get('name')
        releases += [dict(repo=r['name'], tag=n['tagName'], lang=lang, date=jst_date(n['publishedAt']), at=n['publishedAt']) for n in got]
        if got: print(f"releases: {r['name']} {len(got)}")
    releases.sort(key=lambda x: x['at'], reverse=True)
    for x in releases: del x['at']
    limit = graphql('{rateLimit{limit used}}')['rateLimit']
    print(f"GitHubへの問い合わせ量: {limit['used']} / {limit['limit']}(1時間あたり)")
    return dict(generated=iso(now), since=jst_date(iso(since)), commits=commits, days=dict(sorted(days.items())),
                months=dict(sorted(months.items())), languages=sorted(langs.items(), key=lambda kv: -kv[1]),
                prs=prs, issues=issues, stars=dict(total=stars_total, featured=featured), repositories=len(repos),
                releases=dict(total=len(releases), items=releases))


def main(argv):
    if '--data' in argv:
        data = json.loads(pathlib.Path(argv[argv.index('--data') + 1]).read_text(encoding='utf-8'))
    else:
        data = fetch()
    if '--dump' in argv:
        pathlib.Path(argv[argv.index('--dump') + 1]).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    out = ROOT / 'assets'
    out.mkdir(exist_ok=True)
    files = {'well.svg': well(data), 'sheet.svg': sheet(data)}
    files.update({f'{name}.svg': link(label, share) for label, name, share in LINKS})
    for name, body in files.items():   # 全部作れてから書く(途中で止まったら前日の画像を残す)
        (out / name).write_text(body, encoding='utf-8')
        print(f"assets/{name}: {len(body):,} bytes")


if __name__ == '__main__':
    main(sys.argv[1:])
