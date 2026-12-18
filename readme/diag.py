"""一時的な調査用(原因が分かったら消す)。数字が0になる理由を切り分ける。"""
import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import build as B
def run(name, q, **v):
    try: print(name, json.dumps(B.graphql(q, **v), ensure_ascii=False)[:700])
    except SystemExit as e: print(name, 'ERR', e)
run('years', 'query($l:String!){user(login:$l){contributionsCollection{contributionYears hasAnyContributions hasAnyRestrictedContributions restrictedContributionsCount totalCommitContributions contributionCalendar{totalContributions}}}}', l=B.USER)
run('y2026', 'query($l:String!){user(login:$l){contributionsCollection(from:"2026-01-01T00:00:00Z",to:"2026-12-18T00:00:00Z"){totalCommitContributions totalRepositoryContributions totalPullRequestContributions contributionCalendar{totalContributions}}}}', l=B.USER)
run('search', '{a:search(query:"author:kajisho5 is:pr",type:ISSUE){issueCount} b:search(query:"author:kajisho5 is:issue",type:ISSUE){issueCount} c:search(query:"author:kajisho5 is:pr is:public created:>=2025-12-18",type:ISSUE){issueCount} d:search(query:"repo:kajisho5/kajisho5 is:pr",type:ISSUE){issueCount}}')
run('hist', 'query($l:String!){user(login:$l){id} repository(owner:$l,name:"ffmpeg-skill"){defaultBranchRef{target{... on Commit{history(since:"2025-12-18T00:00:00Z"){totalCount}}}}}}', l=B.USER)
run('other', '{user(login:"4ltena"){contributionsCollection{contributionCalendar{totalContributions}}}}')
run('rate', '{viewer{login} rateLimit{remaining limit}}')
