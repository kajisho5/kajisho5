"""一時的な調査用(取り込む前に消す)。ffmpeg-skill のスターの伸びと、タグの無いリリースの状態。"""
import collections, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import build as B
r = B.graphql('query($l:String!,$n:String!){repository(owner:$l,name:$n){releases(first:40,orderBy:{field:CREATED_AT,direction:DESC}){nodes{tagName isDraft isPrerelease publishedAt createdAt name}}}}', l=B.USER, n=B.FEATURED)['repository']['releases']['nodes']
print('DIAG untagged', json.dumps([n for n in r if n['tagName'].startswith('untagged-')]), flush=True)
days, cursor, n = collections.Counter(), None, 0
try:
    while True:
        d = B.graphql('query($l:String!,$n:String!,$c:String){repository(owner:$l,name:$n){stargazers(first:100,after:$c,orderBy:{field:STARRED_AT,direction:ASC}){pageInfo{hasNextPage endCursor} edges{starredAt}}}}', l=B.USER, n=B.FEATURED, c=cursor)['repository']['stargazers']
        for e in d['edges']: days[B.jst_date(e['starredAt'])] += 1; n += 1
        if not d['pageInfo']['hasNextPage']: break
        cursor = d['pageInfo']['endCursor']
except SystemExit as e: print('DIAG starerr', e, flush=True)
print('DIAG stardays', n, json.dumps(dict(sorted(days.items()))), flush=True)
