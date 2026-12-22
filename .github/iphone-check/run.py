"""一時的な確認用: iPhoneシミュレータのSafariで、いまのREADMEと新しいREADMEを開き、表示と動きの滑らかさを調べる"""
import base64, http.server, json, pathlib, subprocess, sys, threading, time, urllib.parse
root = pathlib.Path(sys.argv[1]); css = (root / 'gh.css').read_text()
JS = '''const sleep=t=>new Promise(r=>setTimeout(r,t));(async()=>{await sleep(3000);for(const y of [0,560,1120]){scrollTo(0,y);await sleep(900);
let n=0,t0=performance.now();await new Promise(d=>{(function f(){n++;performance.now()-t0<3000?requestAnimationFrame(f):d()})()});
await fetch('/log?'+new URLSearchParams({page:document.title,y,fps:(n/((performance.now()-t0)/1000)).toFixed(1),w:innerWidth,dpr:devicePixelRatio,h:document.body.scrollHeight}))}
await fetch('/log?done='+document.title)})()'''
done = threading.Event()
import re
BASE = (root / 'new/assets/well.svg').read_text()
off = lambda s, names: re.sub(r'animation:(' + '|'.join(names) + r')(?=\d* )', r'x:\1', s)
ALL = ['orbit', 'fall', 'wheel', 'lit', 'bit', 'dust', 'rp', 'wave', 'hit']
VARIANTS = {'v-lit': off(BASE, ['lit']), 'v-water': off(BASE, ['rp', 'wave', 'hit']), 'v-drill': off(BASE, ['bit', 'dust', 'wheel']), 'v-light': off(BASE, ['orbit', 'fall']),
            'v-pattern': re.sub(r'<path d="[^"]*" fill="url\(#p\d+\w+\)"/>', '', BASE), 'only-light': off(BASE, [a for a in ALL if a not in ('orbit', 'fall')]), 'only-lit': off(BASE, [a for a in ALL if a != 'lit']),
            'only-wheel': off(BASE, [a for a in ALL if a != 'wheel']), 'still': off(BASE, ALL)}
import shutil
for k, v in VARIANTS.items():
    shutil.copytree(root / 'new', root / k); (root / k / 'assets/well.svg').write_text(v)
for name in ('old', 'new', *VARIANTS):
    md = (root / name / 'README.md').read_text().replace('src="assets/', f'src="/{name}/assets/')
    (root / f'{name}.html').write_text(f'<!doctype html><title>{name}</title><meta name="viewport" content="width=device-width,initial-scale=1"><style>{css} body{{margin:0;background:#0d1117}}.markdown-body{{padding:16px}}</style><article class="markdown-body"><p>{md}</p></article><script>{JS}</script>')
def sim(*a): return subprocess.run(['xcrun', 'simctl', *a], check=True, capture_output=True, text=True).stdout
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(s, *a): super().__init__(*a, directory=str(root))
    def log_message(s, *a): pass
    def do_GET(s):
        if not s.path.startswith('/log?'): return super().do_GET()
        q = dict(urllib.parse.parse_qsl(s.path.split('?')[1]))
        if 'fps' in q:
            print('RESULT', json.dumps(q), flush=True)
            if q['page'] == 'new': sim('io', 'booted', 'screenshot', '--type=jpeg', str(root / f'{q["page"]}-{q["y"]}.jpg'))
        else: done.set()
        s.send_response(204); s.end_headers()
threading.Thread(target=http.server.ThreadingHTTPServer(('127.0.0.1', 8123), H).serve_forever, daemon=True).start()
devices = [d for os_, ds in sorted(json.loads(sim('list', 'devices', 'available', '-j'))['devices'].items()) if 'iOS' in os_ for d in ds if d['name'].startswith('iPhone')]
dev = next((d for d in reversed(devices) if d['name'].endswith(' Pro')), devices[-1]); print('device', dev['name'], flush=True)
sim('boot', dev['udid']); subprocess.run(['xcrun', 'simctl', 'bootstatus', dev['udid'], '-b'], check=True, capture_output=True); time.sleep(20)
for name in ('old', 'old', 'new', *VARIANTS, 'new'):
    done.clear(); sim('openurl', 'booted', f'http://127.0.0.1:8123/{name}.html')
    if not done.wait(120): print('TIMEOUT', name, flush=True); sim('io', 'booted', 'screenshot', '--type=jpeg', str(root / f'timeout-{name}.jpg'))
for f in sorted(root.glob('*.jpg')):
    if f.name.startswith(('new', 'timeout')):
        subprocess.run(['sips', '-Z', '1500', '-s', 'formatOptions', '55', str(f)], check=True, capture_output=True)
        print('JPEG', f.name, base64.b64encode(f.read_bytes()).decode(), flush=True)
