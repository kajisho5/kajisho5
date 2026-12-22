"""一時的な調査用(取り込む前に消す)。リポの名前は出さず、集計だけを出す。"""
import collections, datetime, json, os, pathlib, sys, time, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import build as B
now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
iso = lambda d: d.strftime('%Y-%m-%dT%H:%M:%SZ')
since = iso(now - datetime.timedelta(days=365))
uid = B.graphql('query($l:String!){user(login:$l){id}}', l=B.USER)['user']['id']
repos = list(B.pages('''query($l:String!,$cursor:String){user(login:$l){repositories(ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC,first:100,after:$cursor){
  pageInfo{hasNextPage endCursor} nodes{name pushedAt createdAt stargazerCount primaryLanguage{name}}}}}''', ['user', 'repositories'], l=B.USER))
def totals(chunk):
    parts = ''.join(f'''r{k}:repository(owner:$l,name:{json.dumps(r["name"])}){{defaultBranchRef{{target{{... on Commit{{history(since:$since,author:{{id:$id}}){{totalCount}}}}}}}}
      pullRequests{{totalCount}} issues(filterBy:{{createdBy:$l}}){{totalCount}} releases{{totalCount}}}}''' for k, r in enumerate(chunk))
    t = time.time(); B.graphql(f'query($l:String!,$since:GitTimestamp!,$id:ID!){{{parts}}}', l=B.USER, since=since, id=uid); return round(time.time() - t, 1)
print('DIAG seconds30', [totals(repos[i:i+30]) for i in range(0, len(repos), 30)], flush=True)
print('DIAG seconds10', [totals(repos[i:i+10]) for i in range(0, len(repos), 10)], flush=True)
# 直近に更新されたリポ: 数えられているか(名前は出さない)
for k, r in enumerate(repos):
    if r['pushedAt'] < '2026-12-19T15:00:00Z': continue
    h = B.graphql('''query($l:String!,$n:String!,$id:ID!){repository(owner:$l,name:$n){defaultBranchRef{target{... on Commit{
      a:history(since:"2026-12-19T15:00:00Z"){totalCount nodes{author{email user{login}}}} b:history(since:"2026-12-19T15:00:00Z",author:{id:$id}){totalCount}}}} releases{totalCount}}}''', l=B.USER, n=r['name'], id=uid)['repository']
    t = (h['defaultBranchRef'] or {}).get('target') or {}
    who = collections.Counter(((n['author'] or {}).get('user') or {}).get('login') or 'unlinked:' + ((n['author'] or {}).get('email') or '?').split('@')[-1] for n in (t.get('a') or {}).get('nodes') or [])
    print('DIAG recent', k, r['pushedAt'], r['createdAt'][:10], (r['primaryLanguage'] or {}).get('name'), 'excluded' if r['name'] in B.RELEASE_EXCLUDE else '', 'all', (t.get('a') or {}).get('totalCount'), 'mine', (t.get('b') or {}).get('totalCount'), 'releases', h['releases']['totalCount'], dict(who), flush=True)
days, hours, langday = collections.Counter(), collections.Counter(), collections.defaultdict(collections.Counter)
for r in repos:
    ref = B.graphql('query($l:String!,$n:String!,$id:ID!,$s:GitTimestamp!){repository(owner:$l,name:$n){defaultBranchRef{target{... on Commit{history(since:$s,author:{id:$id}){totalCount}}}}}}', l=B.USER, n=r['name'], id=uid, s=since)['repository']['defaultBranchRef']
    if not ref or not ref['target']['history']['totalCount']: continue
    for c in B.pages('''query($l:String!,$name:String!,$since:GitTimestamp!,$id:ID!,$cursor:String){repository(owner:$l,name:$name){defaultBranchRef{target{... on Commit{history(since:$since,author:{id:$id},first:100,after:$cursor){
      pageInfo{hasNextPage endCursor} nodes{committedDate}}}}}}}''', ['repository', 'defaultBranchRef', 'target', 'history'], l=B.USER, name=r['name'], since=since, id=uid):
        t = datetime.datetime.fromisoformat(c['committedDate'].replace('Z', '+00:00')).astimezone(B.JST)
        days[t.date().isoformat()] += 1; hours[t.hour] += 1; langday[t.date().isoformat()[:7]][(r['primaryLanguage'] or {}).get('name') or '-'] += 1
print('DIAG days', json.dumps(dict(sorted(days.items()))), flush=True)
print('DIAG hours', json.dumps(dict(sorted(hours.items()))), flush=True)
print('DIAG langmonth', json.dumps({k: dict(v) for k, v in sorted(langday.items())}), flush=True)
print('DIAG created', json.dumps(dict(sorted(collections.Counter(r['createdAt'][:10] for r in repos).items()))), flush=True)
# ffmpeg-skill のスターの伸び(5ページおきに1件ずつ)
total = next(r['stargazerCount'] for r in repos if r['name'] == B.FEATURED)
stars = []
for page in range(1, total // 100 + 2, 5):
    req = urllib.request.Request(f'https://api.github.com/repos/{B.USER}/{B.FEATURED}/stargazers?per_page=100&page={page}', headers={'Authorization': f'bearer {os.environ["GITHUB_TOKEN"]}', 'Accept': 'application/vnd.github.star+json', 'User-Agent': 'diag'})
    try:
        with urllib.request.urlopen(req, timeout=60) as f: a = json.loads(f.read())
    except Exception as e: print('DIAG starerr', page, e, flush=True); break
    if a: stars.append([(page - 1) * 100 + 1, a[0]['starred_at']])
print('DIAG stars', total, json.dumps(stars), flush=True)
print('DIAG rate', json.dumps(B.graphql('{rateLimit{limit remaining used resetAt}}')), flush=True)
