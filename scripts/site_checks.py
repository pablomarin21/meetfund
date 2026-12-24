"""Site checks: the first choice (investor or startup), onboarding in steps, matching rules, contact requests,
every language and view, sizes and themes. The directory API is mocked, so nothing reaches production.

  python3 scripts/serve.py                                          # in another shell: docs/ on 8772, as GitHub Pages serves it
  python3 scripts/site_checks.py                                    # local build
  python3 scripts/site_checks.py https://pablomarin21.github.io/meetfund/
  ONLY=C,D python3 scripts/site_checks.py                           # only those sections, in this process

Every section has its own browser and its own copy of the API, so three run at the same time (JOBS=1: one after another). One that
fails is run again on its own at the end: on a busy machine a fixed pause can fall short, and a real fault fails twice.
Needs Playwright with Chromium (ENGINE=webkit or ENGINE=firefox for the others). Wait with pg.wait_for_timeout, never time.sleep: sleeping blocks the mocked API."""
import sys, json, re, os, collections, subprocess, threading, time
import urllib.request as _ur, unicodedata as _ud
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8772/'
API = 'https://enzbrjqdxurrwdpoezxr.supabase.co/functions/v1/raised-startups'
LANGS = ['', 'es/', 'fr/', 'de/', 'it/', 'pt/']
ok = bad = 0
fails = []
def chk(name, cond, extra=''):
    global ok, bad
    if cond: ok += 1
    else:
        bad += 1; fails.append(name + (' :: ' + str(extra)[:300] if extra != '' else ''))
        print('  FAIL', name, str(extra)[:300])

NOW = '2026-12-20T20:00:00.000Z'
REG = {'Spain': 'EU', 'Germany': 'EU', 'United States': 'NA'}
PRIV = ('email', 'calendar', 'linkedin')
def startups0():
    base = {'about': 'Texto de prueba.', 'linkedin': '', 'website': '', 'traction': '', 'created': NOW, 'updated': NOW}
    return [
        {**base, 'id': 'sfin', 'name': 'ZZ Finlo', 'pitch': 'Treasury for small exporters.', 'sector': 'Fintech', 'stage': 'Seed', 'country': 'Spain', 'city': 'Madrid', 'target': 1500000, 'traction': '40 customers', 'calendar': 'https://calendly.com/zz/finlo', 'website': 'https://finlo.example', 'email': 'zz1@prueba.example', 'founder': 'Ana Prueba', 'role': 'CEO'},
        {**base, 'id': 'sai', 'name': 'ZZ Cortexa', 'pitch': 'Agents for claims handling.', 'sector': 'AI & data', 'stage': 'Series A', 'country': 'United States', 'city': 'Austin', 'target': 8000000, 'calendar': 'https://calendly.com/zz/cortexa', 'email': 'zz2@prueba.example', 'founder': 'Bo Test', 'role': 'CEO'},
        {**base, 'id': 'shea', 'name': 'ZZ Medra', 'pitch': 'Remote cardiac rehab.', 'sector': 'Health & medtech', 'stage': 'Pre-seed', 'country': 'Germany', 'city': 'Berlin', 'target': None, 'calendar': 'https://calendly.com/zz/medra', 'email': 'zz3@prueba.example', 'founder': 'Cy Test', 'role': 'CTO'},
    ]
def investors0():
    return [
        {'id': 'ia', 'name': 'ZZ Alba Ruiz', 'firm': 'ZZ Norte Capital', 'type': 'VC', 'sectors': ['Fintech'], 'stages': ['Seed'], 'regions': ['EU'], 'tmin': 500000, 'tmax': 2000000, 'thesis': 'European fintech at seed.', 'country': 'Spain', 'website': 'https://norte.example', 'linkedin': 'https://linkedin.com/in/zz-alba', 'calendar': '', 'email': '', 'created': NOW, 'updated': NOW},
        {'id': 'ib', 'name': 'ZZ Ben Large', 'firm': '', 'type': 'Family office', 'sectors': [], 'stages': [], 'regions': [], 'tmin': 5000000, 'tmax': None, 'thesis': '', 'country': '', 'website': '', 'linkedin': '', 'calendar': 'https://calendly.com/zz/ben', 'email': '', 'created': NOW, 'updated': NOW},
    ]

class Mock:
    """The directory API, in memory, with the same rules as the real function."""
    def __init__(self):
        self.S = startups0(); self.I = investors0(); self.Q = []; self.tok = {'sfin': 'tokS', 'ia': 'tokA', 'ib': 'tokB'}
        self.posts = []; self.n = 0; self.down = False; self.fail = None; self.mail = False
        self.gid = ''; self.gprof = []; self.gbad = False; self.reveal_rate = False; self.gets = []
    def fits(self, v, s):
        reg = REG.get(s.get('country') or '', '')
        return ((not v['sectors'] or s['sector'] in v['sectors']) and (not v['stages'] or s['stage'] in v['stages'])
                and (not v['regions'] or not reg or reg in v['regions']) and (not v.get('tmin') or not s.get('target') or v['tmin'] <= s['target']))
    def handle(self, route):
        rq = route.request
        if self.down: return route.abort()
        def out(code, o): return route.fulfill(status=code, content_type='application/json', headers={'access-control-allow-origin': '*'}, body=json.dumps(o))
        if rq.method == 'GET':
            if 'logo=' in rq.url: return route.fulfill(status=404, content_type='text/plain', headers={'access-control-allow-origin': '*'}, body='')
            self.gets.append(rq.url)
            # like the real directory: a founder's email is never in the list (it is asked for, one listing at a time)
            return out(200, {'updated': NOW, 'mail': self.mail, 'gid': self.gid, 'startups': [{k: x for k, x in s.items() if k != 'email'} for s in self.S],
                             'investors': [{k: x for k, x in v.items() if k not in PRIV} for v in self.I]})
        if rq.method == 'OPTIONS':
            return route.fulfill(status=204, headers={'access-control-allow-origin': '*', 'access-control-allow-headers': '*'})
        b = json.loads(rq.post_data or '{}'); self.posts.append(b); op = b.get('op')
        find = lambda lst, i: next((x for x in lst if x['id'] == i), None)
        mine = lambda i: self.tok.get(i) is not None and self.tok.get(i) == b.get('token')
        if b.get('kind') == 'mail':  # the link at the foot of an email notice
            good = op == 'off' and b.get('who') in ('i', 's') and re.match(r'^[a-f0-9]{32}$', b.get('sig') or '')
            return out(200, {'ok': True}) if good else out(404, {'error': 'not_found'})
        if b.get('kind') == 'google':  # sign in with Google: the profiles tied to the account
            if op != 'in' or not b.get('credential'): return out(400, {'error': 'invalid', 'field': 'op'})
            if self.gbad: return out(401, {'error': 'google'})
            return out(200, {'ok': True, 'email': 'zz.google@prueba.example', 'name': 'ZZ Google Prueba', 'tied': [], 'profiles': self.gprof})
        if b.get('kind') == 'request':
            if op == 'send':
                s = find(self.S, b.get('startup')); v = find(self.I, b.get('investor'))
                if not s or not mine(s['id']) or not v: return out(404, {'error': 'not_found'})
                if self.fail: return out(self.fail[1], {'error': self.fail[0]})
                if not self.fits(v, s): return out(409, {'error': 'nofit'})
                if any(q['investor'] == v['id'] and q['startup'] == s['id'] for q in self.Q): return out(409, {'error': 'requested'})
                if sum(1 for q in self.Q if q['startup'] == s['id']) >= 5: return out(429, {'error': 'reqrate'})
                self.n += 1; self.Q.insert(0, {'id': 'rq%d' % self.n, 'investor': v['id'], 'startup': s['id'], 'message': (b.get('message') or '')[:300], 'status': 'pending', 'created': NOW, 'decided': None})
                return out(201, {'ok': True, 'id': 'rq%d' % self.n, 'status': 'pending'})
            if op == 'mine':
                s = find(self.S, b.get('startup'))
                if not s or not mine(s['id']): return out(404, {'error': 'not_found'})
                qs = [q for q in self.Q if q['startup'] == s['id']]
                return out(200, {'ok': True, 'left': max(0, 5 - len(qs)), 'requests': [{'id': q['id'], 'investor': q['investor'], 'name': find(self.I, q['investor'])['name'], 'firm': find(self.I, q['investor'])['firm'], 'status': q['status'], 'message': q['message'], 'created': q['created'], 'decided': q['decided'],
                    'contact': {k: find(self.I, q['investor']).get(k) for k in PRIV} if q['status'] == 'accepted' else None} for q in qs]})
            if op in ('inbox', 'decide'):
                v = find(self.I, b.get('investor'))
                if not v or not mine(v['id']): return out(404, {'error': 'not_found'})
                if op == 'inbox':
                    return out(200, {'ok': True, 'requests': [{'id': q['id'], 'status': q['status'], 'message': q['message'], 'created': q['created'], 'decided': q['decided'], 'startup': find(self.S, q['startup'])} for q in self.Q if q['investor'] == v['id'] and find(self.S, q['startup'])]})
                q = find(self.Q, b.get('id')); to = {'accept': 'accepted', 'decline': 'declined'}.get(b.get('decision'))
                if not to: return out(400, {'error': 'invalid', 'field': 'decision'})
                if not q or q['investor'] != v['id'] or not (q['status'] == 'pending' or (q['status'] == 'declined' and to == 'accepted')): return out(404, {'error': 'not_found'})
                q['status'] = to; q['decided'] = NOW; return out(200, {'ok': True, 'id': q['id'], 'status': to})
            return out(400, {'error': 'invalid', 'field': 'op'})
        inv = b.get('kind') == 'investor'; lst = self.I if inv else self.S; key = 'investor' if inv else 'listing'
        if op == 'create':
            self.n += 1; i = ('nv' if inv else 'ns') + str(self.n); tk = 'tok' + str(self.n); self.tok[i] = tk
            rec = {k: v for k, v in b.items() if k not in ('op', 'kind', 'hp', 'el', 'consent', 'lang', 'credential')}
            for k in ('tmin', 'tmax', 'target'):
                if k in rec: rec[k] = int(rec[k]) if str(rec[k]).strip() else None
            rec.update({'id': i, 'created': NOW, 'updated': NOW}); lst.insert(0, rec)
            return out(201, {'id': i, 'token': tk})
        rec = find(lst, b.get('id'))
        if op == 'report': return out(200, {'ok': True})
        if op == 'reveal':
            if inv: return out(400, {'error': 'invalid', 'field': 'op'})
            if not rec: return out(404, {'error': 'not_found'})
            if self.reveal_rate: return out(429, {'error': 'rate'})
            return out(200, {'ok': True, 'email': rec.get('email', '')})
        if not rec or not mine(rec['id']): return out(404, {'error': 'not_found'})
        if op == 'get': return out(200, {key: rec, 'confirmed': bool(b.get('ok'))})
        if op == 'rekey':
            self.n += 1; tk = 'newkey%dxxxxxxxxxx' % self.n; self.tok[rec['id']] = tk; return out(200, {'ok': True, 'token': tk})
        if op == 'update':
            for k, v in b.items():
                if k in ('op', 'kind', 'hp', 'el', 'id', 'token', 'lang'): continue
                rec[k] = (int(v) if str(v).strip() else None) if k in ('tmin', 'tmax', 'target') else v
            return out(200, {'ok': True})
        if op == 'delete':
            lst.remove(rec); self.Q = [q for q in self.Q if q['investor' if inv else 'startup'] != rec['id']]; return out(200, {'ok': True})
        return out(400, {'error': 'invalid'})

ARGS = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']
ENGINE = os.environ.get('ENGINE', 'chromium')   # ENGINE=webkit (Safari) or firefox runs the same checks there
def page(b, mock, w=1280, h=860, scheme='light', role='look', store=None, locale='en-US', globe=False):
    """role: what the visitor already chose (None = first visit, so the gate shows). store: extra localStorage.
    globe: load the 3D globe. Here the processor draws it, which takes half the machine, so only the pages that check it do."""
    mob = w < 500
    # an English browser in every engine (WebKit would take this Mac's Spanish, and the root page follows the browser's language)
    ctx = b.new_context(viewport={'width': w, 'height': h}, color_scheme=scheme, has_touch=mob, locale=locale, **({} if ENGINE == 'firefox' else {'is_mobile': mob}))
    if not globe: ctx.route('**/globe.js', lambda r: r.abort())
    ctx.route(API + '*', mock.handle); ctx.set_default_timeout(90000)  # a busy machine is slow, not broken
    seed = dict(store or {})
    if role: seed['raised-role'] = role
    if seed: ctx.add_init_script("(() => { const s = %s; for (const k in s) if (localStorage.getItem(k) === null) localStorage.setItem(k, s[k]) })()" % json.dumps(seed))
    pg = ctx.new_page(); pg.errs = []; pg.ans = True; pg.asked = []; pg.reqs = []
    pg.on('request', lambda r: pg.reqs.append(r.url))
    pg.on('console', lambda m: pg.errs.append('console: ' + m.text[:200]) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: pg.errs.append('pageerror: ' + str(e)[:300]))
    pg.on('dialog', lambda d: (pg.asked.append(d.message), d.accept() if pg.ans else d.dismiss()))
    return ctx, pg
def go(pg, path):
    pg.goto(BASE + path, wait_until='domcontentloaded')
    pg.wait_for_function("() => !document.querySelector('#boot')", timeout=40000)
    pg.wait_for_timeout(500)
def hash_(pg, h, wait=0.5):
    pg.evaluate("h => { location.hash = h }", h); pg.wait_for_timeout(int(wait * 1000))
RAW = re.compile(r'^(mv|if|iv|door|mt|cta|info|ity|tk|nav|fm|st|err|reg|th|d|fig|g|gs|k|end|gate|wz|rq|for|flow|mock|home|ft|in|mail)\.[a-z0-9.]+$', re.I)
def rawkeys(pg):
    got = pg.evaluate("""() => { const o = []; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      while (w.nextNode()) { const s = w.currentNode.nodeValue.trim(); if (s && s.length < 40 && !/\\s/.test(s)) o.push(s) } return o }""")
    return [s for s in got if RAW.match(s)]
ev = lambda pg, js, *a: pg.evaluate(js, *a)
overflow = lambda pg: ev(pg, "() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
count = lambda pg, sel: ev(pg, "s => document.querySelectorAll(s).length", sel)
txt = lambda pg, sel: ev(pg, "s => (document.querySelector(s) || {}).innerText || ''", sel)
vis = lambda pg, sel: ev(pg, "s => { const e = document.querySelector(s); return !!e && !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length) }", sel)
gate = lambda pg: ev(pg, "() => document.querySelector('#gate').open")
dlg = lambda pg: ev(pg, "() => document.querySelector('#dlg').open")
role = lambda pg: ev(pg, "() => localStorage.getItem('raised-role')")
def sec_names(pg, sel, inner):  # names of the cards in one results section
    return ev(pg, "([s, i]) => { const e = document.querySelector(s); return e ? [...e.querySelectorAll(i)].map(x => x.textContent) : null }", [sel, inner])
def until(pg, js, arg=None, ms=20000):
    """True as soon as the condition holds; False if it never does. The machine may be busy: no fixed pauses for async work."""
    try: pg.wait_for_function(js, arg=arg, timeout=ms); return True
    except Exception: return False
def fcount(pg, inner):  # how many inside the first list of matches (later sections repeat the same cards)
    return ev(pg, "i => { const e = document.querySelector('#mres .msec:not([id])'); return e ? e.querySelectorAll(i).length : -1 }", inner)
def fit_sec(pg):  # the first results section that is a list of matches (requests sections carry an id)
    return '#mres .msec:not([id])'
def badge(pg, i):
    return ev(pg, "i => { const h = document.querySelectorAll('#mres .msec:not([id]) h3')[i]; const s = h && h.querySelector('span'); return s ? s.textContent.trim() : null }", i)
def step(pg, form):
    return ev(pg, "f => { const s = [...document.querySelectorAll(f + ' .stp')]; return s.findIndex(x => !x.hidden) + '/' + s.filter(x => !x.hidden).length }", form)
nxt = lambda pg, form: (pg.click(form + ' [data-next]'), pg.wait_for_timeout(250))
sub = lambda pg, form: (pg.click(form + ' button[type=submit]'), pg.wait_for_timeout(350))
errk = lambda pg, form: ev(pg, "f => [...document.querySelectorAll(f + ' .fld.err')].map(x => x.dataset.k)", form)


GSTUB = """window.google={accounts:{id:{initialize(o){window.__g=o},renderButton(el,o){window.__go=o;const b=document.createElement('button');b.type='button';b.id='gbtn';b.textContent='Google';
  b.onclick=()=>window.__g.callback({credential:'eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIxIn0.c2ln'});el.appendChild(b)}}}};"""
def gstub(ctx): ctx.route('https://accounts.google.com/**', lambda r: r.fulfill(status=200, content_type='text/javascript', body=GSTUB))
lastToast = lambda pg: ev(pg, "() => { const t = [...document.querySelectorAll('.toast')]; return t.length ? t[t.length - 1].textContent : '' }")
def slug_(n):
    """the address of an investor, as the page writes it"""
    n = ''.join(c for c in _ud.normalize('NFD', n) if not _ud.combining(c)).lower()
    return re.sub(r'[^a-z0-9]+', '-', n).strip('-')
def published():
    """the rounds of the site under test, as it serves them"""
    d = json.loads(_ur.urlopen(_ur.Request(BASE + 'rounds.json', headers={'User-Agent': 'site-check'}), timeout=40).read())
    return [r for r in d['rounds'] if r.get('k') == 'round']

def sec_A(b):
    """the first choice"""
    print('A. the first choice')
    for L in LANGS:
        n = L or 'en/'
        mock = Mock(); ctx, pg = page(b, mock, role=None); go(pg, L)
        chk(n + ' first visit: the choice comes before anything', gate(pg) and count(pg, '#gate-doors .door') == 2)
        chk(n + ' gate texts', len(txt(pg, '#gate-h')) > 8 and len(txt(pg, '#gate .gp')) > 30 and len(txt(pg, '#gate-doors')) > 150 and len(txt(pg, '#gate [data-gate="look"]')) > 8 and not rawkeys(pg), rawkeys(pg)[:5])
        chk(n + ' gate fits', ev(pg, "() => { const g = document.querySelector('#gate'); return g.scrollWidth <= g.clientWidth + 1 }"))
        chk(n + ' gate language selector', count(pg, '#gate-lang option') == 6)
        pg.keyboard.press('Escape'); pg.wait_for_timeout(200)
        chk(n + ' Escape does not skip the choice', gate(pg))
        chk(n + ' nothing chosen yet', role(pg) is None)
        pg.click('#gate-doors .door[data-gate="inv"]'); pg.wait_for_timeout(700)
        chk(n + ' investor door: gate closes, onboarding opens at step 1', not gate(pg) and dlg(pg) and count(pg, '#iform') == 1 and step(pg, '#iform') == '0/1', step(pg, '#iform'))
        chk(n + ' investor door: remembered', role(pg) == 'inv' and ev(pg, "() => location.hash") == '#ilist')
        chk(n + ' onboarding texts', count(pg, '#iform .stn li') == 3 and not rawkeys(pg), rawkeys(pg)[:5])
        pg.click('#dlg [data-close]'); pg.wait_for_timeout(400)
        chk(n + ' closing onboarding leaves the investor panel', until(pg, "() => location.hash == '#match-inv' && document.querySelector('[data-v].on').dataset.v == 'match' && document.querySelectorAll('#rq-need').length == 1"))
        pg.reload(); pg.wait_for_function("() => !document.querySelector('#boot')"); pg.wait_for_timeout(500)
        chk(n + ' second visit: no gate', not gate(pg))
        chk(n + ' no page errors', not pg.errs, pg.errs[:4]); ctx.close()
    # the first choice only on the clean home page: a link to a section opens the section; and only once
    for h in ['#investors', '#rounds', '#raising', '#companies', '#funds', '#method', '#match', '#ask', '#globe']:
        mock = Mock(); ctx, pg = page(b, mock, role=None); go(pg, 'es/' + h)
        chk('a first visit through a link to %s: no gate' % h, not gate(pg) and role(pg) is None, ev(pg, "() => location.hash")); ctx.close()
    mock = Mock(); ctx, pg = page(b, mock, role=None); go(pg, 'es/#home')
    chk('a first visit to #home is the clean home page: the gate', gate(pg))
    pg.reload(); pg.wait_for_function("() => !document.querySelector('#boot')"); pg.wait_for_timeout(500)
    chk('the gate only once: back again without choosing, no gate', not gate(pg) and role(pg) is None)
    chk('gate once: no page errors', not pg.errs, pg.errs[:4]); ctx.close()
    mock = Mock(); ctx, pg = page(b, mock, role=None); go(pg, 'es/#foo')
    chk('a first visit through a broken link: the not-found sheet, not the gate on top of it', until(pg, "() => document.querySelector('#dlg').open") and not gate(pg) and txt(pg, '#dlg-h') == 'No hemos encontrado esto', [txt(pg, '#dlg-h'), 'sheet open: %s' % dlg(pg), 'gate open: %s' % gate(pg)])
    ctx.close()
    mock = Mock(); ctx, pg = page(b, mock, role=None); go(pg, 'es/')
    pg.click('#gate-doors .door[data-gate="st"]'); pg.wait_for_timeout(700)
    chk('startup door: onboarding opens at step 1', not gate(pg) and dlg(pg) and count(pg, '#sform') == 1 and step(pg, '#sform') == '0/1' and role(pg) == 'st' and ev(pg, "() => location.hash") == '#list')
    pg.click('#dlg [data-close]'); pg.wait_for_timeout(400)
    chk('startup door: closing leaves the startup panel', until(pg, "() => location.hash == '#match-st' && document.querySelector('[data-role=st]').getAttribute('aria-pressed') == 'true'"))
    ctx.close()
    mock = Mock(); ctx, pg = page(b, mock, role=None); go(pg, 'es/')
    pg.click('#gate [data-gate="look"]'); pg.wait_for_timeout(400)
    chk('only looking: gate closes on the home page', not gate(pg) and not dlg(pg) and role(pg) == 'look' and ev(pg, "() => document.querySelector('[data-v].on').dataset.v") == 'home')
    rid = ev(pg, "() => (document.querySelector('[data-r]') || {dataset: {}}).dataset.r || ''")
    hash_(pg, 'match', 0.5)
    chk('only looking: Connect asks the same question', count(pg, '#mres .door') == 2 and count(pg, '#mcrit *') == 0 and ev(pg, "() => [...document.querySelectorAll('[data-role]')].every(x => x.getAttribute('aria-pressed') === 'false')"))
    pg.click('#mres .door[data-gate="st"]'); pg.wait_for_timeout(600)
    chk('only looking: choosing there starts onboarding', dlg(pg) and count(pg, '#sform') == 1 and role(pg) == 'st')
    pg.click('#dlg [data-close]'); pg.wait_for_timeout(300); hash_(pg, 'home', 0.4)
    pg.click('[data-v="home"] .ctas a[data-gate="inv"]'); pg.wait_for_timeout(700)
    chk('hero button: starts investor onboarding', dlg(pg) and count(pg, '#iform') == 1 and role(pg) == 'inv')
    chk('choice: no page errors', not pg.errs, pg.errs[:4]); ctx.close()
    mock = Mock(); ctx, pg = page(b, mock, role=None); go(pg, 'es/#r-' + rid)
    chk('a shared round link opens the round, not the gate', bool(rid) and not gate(pg) and dlg(pg), rid)
    ctx.close()
    mock = Mock(); ctx, pg = page(b, mock, role='look', store={'raised-imine': json.dumps({'ia': 'tokA'})}); go(pg, 'es/')
    pg.click('[data-v="home"] .ctas a[data-gate="inv"]'); pg.wait_for_timeout(700)
    chk('hero button with a profile already: straight to the panel', until(pg, "() => location.hash == '#match-inv' && document.querySelectorAll('#rq-inbox').length == 1") and not dlg(pg))
    ctx.close()


def sec_B(b):
    """every language: home, every view, no untranslated key"""
    print('B. languages')
    for L in LANGS:
        mock = Mock(); ctx, pg = page(b, mock); go(pg, L)
        n = L or 'en/'
        chk(n + ' h1', len(txt(pg, 'h1')) > 20 and count(pg, 'h1 em') == 1)
        chk(n + ' nav has match link', count(pg, 'nav .links a[href="#match"]') == 1 and len(txt(pg, 'nav .links a[href="#match"]')) > 3)
        chk(n + ' two doors', count(pg, '#meet .door') == 2 and len(txt(pg, '#meet')) > 200)
        until(pg, "() => !!document.querySelector('#dn-i b')")
        chk(n + ' door counts', '3' in txt(pg, '#dn-i') and '2' in txt(pg, '#dn-s'), txt(pg, '#dn-i') + ' | ' + txt(pg, '#dn-s'))
        if L == 'pt/':  # billions under ten keep their decimals ("2,44 mil M€"), whatever figure the page wrote first
            am = [float(x.replace(',', '.')) for x in re.findall(r'(\d+(?:,\d+)?)\s*mil\s*M\s*€', txt(pg, '#grank'))]; small = [x for x in am if x < 10]
            chk(n + ' amounts in billions keep their decimals', len(am) >= 5 and len(small) >= 3 and sum(x != round(x) for x in small) >= len(small) / 2, am)
        c2, p2 = page(b, Mock(), globe=True); go(p2, L)
        chk(n + ' globe canvas', until(p2, "() => document.querySelectorAll('#gl canvas').length >= 1", ms=30000) and not p2.errs, p2.errs[:3]); c2.close()
        chk(n + ' hero figures', count(pg, '#hstats dd') == 3)
        # cities in the page's language (src/i18n.js CIN): every name in the ranking, and New York by name
        names = ev(pg, "() => [...document.querySelectorAll('#grank button')].map(b => { const c = b.dataset.gv.split('|')[0], e = window.I18N.CIN[c], li = window.I18N.LANGS.indexOf(document.documentElement.lang.slice(0, 2)); return [b.querySelector('b').textContent, e ? e[li] : c] })")
        want = {'es/': 'Nueva York', 'pt/': 'Nova Iorque'}.get(L, 'New York')
        chk(n + ' cities named in this language', bool(names) and all(a == w for a, w in names) and want in [a for a, _ in names], names[:4])
        chk(n + ' home overflow', overflow(pg) == 0, overflow(pg))
        for v in ['match', 'rounds', 'raising', 'investors', 'companies', 'funds', 'method']:
            hash_(pg, v, 0.45)
            on = ev(pg, "() => { const s = document.querySelector('[data-v].on'); return s ? [s.dataset.v, s.innerText.length] : ['', 0] }")
            chk(n + ' view ' + v, on[0] == v and on[1] > 150, on)
            cur = ev(pg, "() => { const a = document.querySelector('nav .links a[aria-current=page]'); return a ? a.getAttribute('href') : '' }")
            chk(n + ' nav current ' + v, cur == '#' + ('match' if v == 'raising' else v), cur)
        for r in ['inv', 'st']:
            hash_(pg, 'match-' + r, 0.5)
            chk(n + ' match ' + r + ' no raw keys', not rawkeys(pg), rawkeys(pg)[:5])
        hash_(pg, 'ilist', 0.6)
        chk(n + ' investor form', count(pg, '#iform') == 1 and count(pg, '#iform [data-cg="sectors"]') >= 15 and count(pg, '#iform [data-cg="stages"]') == 6 and count(pg, '#iform [data-cg="regions"]') == 7 and not rawkeys(pg), rawkeys(pg)[:5])
        pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
        hash_(pg, 'list', 0.6)
        chk(n + ' startup form', count(pg, '#sform .stn li') == 3 and count(pg, '#sform .stp') == 3 and not rawkeys(pg), rawkeys(pg)[:5])
        pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
        hash_(pg, 'iv-ia', 0.5)
        chk(n + ' investor profile', 'ZZ Alba Ruiz' in txt(pg, '#dlg-c') and not rawkeys(pg), rawkeys(pg)[:5])
        pg.keyboard.press('Escape'); pg.wait_for_timeout(200)
        chk(n + ' no page errors', not pg.errs, pg.errs[:4]); ctx.close()


def sec_C(b):
    """investor side without a profile: the matching rules"""
    print('C. investor matching')
    mock = Mock(); ctx, pg = page(b, mock); go(pg, 'es/#match-inv')
    first = lambda: sec_names(pg, fit_sec(pg), '.scard .sc-h b')
    tg = lambda g, v: pg.click('#mcrit .tg[data-cg="%s"][data-val="%s"]' % (g, v))
    num_ = lambda s: int(re.sub(r'\D', '', s or '0') or 0)
    chk('no profile yet: invited to complete it', until(pg, "() => document.querySelectorAll('#rq-need a[href=\"#ilist\"]').length == 1") and count(pg, '#rq-inbox') == 0)
    chk('no criteria: all 3 startups', sorted(first()) == ['ZZ Cortexa', 'ZZ Finlo', 'ZZ Medra'] and badge(pg, 0) == '3', first())
    r_all = num_(badge(pg, 1))
    chk('no criteria: rounds listed', r_all > 500 and count(pg, '#mres .msec:not([id]) .row') == 8, r_all)
    tg('sectors', 'Fintech'); pg.wait_for_timeout(200)
    chk('sector Fintech: only Finlo, with the reason', first() == ['ZZ Finlo'] and 'Fintech' in txt(pg, '#mres .scard .chip.y'), first())
    r_fin = num_(badge(pg, 1))
    chk('sector Fintech: fewer rounds, all fintech', 0 < r_fin < r_all and ev(pg, "() => [...document.querySelectorAll('#mres .row')].every(r => /Fintech/.test(r.innerText))"), r_fin)
    chk('simple criteria: open-in-rounds button', count(pg, '[data-mopen]') == 1)
    pg.select_option('#m-tmin', '5000000'); pg.wait_for_timeout(200)
    chk('ticket 5 M: Finlo (1.5 M) out', first() == [], first())
    tg('sectors', 'Fintech'); pg.wait_for_timeout(200)
    chk('ticket 5 M, any sector: Cortexa (8 M) and Medra (target unknown)', sorted(first()) == ['ZZ Cortexa', 'ZZ Medra'], first())
    tg('regions', 'EU'); pg.wait_for_timeout(200)
    chk('region Europe: Medra only', first() == ['ZZ Medra'], first())
    tg('stages', 'Series A'); pg.wait_for_timeout(200)
    chk('stage Series A + Europe: none', first() == [] and count(pg, '[data-mopen]') == 0, first())
    tg('regions', 'EU'); tg('regions', 'NA'); pg.wait_for_timeout(200)
    chk('Series A + North America + 5 M: Cortexa, three reasons', first() == ['ZZ Cortexa'] and count(pg, '#mres .scard .chip.y') == 3, first())
    st = ev(pg, "() => JSON.parse(localStorage.getItem('raised-thesis'))")
    chk('criteria saved in the browser', st == {'sectors': [], 'stages': ['Series A'], 'regions': ['NA'], 'tmin': 5000000}, st)
    pg.reload(); pg.wait_for_function("() => !document.querySelector('#boot')"); pg.wait_for_timeout(800)
    chk('criteria survive a reload', first() == ['ZZ Cortexa'], first())
    pg.click('[data-mclear]'); pg.wait_for_timeout(200)
    chk('clear: all 3 again', len(first()) == 3 and ev(pg, "() => document.querySelector('#m-tmin').value") == '')
    tg('sectors', 'Fintech'); tg('regions', 'EU'); pg.select_option('#m-tmin', '1000000'); pg.wait_for_timeout(200)
    pg.click('[data-mopen]'); pg.wait_for_timeout(600)
    got = ev(pg, "() => [location.hash, document.querySelector('#f-se').value, document.querySelector('#f-re').value, document.querySelector('#f-min').value]")
    chk('open in rounds: filters carried', got == ['#rounds', 'Fintech', 'EU', '1000000'], got)
    hash_(pg, 'match-inv'); pg.click('#mres .scard .sc-h'); pg.wait_for_timeout(500)
    chk('startup card opens its profile, with its contact', dlg(pg) and 'ZZ Finlo' in txt(pg, '#dlg-c') and count(pg, '#dlg-c a[href^="https://calendly.com/zz/finlo"]') >= 1)
    pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
    chk('C no page errors', not pg.errs, pg.errs[:4]); ctx.close()


def sec_D(b):
    """startup side without a listing"""
    print('D. startup matching')
    mock = Mock(); ctx, pg = page(b, mock); go(pg, 'es/#match-st')
    reg = lambda: sec_names(pg, fit_sec(pg), '.icard .sc-h b')
    chk('nothing chosen: asks for sector and stage, and shows the registered investors before the database', sorted(reg()) == ['ZZ Alba Ruiz', 'ZZ Ben Large'] and 'sector' in txt(pg, '#mres .msec:not([id]) > p')
        and ev(pg, "() => { const m = [...document.querySelectorAll('#mres .msec')]; return m.length == 2 && m[1].querySelectorAll('.row[data-i]').length == 12 }"))
    pg.select_option('#m-se', 'Fintech'); pg.select_option('#m-st', 'Seed'); pg.select_option('#m-co', 'Spain'); pg.fill('#m-tg', '1500000'); pg.wait_for_timeout(300)
    chk('Fintech seed Spain 1.5 M: Alba fits, Ben (min 5 M) does not', reg() == ['ZZ Alba Ruiz'], reg())
    chk('four reasons on the card', fcount(pg, '.icard .chip.y') == 4)
    chk('no listing: must publish before asking', fcount(pg, '.icard a[href="#list"]') == 1 and count(pg, '[data-req]') == 0)
    pg.fill('#m-tg', '6000000'); pg.wait_for_timeout(300)
    chk('6 M: both fit', sorted(reg()) == ['ZZ Alba Ruiz', 'ZZ Ben Large'], reg())
    pg.select_option('#m-st', 'Series B'); pg.wait_for_timeout(300)
    chk('Series B: Alba (seed only) out', reg() == ['ZZ Ben Large'], reg())
    pg.select_option('#m-st', 'Seed'); pg.select_option('#m-co', 'United States'); pg.wait_for_timeout(300)
    chk('United States: Alba (Europe only) out', reg() == ['ZZ Ben Large'], reg())
    chk('active investors from the rounds database', count(pg, '#mres .row[data-i]') > 3)
    pg.click('#mres .row[data-i]'); pg.wait_for_timeout(600)
    chk('active investor opens its page with rounds', dlg(pg) and ev(pg, "() => /^#i-/.test(location.hash)") and count(pg, '#dlg-c .row') >= 1)
    pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
    pg.click('#mres .icard [data-iv]'); pg.wait_for_timeout(500)
    html = ev(pg, "() => document.documentElement.outerHTML")
    chk('investor profile: criteria shown, contact not', count(pg, '#dlg-c .kv div') == 6 and count(pg, '#iv-rq') == 1 and 'calendly.com/zz/ben' not in html and 'zz-alba' not in html)
    chk('investor profile: report link', count(pg, '#dlg-c [data-report][data-rk="investor"]') == 1)
    pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
    chk('D no page errors', not pg.errs, pg.errs[:4]); ctx.close()


def sec_E(b):
    """investor onboarding: three steps, publish, edit, delete"""
    print('E. investor onboarding')
    mock = Mock(); ctx, pg = page(b, mock); go(pg, 'es/#match-inv')
    pg.click('#mcrit .tg[data-val="Fintech"]'); pg.click('#mcrit .tg[data-val="EU"]'); pg.select_option('#m-tmin', '250000'); pg.wait_for_timeout(200)
    pg.click('#mcrit a[href="#ilist"]'); pg.wait_for_timeout(600)
    F = '#iform'; msg = lambda: txt(pg, '#fmsg')
    chk('step 1 of 3 on screen', step(pg, F) == '0/1' and not vis(pg, F + ' [data-back]') and vis(pg, F + ' [data-next]') and not vis(pg, F + ' button[type=submit]'))
    chk('step marker', ev(pg, "() => [...document.querySelectorAll('#iform .stn li')].map(l => l.className).join(',')") == 'on,,')
    nxt(pg, F); chk('step 1: name required', errk(pg, F) == ['name'] and step(pg, F) == '0/1' and len(msg()) > 5, (errk(pg, F), msg()))
    pg.fill('#iv-name', 'ZZ Prueba interna'); nxt(pg, F); chk('step 1: type required', errk(pg, F) == ['type'], errk(pg, F))
    pg.select_option('#iv-type', 'Angel'); pg.fill('#iv-website', 'ht tp://x'); nxt(pg, F); chk('step 1: bad website flagged', errk(pg, F) == ['website'], errk(pg, F))
    pg.fill('#iv-website', ''); pg.fill('#iv-firm', 'ZZ Fondo de prueba'); nxt(pg, F)
    chk('step 2 on screen, criteria carried over', step(pg, F) == '1/1' and vis(pg, F + ' [data-back]') and ev(pg, "() => [document.querySelector('#iform .tg[data-val=\"Fintech\"]').getAttribute('aria-pressed'), document.querySelector('#iform .tg[data-val=\"EU\"]').getAttribute('aria-pressed'), document.querySelector('#iv-tmin').value]") == ['true', 'true', '250000'], step(pg, F))
    pg.fill('#iv-tmax', '100000'); nxt(pg, F); chk('step 2: minimum above maximum flagged', errk(pg, F) == ['tmax'] and step(pg, F) == '1/1', errk(pg, F))
    pg.fill('#iv-tmax', '900000'); pg.click('#iform .tg[data-val="Seed"]'); pg.fill('#iv-thesis', 'Solo una prueba interna.')
    pg.click(F + ' [data-back]'); pg.wait_for_timeout(200); chk('back keeps what was typed', step(pg, F) == '0/1' and ev(pg, "() => document.querySelector('#iv-name').value") == 'ZZ Prueba interna')
    nxt(pg, F); nxt(pg, F)
    chk('step 3 on screen: publish replaces next', step(pg, F) == '2/1' and vis(pg, F + ' button[type=submit]') and not vis(pg, F + ' [data-next]') and vis(pg, F + ' .consent'))
    sub(pg, F); chk('step 3: a contact is required', sorted(errk(pg, F)) == ['calendar', 'email', 'linkedin'] and 'contacto' in msg(), (errk(pg, F), msg()))
    pg.fill('#iv-email', 'no-es-un-correo'); sub(pg, F); chk('step 3: bad email flagged', errk(pg, F) == ['email'], errk(pg, F))
    pg.fill('#iv-email', 'zz@prueba.example'); sub(pg, F); chk('step 3: consent asked', 'casilla' in msg() and not any(x.get('op') == 'create' for x in mock.posts), msg())
    pg.check('#iform input[name=consent]'); pg.wait_for_timeout(4200); sub(pg, F); pg.wait_for_timeout(800)
    cr = next((x for x in mock.posts if x.get('op') == 'create'), {})
    chk('profile sent as investor, with its criteria', cr.get('kind') == 'investor' and cr.get('name') == 'ZZ Prueba interna' and cr.get('type') == 'Angel' and cr.get('sectors') == ['Fintech'] and cr.get('stages') == ['Seed'] and cr.get('regions') == ['EU'] and str(cr.get('tmin')) == '250000' and str(cr.get('tmax')) == '900000', cr)
    chk('consent, timing and empty honeypot sent', cr.get('consent') is True and cr.get('el', 0) >= 4000 and cr.get('hp') == '', {k: cr.get(k) for k in ('consent', 'el', 'hp')})
    chk('done: private link shown and saved', '#iedit-nv1.tok1' in ev(pg, "() => (document.querySelector('#plink') || {}).value || ''") and ev(pg, "() => JSON.parse(localStorage.getItem('raised-imine') || '{}')") == {'nv1': 'tok1'})
    pg.click('#dlg-c a[href="#match-inv"]'); pg.wait_for_timeout(700)
    until(pg, "() => document.querySelectorAll('#mcrit .psum').length == 1")
    chk('panel: profile summary instead of loose criteria', count(pg, '#mcrit .psum') == 1 and count(pg, '#mcrit .tg') == 0 and count(pg, '#mcrit a[href^="#iedit-nv1"]') == 1 and 'ZZ Prueba interna' in txt(pg, '#mcrit'))
    chk('panel: empty inbox explained', count(pg, '#rq-inbox .empty') == 1 and count(pg, '#rq-need') == 0)
    chk('panel: matches follow the saved profile', sec_names(pg, fit_sec(pg), '.scard .sc-h b') == ['ZZ Finlo'], sec_names(pg, fit_sec(pg), '.scard .sc-h b'))
    hash_(pg, 'iv-nv1', 0.5)
    d = txt(pg, '#dlg-c')
    chk('public profile shows criteria', all(s in d for s in ['ZZ Prueba interna', 'ZZ Fondo de prueba', 'Fintech', 'Europa', 'Solo una prueba interna.']) and '250' in d and '900' in d, d[:300])
    chk('public profile never carries the email', 'zz@prueba.example' not in ev(pg, "() => document.documentElement.outerHTML"))
    pg.click('#dlg-c a[href^="#iedit-nv1"]'); pg.wait_for_timeout(700)
    chk('edit: everything on one page, prefilled, own contact visible', count(pg, '#iform .stp[hidden]') == 0 and count(pg, '#iform .stn') == 0 and ev(pg, "() => [document.querySelector('#iv-name').value, document.querySelector('#iv-type').value, document.querySelector('#iv-tmin').value, document.querySelector('#iv-email').value]") == ['ZZ Prueba interna', 'Angel', '250000', 'zz@prueba.example'])
    pg.fill('#iv-tmin', '400000'); pg.click('#iform .tg[data-val="Fintech"]'); sub(pg, F); pg.wait_for_timeout(500)
    up = next((x for x in reversed(mock.posts) if x.get('op') == 'update'), {})
    chk('update sent', up.get('kind') == 'investor' and str(up.get('tmin')) == '400000' and up.get('sectors') == [] and up.get('token') == 'tok1', up)
    pg.click('#fdel'); pg.wait_for_timeout(900)
    until(pg, "() => document.querySelectorAll('#mcrit a[href=\"#ilist\"]').length == 1 && !document.querySelector('#dlg').open")
    chk('delete: sent, forgotten, back to loose criteria', all(x['id'] != 'nv1' for x in mock.I) and ev(pg, "() => localStorage.getItem('raised-imine')") in ('{}', None) and not dlg(pg) and count(pg, '#mcrit a[href="#ilist"]') == 1)
    hash_(pg, 'iedit-ia.wrongtoken', 0.7)
    chk('wrong private link: not found', count(pg, '#iform') == 0 and len(txt(pg, '#dlg-c .db')) > 10)
    pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
    chk('E no page errors', not pg.errs, pg.errs[:4]); ctx.close()


def sec_F(b):
    """startup onboarding: three steps, publish"""
    print('F. startup onboarding')
    mock = Mock(); ctx, pg = page(b, mock); go(pg, 'es/#match-st')
    pg.select_option('#m-se', 'Fintech'); pg.select_option('#m-st', 'Seed'); pg.select_option('#m-co', 'Spain'); pg.fill('#m-tg', '1500000'); pg.wait_for_timeout(200)
    pg.click('#mcrit a[href="#list"]'); pg.wait_for_timeout(600)
    F = '#sform'
    chk('startup form: step 1 of 3, criteria carried over', step(pg, F) == '0/1' and ev(pg, "() => [document.querySelector('#fm-sector').value, document.querySelector('#fm-country').value]") == ['Fintech', 'Spain'], step(pg, F))
    nxt(pg, F); chk('step 1: name required', errk(pg, F) == ['name'] and step(pg, F) == '0/1', errk(pg, F))
    pg.fill('#fm-name', 'ZZ Prueba interna'); pg.fill('#fm-website', 'https://prueba.example'); pg.fill('#fm-pitch', 'corta'); nxt(pg, F)
    chk('step 1: short pitch flagged', errk(pg, F) == ['pitch'], errk(pg, F))
    pg.fill('#fm-pitch', 'Solo una prueba interna del formulario.'); pg.fill('#fm-city', 'Madrid'); nxt(pg, F)
    chk('step 2: the round, stage and amount carried over', step(pg, F) == '1/1' and ev(pg, "() => [document.querySelector('#fm-stage').value, document.querySelector('#fm-target').value]") == ['Seed', '1500000'], step(pg, F))
    nxt(pg, F); chk('step 3: contact', step(pg, F) == '2/1' and vis(pg, F + ' button[type=submit]'))
    sub(pg, F); chk('step 3: founder required', errk(pg, F) == ['founder'], errk(pg, F))
    pg.fill('#fm-founder', 'ZZ Persona'); pg.fill('#fm-email', 'zz@prueba.example'); pg.fill('#fm-calendar', 'https://calendly.com/zz/prueba')
    sub(pg, F); chk('step 3: consent asked', 'casilla' in txt(pg, '#fmsg') and not any(x.get('op') == 'create' for x in mock.posts), txt(pg, '#fmsg'))
    pg.check('#sform input[name=consent]'); pg.wait_for_timeout(4200); sub(pg, F); pg.wait_for_timeout(900)
    cr = next((x for x in mock.posts if x.get('op') == 'create'), None)
    chk('startup sent (no kind)', bool(cr) and 'kind' not in cr and cr.get('sector') == 'Fintech' and cr.get('stage') == 'Seed' and cr.get('country') == 'Spain', txt(pg, '#fmsg') if not cr else '')
    chk('done: private link, and on to the investors', '#edit-ns1.tok1' in ev(pg, "() => (document.querySelector('#plink') || {}).value || ''") and count(pg, '#dlg-c a[href="#match-st"]') == 1)
    pg.click('#dlg-c a[href="#match-st"]'); pg.wait_for_timeout(700)
    chk('panel: listing summary, and it can ask the investor that fits', count(pg, '#mcrit .psum') == 1 and 'ZZ Prueba interna' in txt(pg, '#mcrit') and until(pg, "() => document.querySelectorAll('#mcrit .psum').length == 1") and fcount(pg, '[data-req="ia"]') == 1)
    hash_(pg, 'raising', 0.5)
    chk('raising view lists it', count(pg, '#s-list .scard') == 4)
    hash_(pg, 'edit-ns1.tok1', 0.7)
    chk('edit: everything on one page', count(pg, '#sform .stp[hidden]') == 0 and count(pg, '#sform .stn') == 0 and count(pg, '#fdel') == 1 and ev(pg, "() => document.querySelector('#fm-name').value") == 'ZZ Prueba interna')
    pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
    chk('F no page errors', not pg.errs, pg.errs[:4]); ctx.close()


def sec_G(b):
    """contact requests: the startup asks, the investor decides"""
    print('G. contact requests')
    mock = Mock(); mock.I.append({'id': 'ic', 'name': 'ZZ Cora Open', 'firm': '', 'type': 'Angel', 'sectors': [], 'stages': [], 'regions': [], 'tmin': None, 'tmax': None, 'thesis': '', 'country': '', 'website': '', 'linkedin': '', 'calendar': '', 'email': 'cora@prueba.example', 'created': NOW, 'updated': NOW}); mock.tok['ic'] = 'tokC'
    cs, ps = page(b, mock, role='st', store={'raised-mine': json.dumps({'sfin': 'tokS'})}); go(ps, 'es/#match-st')
    reg = lambda: sec_names(ps, fit_sec(ps), '.icard .sc-h b')
    until(ps, "() => document.querySelectorAll('#mcrit .psum').length == 1")
    chk('startup panel: its listing decides the matches', sorted(reg()) == ['ZZ Alba Ruiz', 'ZZ Cora Open'] and 'ZZ Finlo' in txt(ps, '#mcrit') and count(ps, '#mcrit select') == 0, reg())
    chk('ask buttons only where it fits', count(ps, '[data-req="ia"]') >= 1 and count(ps, '[data-req="ic"]') >= 1 and count(ps, '[data-req="ib"]') == 0 and 'no encaja' in txt(ps, '#mres .msec:last-of-type'))
    chk('no requests yet: no list', count(ps, '#rq-sent') == 0)
    ps.click(fit_sec(ps) + ' [data-req="ia"]'); ps.wait_for_timeout(400)
    chk('request dialog names the investor', dlg(ps) and 'ZZ Alba Ruiz' in txt(ps, '#dlg-c') and count(ps, '#rq-msg') == 1 and not rawkeys(ps))
    ps.fill('#rq-msg', 'Hola Alba: tesorería para exportadores, 40 clientes.'); ps.click('#rform button[type=submit]'); ps.wait_for_timeout(700)
    sent = next((x for x in mock.posts if x.get('kind') == 'request' and x.get('op') == 'send'), {})
    chk('request sent with the listing token', sent.get('startup') == 'sfin' and sent.get('token') == 'tokS' and sent.get('investor') == 'ia' and 'Hola Alba' in sent.get('message', ''), sent)
    until(ps, "() => document.querySelectorAll('#rq-sent .rq').length == 1")
    chk('after sending: dialog closed, listed as waiting', not dlg(ps) and count(ps, '#rq-sent .rq') == 1 and 'pendiente' in txt(ps, '#rq-sent') and '4' in txt(ps, '#rq-sent'))
    chk('after sending: no second ask for the same investor', count(ps, '[data-req="ia"]') == 0 and count(ps, '[data-req="ic"]') >= 1)
    chk('while waiting: no contact anywhere in the page', 'zz-alba' not in ev(ps, "() => document.documentElement.outerHTML"))
    mock.fail = ('reqrate', 429)
    ps.click(fit_sec(ps) + ' [data-req="ic"]'); ps.wait_for_timeout(300); ps.click('#rform button[type=submit]'); ps.wait_for_timeout(500)
    chk('daily limit: said in words, dialog stays', dlg(ps) and 'límite' in txt(ps, '#fmsg'), txt(ps, '#fmsg'))
    mock.fail = None; ps.keyboard.press('Escape'); ps.wait_for_timeout(200)
    # the investor's side
    ci, pi = page(b, mock, role='inv', store={'raised-imine': json.dumps({'ia': 'tokA'})}); go(pi, 'es/')
    pi.wait_for_timeout(600)
    chk('investor: what is waiting shows on the top button', until(pi, "() => (document.querySelector('#nav-go .nb') || {}).textContent == '1'") and ev(pi, "() => document.querySelector('#nav-go').getAttribute('href')") == '#match-inv' and 'solicitudes' in txt(pi, '#nav-go').lower(), txt(pi, '#nav-go'))
    hash_(pi, 'match-inv', 0.7)
    until(pi, "() => document.querySelectorAll('#rq-inbox .rq').length == 1")
    chk('investor inbox: the request, the startup and its note', count(pi, '#rq-inbox .rq') == 1 and all(s in txt(pi, '#rq-inbox') for s in ['ZZ Finlo', 'Hola Alba', 'Fintech', '1,5']) and count(pi, '#rq-inbox [data-dec="accept"]') == 1 and count(pi, '#rq-inbox [data-dec="decline"]') == 1, txt(pi, '#rq-inbox')[:200])
    pi.click('#rq-inbox [data-dec="decline"]'); pi.wait_for_timeout(700)
    until(pi, "() => document.querySelectorAll('#rq-inbox .rqd .rq').length == 1")
    chk('decline: out of the waiting list, kept apart', count(pi, '#rq-inbox .rqd .rq') == 1 and count(pi, '#rq-inbox > .rql .rq') == 0 and count(pi, '#nav-go .nb') == 0 and mock.Q[0]['status'] == 'declined')
    ps.reload(); ps.wait_for_function("() => !document.querySelector('#boot')"); ps.wait_for_timeout(900)
    until(ps, "() => /No aceptada/.test((document.querySelector('#rq-sent') || {}).innerText || '')")
    chk('startup sees it was not accepted, still without contact', 'No aceptada' in txt(ps, '#rq-sent') and 'zz-alba' not in ev(ps, "() => document.documentElement.outerHTML"), txt(ps, '#rq-sent')[:120])
    pi.click('#rq-inbox .rqd summary'); pi.wait_for_timeout(200); pi.click('#rq-inbox .rqd [data-dec="accept"]'); pi.wait_for_timeout(700)
    until(pi, "() => document.querySelectorAll('#rq-inbox .rqd').length == 0 && document.querySelectorAll('#rq-inbox [data-dec]').length == 0")
    chk('accept after all: listed as accepted with the startup contact', mock.Q[0]['status'] == 'accepted' and count(pi, '#rq-inbox .rqd') == 0 and count(pi, '#rq-inbox a[href^="https://calendly.com/zz/finlo"]') == 1 and count(pi, '#rq-inbox [data-dec]') == 0)
    ps.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")  # coming back to the tab: no reload needed
    chk('accepted: the open page finds out by itself', until(ps, "() => /Aceptada/.test((document.querySelector('#rq-sent') || {}).innerText || '')"))
    chk('accepted: the startup now has the investor contact', 'Aceptada' in txt(ps, '#rq-sent') and count(ps, '#rq-sent a[href*="zz-alba"]') == 1 and fcount(ps, '.icard a[href*="zz-alba"]') == 1)
    hash_(ps, 'iv-ia', 0.5)
    chk('accepted: contact also on the investor profile', count(ps, '#iv-rq a[href*="zz-alba"]') == 1)
    ps.keyboard.press('Escape'); ps.wait_for_timeout(200)
    navgo = lambda pg: ev(pg, "() => { const a = document.querySelector('#nav-go'); return [a.getAttribute('href'), a.querySelector('.gl').textContent] }")
    chk('top button, startup with a listing: its requests', navgo(ps) == ['#match-st', 'Mis solicitudes'], navgo(ps))
    chk('G no page errors', not ps.errs and not pi.errs, (ps.errs + pi.errs)[:4]); cs.close(); ci.close()
    for r, want in [('look', ['#list', 'Publica tu startup']), ('st', ['#list', 'Publica tu startup']), ('inv', ['#ilist', 'Crear mi perfil'])]:
        mock = Mock(); ctx, pg = page(b, mock, role=r); go(pg, 'es/')
        chk('top button, %s without a profile' % r, navgo(pg) == want and vis(pg, '#nav-go'), navgo(pg)); ctx.close()
    mock = Mock(); mock.Q.append({'id': 'rq9', 'investor': 'ia', 'startup': 'sfin', 'message': '', 'status': 'pending', 'created': NOW, 'decided': None})
    ctx, pg = page(b, mock, 390, 844, role='inv', store={'raised-imine': json.dumps({'ia': 'tokA'})}); go(pg, 'es/')
    chk('phone: a waiting request is always in sight', until(pg, "() => (document.querySelector('#nav-go .nb') || {}).textContent == '1'") and vis(pg, '#nav-go') and overflow(pg) == 0 and
        ev(pg, "() => { const r = document.querySelector('#nav-go').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.width >= 44 && r.height >= 40 }"), ev(pg, "() => JSON.stringify(document.querySelector('#nav-go').getBoundingClientRect())"))
    pg.click('#nav-go'); pg.wait_for_timeout(300)
    chk('phone: the button opens the inbox', until(pg, "() => location.hash == '#match-inv' && document.querySelectorAll('#rq-inbox .rq').length == 1"))
    chk('phone: the request comes before the profile summary', ev(pg, "() => document.querySelector('#rq-inbox').getBoundingClientRect().top < document.querySelector('#mcrit').getBoundingClientRect().top"))
    ctx.close()
    mock = Mock(); ctx, pg = page(b, mock, 390, 844, role='inv', store={'raised-imine': json.dumps({'ia': 'tokA'})}); go(pg, 'es/'); pg.wait_for_timeout(600)
    chk('phone: nothing waiting, no extra button', not vis(pg, '#nav-go') and count(pg, '#nav-go .nb') == 0); ctx.close()


def sec_H(b):
    """empty directory and API down"""
    print('H. empty and offline')
    mock = Mock(); mock.S = []; mock.I = []; ctx, pg = page(b, mock); go(pg, 'es/')
    until(pg, "() => document.querySelector('#dn-i').textContent.length > 3")
    chk('empty: no invented counts', 'primeros' in txt(pg, '#dn-i') and not re.search(r'registrad\w+:\s*\d', txt(pg, '#dn-s')), txt(pg, '#dn-i') + ' | ' + txt(pg, '#dn-s'))
    chk('empty: startups band hidden on home', ev(pg, "() => document.querySelector('#raise-band').hidden"))
    hash_(pg, 'match-inv', 0.6)
    chk('empty: investor side explains, one way to the profile beside the criteria and one on top, rounds still listed', len(txt(pg, '#mres .msec .empty')) > 40 and fcount(pg, '.empty a') == 0
        and count(pg, '#mcrit a[href="#ilist"]') == 1 and count(pg, '#rq-need a[href="#ilist"]') == 1 and badge(pg, 0) == '0' and count(pg, '#mres .row') == 8)
    hash_(pg, 'match-st', 0.5); pg.select_option('#m-se', 'Fintech'); pg.select_option('#m-st', 'Seed'); pg.wait_for_timeout(300)
    chk('empty: startup side offers to publish, still shows active investors', fcount(pg, '.empty a[href="#list"]') == 1 and count(pg, '#mres .row[data-i]') > 3)
    chk('H empty no page errors', not pg.errs, pg.errs[:4]); ctx.close()
    mock = Mock(); mock.down = True; ctx, pg = page(b, mock, globe=True); go(pg, 'es/#match-inv')
    chk('offline: says so, rounds still work', len(txt(pg, fit_sec(pg))) > 30 and badge(pg, 0) is None and count(pg, '#mres .row') == 8, txt(pg, fit_sec(pg))[:120])
    hash_(pg, 'home', 0.5)
    chk('offline: no answer from the directory is not called a new directory', until(pg, "() => /\\d/.test(document.querySelector('#dn-s').textContent)") and txt(pg, '#dn-i') == '', txt(pg, '#dn-i'))
    chk('offline: home still renders', len(txt(pg, 'h1')) > 20 and until(pg, "() => document.querySelectorAll('#gl canvas').length >= 1", ms=30000))
    chk('H offline no page errors', not pg.errs, pg.errs[:4]); ctx.close()


def sec_I(b):
    """the rest of the site still works"""
    print('I. rest of the site')
    mock = Mock(); ctx, pg = page(b, mock, 1440, 900, globe=True); go(pg, 'es/')
    chk('globe: tour card filled', until(pg, "() => document.querySelector('#tour-c').textContent.length > 2 && document.querySelector('#tour-a').textContent.length > 2", ms=30000))
    chk('ticker filled', count(pg, '#tick span') > 5)
    chk('figures band', count(pg, '#figs .fig') == 4)
    ev(pg, "() => document.querySelector('#market').scrollIntoView()"); pg.wait_for_timeout(1200)
    chk('3D market: towers and top list', ev(pg, "() => document.querySelector('#sk-scene .sk-sway').children.length") > 10 and count(pg, '#sk-top > *') >= 5)
    chk('treemap and bars drawn', count(pg, '#tm > *') > 5 and count(pg, '#b-co .bar') > 3 and count(pg, '#b-se .bar') > 3 and count(pg, '#b-st .bar') > 3)
    chk('how band: sources', count(pg, '#srcs > *') >= 8)
    hash_(pg, 'rounds', 0.6)
    chk('rounds list', count(pg, '#f-list .row') >= 20)
    chk('rounds figures sit in one line on a wide screen', ev(pg, "() => { const d = [...document.querySelectorAll('#f-sum > div')].map(e => Math.round(e.getBoundingClientRect().top)); return d.length >= 4 && new Set(d).size == 1 }"))
    pg.select_option('#f-se', 'Fintech'); pg.wait_for_timeout(400)
    chk('rounds filter by sector', ev(pg, "() => [...document.querySelectorAll('#f-list .row')].slice(0, 10).every(r => /Fintech/.test(r.innerText))"))
    pg.click('#f-list .row'); pg.wait_for_timeout(600)
    chk('round dialog with source link', dlg(pg) and count(pg, '#dlg-c .src a') >= 1)
    pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
    hash_(pg, 'investors', 0.6); chk('investors table', count(pg, '#itab tr, #itab .row') > 10)
    kinds = ev(pg, "() => [...document.querySelectorAll('#i-kind [data-ik]')].map(b => +b.querySelector('span').textContent.replace(/\\D/g, ''))")
    chk('investors: type chips add up (all = firms + business angels)', len(kinds) == 3 and kinds[0] == kinds[1] + kinds[2] and min(kinds) > 0, kinds)
    pg.click('#i-kind [data-ik="a"]'); pg.wait_for_timeout(350)
    chk('investors: the business angels filter shows only tagged rows', ev(pg, "() => { const r = [...document.querySelectorAll('#itab tbody tr')]; return r.length > 5 && r.every(x => x.querySelector('.kd')) }"))
    pg.click('#itab tbody tr'); pg.wait_for_timeout(500)
    chk('investors: an angel sheet says business angel', dlg(pg) and bool(re.search('business', txt(pg, '#dlg-c .dhh'), re.I)), txt(pg, '#dlg-c .dhh')[:80])
    pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
    pg.click('#i-kind [data-ik="o"]'); pg.wait_for_timeout(350)
    chk('investors: the firms filter shows no angel tag', ev(pg, "() => { const r = [...document.querySelectorAll('#itab tbody tr')]; return r.length > 5 && r.every(x => !x.querySelector('.kd')) }"))
    pg.click('#i-kind [data-ik=""]'); pg.wait_for_timeout(300)
    hash_(pg, 'companies', 0.5); chk('companies list', count(pg, '#clist > *') > 10)
    hash_(pg, 'funds', 0.5); chk('funds list', count(pg, '#flist > *') >= 1)
    hash_(pg, 'method', 0.5); chk('method text', len(txt(pg, '#method-body')) > 400)
    pg.select_option('#lang', 'en'); pg.wait_for_function("() => !document.querySelector('#boot')"); pg.wait_for_timeout(800)
    chk('language switch keeps the view', ev(pg, "() => document.documentElement.lang") == 'en' and ev(pg, "() => location.hash") == '#method')
    chk('I no page errors', not pg.errs, pg.errs[:4]); ctx.close()


def sec_J(b):
    """sizes and themes"""
    print('J. sizes and themes')
    CON = """sel => { const lum = c => { const m = c.match(/[\\d.]+/g).map(Number).slice(0,3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4) }); return .2126 * m[0] + .7152 * m[1] + .0722 * m[2] };
      const b = document.querySelector(sel), s = getComputedStyle(b), a = lum(s.color), c = lum(s.backgroundColor); return (Math.max(a, c) + .05) / (Math.min(a, c) + .05) }"""
    for w, h in [(390, 844), (820, 1100), (1440, 900)]:
        for scheme in ['light', 'dark']:
            tag = '%d %s' % (w, scheme)
            mock = Mock(); mock.Q.append({'id': 'rq9', 'investor': 'ia', 'startup': 'sfin', 'message': 'Hola, encajamos.', 'status': 'pending', 'created': NOW, 'decided': None})
            ctx, pg = page(b, mock, w, h, scheme, role=None, store={'raised-imine': json.dumps({'ia': 'tokA'})}); go(pg, 'es/')
            chk(tag + ' gate: shown, fits, both doors on screen or reachable', gate(pg) and ev(pg, "() => { const g = document.querySelector('#gate'); return g.scrollWidth <= g.clientWidth + 1 && g.clientHeight <= innerHeight + 1 }") and count(pg, '#gate-doors .door') == 2)
            pg.click('#gate-doors .door[data-gate="inv"]'); pg.wait_for_timeout(700)
            chk(tag + ' with a profile: the door goes to the panel', until(pg, "() => document.querySelectorAll('#rq-inbox .rq').length == 1") and not dlg(pg))
            chk(tag + ' home and panels: no sideways scroll', all(hash_(pg, v, 0.45) or overflow(pg) == 0 for v in ['home', 'match-inv', 'match-st', 'rounds', 'raising']))
            hash_(pg, 'match-inv', 0.4)
            until(pg, "() => document.querySelectorAll('#rq-inbox .rq').length == 1")
            box = ev(pg, "() => { const a = document.querySelector('#rq-inbox').getBoundingClientRect(), c = document.querySelector('#mcrit').getBoundingClientRect(); return [a.top < c.top, c.left < a.left] }")
            chk(tag + ' own profile: requests first when stacked, summary beside otherwise', box == ([True, False] if w <= 900 else [False, True]), box)
            chk(tag + ' accept button readable', ev(pg, CON, '#rq-inbox [data-dec="accept"]') >= 4.5, round(ev(pg, CON, '#rq-inbox [data-dec="accept"]'), 2))
            pg.close(); pg = ctx.new_page(); pg.errs = []; pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
            ev_role = "() => { localStorage.removeItem('raised-imine') }"
            go(pg, 'es/'); ev(pg, ev_role); hash_(pg, 'match-inv', 0.5)
            until(pg, "() => document.querySelectorAll('#mcrit .tg').length > 10")
            jv = ev(pg, "() => { const b = document.querySelector('.mjump'); return b ? getComputedStyle(b).display : 'none' }")
            chk(tag + ' jump button only when stacked', (jv != 'none') == (w <= 900), jv)
            hash_(pg, 'ilist', 0.7)
            chk(tag + ' onboarding fits', ev(pg, "() => { const d = document.querySelector('#dlg'); return d.open && d.scrollWidth <= d.clientWidth + 1 }") and vis(pg, '#iform [data-next]'))
            chk(tag + ' next button readable', ev(pg, CON, '#iform [data-next]') >= 4.5, round(ev(pg, CON, '#iform [data-next]'), 2))
            chk(tag + ' step marker contrast', ev(pg, CON, '#iform .stn li.on') >= 4.5, round(ev(pg, CON, '#iform .stn li.on'), 2))
            chk(tag + ' no page errors', not pg.errs, pg.errs[:4]); ctx.close()


def sec_K(b):
    """visuals and logos"""
    print('K. visuals and logos')
    FETCH = """async v => { const m = getComputedStyle(document.documentElement).getPropertyValue(v).match(/url\\(["']?(.*?)["']?\\)/); if (!m) return 'no var';
      const r = await fetch(m[1].replace(/\\\\(.)/g, '$1')); const b = await r.blob(); return r.ok && b.size > 5000 && /image/.test(b.type) ? 'ok' : r.status + ' ' + b.size }"""
    mock = Mock(); ctx, pg = page(b, mock, 1440, 900, 'light', role=None); go(pg, 'es/')
    chk('first screen: photo behind the question, white heading', gate(pg) and 'horizon.webp' in ev(pg, "() => getComputedStyle(document.querySelector('.gate-ph')).backgroundImage")
        and ev(pg, "() => getComputedStyle(document.querySelector('#gate-h')).color") == 'rgb(255, 255, 255)')
    chk('first screen photo loads', ev(pg, FETCH, '--horizon') == 'ok', ev(pg, FETCH, '--horizon'))
    pg.click('#gate [data-gate="look"]'); pg.wait_for_timeout(700)
    chk('doors: an example card in each, hidden from screen readers', count(pg, 'main .door .mock') == 2
        and ev(pg, "() => [...document.querySelectorAll('main .door .mock')].every(m => m.offsetHeight > 60 && m.getAttribute('aria-hidden') == 'true')"))
    chk('doors: three steps below', count(pg, 'ol.flow li') == 3 and ev(pg, "() => [...document.querySelectorAll('ol.flow li')].every(l => l.innerText.trim().length > 20)"))
    until(pg, "() => document.querySelectorAll('#lwall button').length >= 12", ms=15000)
    n = count(pg, '#lwall button')
    ev(pg, "() => document.querySelector('#lwall').scrollIntoView()")
    # lazy images: keep the wall in view until every one has arrived (a busy machine can take a while)
    until(pg, "() => { document.querySelector('#lwall').scrollIntoView(); const i = [...document.querySelectorAll('#lwall img')]; return i.length && i.every(x => x.complete && x.naturalWidth) }", ms=45000)
    loaded = ev(pg, "() => [...document.querySelectorAll('#lwall img')].filter(i => i.complete && i.naturalWidth >= 32).length")
    # the files themselves, asked one by one: the wall takes the latest companies that have a logo
    import urllib.request as _ur
    rj = json.loads(_ur.urlopen(_ur.Request(BASE + 'rounds.json', headers={'User-Agent': 'site-check'}), timeout=40).read())
    # capital ranking (cities, the default): a place where one round is more than half its capital is marked with that round, only there
    tot, top = collections.defaultdict(float), collections.defaultdict(lambda: (0, ''))
    for r in rj['rounds']:
        if r.get('k') == 'round' and r.get('ci') and r.get('co'):
            k = r['ci'] + '|' + r['co']; tot[k] += r.get('a') or 0
            if (r.get('a') or 0) > top[k][0]: top[k] = (r.get('a') or 0, r['c'])
    got = ev(pg, "() => [...document.querySelectorAll('#grank button')].map(b => [b.dataset.gv, (b.querySelector('small .g1') || {}).textContent || ''])")
    wrong = [(k, g) for k, g in got if bool(g) != (top[k][0] > tot[k] / 2) or (g and top[k][1] not in g)]
    chk('capital ranking: a city where one round is over half its capital names that round, and only there', len(got) == 8 and not wrong, [got[:2], wrong[:3]])
    doms = []
    for r in sorted((r for r in rj['rounds'] if r.get('lg') and r.get('dm')), key=lambda r: r['d'], reverse=True):
        if r['dm'] not in doms: doms.append(r['dm'])
    def served(d):
        try:
            x = _ur.urlopen(_ur.Request(BASE + 'logos/' + d + '.webp', headers={'User-Agent': 'site-check'}), timeout=30); body = x.read()
            return x.status == 200 and body[:4] == b'RIFF' and body[8:12] == b'WEBP'
        except Exception: return False
    lost = [d for d in doms[:60] + list(rj.get('il', {}).values()) if not served(d)]
    chk('logos: the files of the latest 60 companies and of every investor are served', len(doms) >= 60 and not lost, lost[:5])
    # on screen: an image the network dropped falls back to initials, so allow two on a busy machine
    miss = ev(pg, "() => [...document.querySelectorAll('#lwall img')].filter(i => !(i.complete && i.naturalWidth >= 32)).map(i => (i.complete ? 'broken ' : 'pending ') + i.getAttribute('src').split('/').pop()).slice(0, 4)")
    chk('logo wall: real logos on screen', n >= 12 and loaded >= n - 2, '%s of %s %s' % (loaded, n, miss))
    chk('logo wall: one logo per company', ev(pg, "() => { const t = [...document.querySelectorAll('#lwall button')].map(b => b.title); return new Set(t).size == t.length }"))
    name = ev(pg, "() => document.querySelector('#lwall button').title")
    pg.click('#lwall button'); pg.wait_for_timeout(700)
    chk('logo wall: a logo opens its round', dlg(pg) and name in txt(pg, '#dlg-c') and count(pg, '#dlg-c .av.xl img') == 1, name)
    pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
    chk('closing band: night Earth loads', ev(pg, FETCH, '--night') == 'ok', ev(pg, FETCH, '--night'))
    chk('footer credits the imagery', 'NASA' in txt(pg, 'footer .ft-c'))
    maps = ev(pg, """async () => { const o = []; for (const s of document.querySelectorAll('section.view[data-v]')) { const m = s.style.getPropertyValue('--map').match(/url\\(["']?(.*?)["']?\\)/);
      const r = m ? await fetch(m[1].replace(/\\\\(.)/g, '$1')) : null; o.push(s.dataset.v + ':' + (r && r.ok ? 'ok' : 'missing')) } return o }""")
    chk('every inner view has its own map photo', len(maps) >= 6 and all(m.endswith(':ok') for m in maps), maps)
    hash_(pg, 'rounds', 0.8)
    chk('rounds: the header shows its map', 'map-rounds.webp' in ev(pg, "() => getComputedStyle(document.querySelector('section.view[data-v=rounds] .vh'), '::before').backgroundImage"))
    rows = ev(pg, "() => [...document.querySelectorAll('#f-list .row')].map(x => [+x.dataset.r, !!x.querySelector('.av'), !!x.querySelector('.sub.ds'), !!x.querySelector('.av.lg img')])")
    # a logo exactly where the data has one: the newest rounds can all be without, as the daily update does not fetch logos
    hasl = {r['i'] for r in rj['rounds'] if r.get('lg') and r.get('dm')}
    want, got = [x[0] for x in rows if x[0] in hasl], [x[0] for x in rows if x[3]]
    chk('rounds: every row has an avatar, most a description, and a real logo exactly where the data has one',
        len(rows) >= 20 and all(x[1] for x in rows) and sum(x[2] for x in rows) >= len(rows) * 0.8 and got == want,
        [len(rows), sum(x[1] for x in rows), sum(x[2] for x in rows), len(got), len(want)])
    withl = max((r for r in rj['rounds'] if r['i'] in hasl and r.get('k') == 'round'), key=lambda r: (r['d'], r['i']))
    pg.fill('#f-q', withl['c']); pg.wait_for_timeout(500)
    chk('rounds: a company with a logo, found with the search box, shows it in the list',
        ev(pg, "i => !!document.querySelector('#f-list .row[data-r=\"' + i + '\"] .av.lg img')", withl['i']), withl['c'])
    opened = ev(pg, "i => { const r = document.querySelector('#f-list .row[data-r=\"' + i + '\"]'); if (!r || !r.querySelector('.av.lg img')) return false; r.click(); return true }", withl['i']); pg.wait_for_timeout(700)
    chk('round sheet: logo, site link and description', opened and dlg(pg) and count(pg, '#dlg-c .av.xl img') == 1 and count(pg, '#dlg-c a.dsite') == 1 and len(txt(pg, '#dlg-c')) > 120)
    chk('round sheet: the site link is the company domain, opened apart', ev(pg, "() => { const a = document.querySelector('#dlg-c a.dsite'); return !!a && /^https:\\/\\/[a-z0-9.-]+\\.[a-z]{2,}$/.test(a.getAttribute('href')) && a.target == '_blank' && /noopener/.test(a.rel) }"))
    pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
    pg.fill('#f-q', ''); pg.wait_for_timeout(2000)
    chk('rounds: no broken images', ev(pg, "() => [...document.images].filter(i => i.complete && !i.naturalWidth).length") == 0)
    sim = 0
    for k in range(8):
        ev(pg, "k => document.querySelectorAll('#f-list .row')[k].click()", k); pg.wait_for_timeout(450)
        sim = max(sim, count(pg, '#dlg-c .list .row'))
        pg.keyboard.press('Escape'); pg.wait_for_timeout(250)
        if sim: break
    chk('round sheet: similar rounds listed', sim >= 1, sim)
    hash_(pg, 'investors', 0.8)
    chk('investors: logos where the firm is known', count(pg, '#itab .av.lg img') >= 5, count(pg, '#itab .av.lg img'))
    hash_(pg, 'companies', 0.8)
    chk('companies: logos and what each one does', count(pg, '#clist .av.lg img') >= 3 and ev(pg, "() => [...document.querySelectorAll('#clist .row')].slice(0, 20).filter(r => r.innerText.length > 60).length") >= 15)
    hash_(pg, 'funds', 0.8)
    chk('funds: an avatar on every row', count(pg, '#flist .av') >= count(pg, '#flist > *') >= 1)
    chk('K desktop: no page errors', not pg.errs, pg.errs[:4]); ctx.close()
    mock = Mock(); ctx, pg = page(b, mock, 390, 844, 'dark', role='look'); go(pg, 'es/#rounds'); pg.wait_for_timeout(700)
    chk('phone: map strip above the title, no sideways scroll', ev(pg, "() => { const s = getComputedStyle(document.querySelector('section.view[data-v=rounds] .vh'), '::before'); return s.position == 'static' && parseFloat(s.height) > 60 }") and overflow(pg) == 0)
    hash_(pg, 'home', 0.6); until(pg, "() => document.querySelectorAll('#lwall button').length >= 12", ms=15000)
    ev(pg, "() => document.querySelector('#lwall').scrollIntoView()"); pg.wait_for_timeout(900)
    chk('phone: logo wall fits, two dozen at most', 12 <= ev(pg, "() => [...document.querySelectorAll('#lwall button')].filter(b => b.offsetWidth).length") <= 24 and overflow(pg) == 0)
    chk('phone: example cards stay inside their door', ev(pg, "() => [...document.querySelectorAll('main .door')].every(d => { const m = d.querySelector('.mock').getBoundingClientRect(), r = d.getBoundingClientRect(); return m.left >= r.left - 1 && m.right <= r.right + 1 })"))
    chk('K phone: no page errors', not pg.errs, pg.errs[:4]); ctx.close()


def sec_L(b):
    """links from the email notices"""
    print('L. links from email notices')
    mock = Mock(); mock.Q.append({'id': 'rq9', 'investor': 'ia', 'startup': 'sfin', 'message': 'Hola, encajamos.', 'status': 'pending', 'created': NOW, 'decided': None})
    ctx, pg = page(b, mock, 1280, 860, 'light', role=None); go(pg, 'es/#in-i-ia.tokA')
    chk('email link: an investor lands on the inbox, signed in, without the first-screen question', until(pg, "() => document.querySelectorAll('#rq-inbox .rq').length == 1", ms=20000) and not gate(pg) and role(pg) == 'inv')
    chk('email link: the key leaves the address bar and stays on the device', ev(pg, "() => location.hash") == '#match-inv' and ev(pg, "() => JSON.parse(localStorage.getItem('raised-imine') || '{}').ia") == 'tokA')
    chk('L investor: no page errors', not pg.errs, pg.errs[:4]); ctx.close()
    mock = Mock(); mock.Q.append({'id': 'rq9', 'investor': 'ia', 'startup': 'sfin', 'message': 'Hola, encajamos.', 'status': 'accepted', 'created': NOW, 'decided': NOW})
    ctx, pg = page(b, mock, 390, 844, 'dark', role=None); go(pg, 'es/#in-s-sfin.tokS')
    chk('email link: a founder lands on their requests and sees the contact', until(pg, "() => document.querySelectorAll('#rq-sent .rq').length == 1", ms=20000) and not gate(pg) and role(pg) == 'st'
        and count(pg, '#rq-sent .rq a[href]') >= 1 and ev(pg, "() => location.hash") == '#match-st' and overflow(pg) == 0)
    chk('L founder: no page errors', not pg.errs, pg.errs[:4]); ctx.close()
    mock = Mock(); ctx, pg = page(b, mock, 1280, 860, 'light', role='look'); go(pg, 'es/#in-i-ia.wrongwrongwrongwrongwrong')
    until(pg, "() => location.hash == '#match-inv'", ms=15000); pg.wait_for_timeout(900)
    chk('email link: a wrong key gives nothing', ev(pg, "() => localStorage.getItem('raised-imine')") in (None, '{}') and count(pg, '#rq-inbox .rq') == 0)
    go(pg, 'es/#nomail-i-ia.' + 'a' * 32); pg.wait_for_timeout(900)
    chk('email link: stopping the notices tells the directory and lands on the home page',
        any(x.get('kind') == 'mail' and x.get('op') == 'off' and x.get('who') == 'i' and x.get('id') == 'ia' for x in mock.posts) and ev(pg, "() => location.hash") == '#home')
    chk('L links: no page errors', not pg.errs, pg.errs[:4]); ctx.close()
    for on in (False, True):
        mock = Mock(); mock.mail = on; ctx, pg = page(b, mock, 1280, 860, 'light', role='look'); go(pg, 'es/#ilist')
        until(pg, "() => !!document.querySelector('#iform .mailh')", ms=20000); pg.wait_for_timeout(500)
        a = ev(pg, "() => { const e = document.querySelector('#iform .mailh'); return !!e && !e.hidden && e.textContent.length > 20 }")
        pg.keyboard.press('Escape'); hash_(pg, 'list', 0.8); until(pg, "() => !!document.querySelector('#sform .mailh')", ms=20000); pg.wait_for_timeout(300)
        c = ev(pg, "() => { const e = document.querySelector('#sform .mailh'); return !!e && !e.hidden && e.textContent.length > 20 }")
        chk('forms promise an email only when notices are on (%s)' % ('on' if on else 'off'), a == on and c == on, [a, c])
        chk('L hints %s: no raw keys, no page errors' % on, not rawkeys(pg) and not pg.errs, [rawkeys(pg)[:3], pg.errs[:3]]); ctx.close()


def sec_M(b):
    """what the directory keeps private, links people type, keys, Google"""
    print('M. privacy, links, keys, Google')
    mock = Mock(); ctx, pg = page(b, mock, role='look'); go(pg, 'es/#s-sfin'); until(pg, "() => !!document.querySelector('#dlg-c [data-reveal]')")
    chk('startup sheet: the email is not in the page until asked for', count(pg, '#dlg-c [data-reveal="sfin"]') == 1 and 'zz1@prueba.example' not in ev(pg, "() => document.documentElement.outerHTML"))
    pg.click('#dlg-c [data-reveal="sfin"]')
    chk('startup sheet: asking shows it, as a mail link', until(pg, "() => !!document.querySelector('#dlg-c a[href=\"mailto:zz1@prueba.example\"]')") and
        any(x.get('op') == 'reveal' and x.get('id') == 'sfin' for x in mock.posts))
    chk('startup sheet: the booking link stays', count(pg, '#dlg-c a[href="https://calendly.com/zz/finlo"]') == 1)
    pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
    mock.reveal_rate = True; hash_(pg, 's-sai', 0.8); pg.click('#dlg-c [data-reveal="sai"]')
    chk('too many emails asked for: said in words, the button works again', until(pg, "() => [...document.querySelectorAll('.toast')].some(t => t.textContent.length > 15)") and
        ev(pg, "() => { const b = document.querySelector('#dlg-c [data-reveal]'); return !!b && !b.disabled }") and 'zz2@prueba.example' not in ev(pg, "() => document.documentElement.outerHTML"), lastToast(pg))
    pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
    hash_(pg, 's-gone1', 0.3)
    chk('a listing that is gone: a sheet says so and leads to the startups', until(pg, "() => location.hash == '#raising' && document.querySelector('#dlg').open && !!document.querySelector('#dlg-c a[href=\"#raising\"]')") and
        txt(pg, '#dlg-h') == 'No hemos encontrado esto', [ev(pg, "() => location.hash"), txt(pg, '#dlg-c')[:80]])
    chk('M privacy: no page errors', not pg.errs, pg.errs[:4]); ctx.close()

    # addresses of things that are not here: a sheet says so, the address shows the section, and its button leads there
    for h, v in [('#r-999999', 'rounds'), ('#r-abc', 'rounds'), ('#i-noexiste', 'investors'), ('#s-noexiste', 'raising'), ('#iv-noexiste', 'match'), ('#foo', 'home')]:
        mock = Mock(); ctx, pg = page(b, mock, role='look'); go(pg, 'es/' + h)
        said = until(pg, "() => document.querySelector('#dlg').open && document.querySelector('#dlg-h').textContent == 'No hemos encontrado esto'")
        st = ev(pg, "() => [location.hash, (document.querySelector('[data-v].on') || {dataset: {}}).dataset.v, document.querySelectorAll('#dlg-c a[href=\"#%s\"]').length, document.querySelector('#dlg-c').innerText.length]" % v)
        chk('not found %s: said, in the %s section, with a way there' % (h, v), said and st[0] == '#' + v and st[1] == v and st[2] == 1 and st[3] > 60, st)
        pg.click('#dlg-c a[href="#%s"]' % v); pg.wait_for_timeout(500)
        chk('not found %s: the button closes the sheet on %s' % (h, v), not dlg(pg) and ev(pg, "() => (document.querySelector('[data-v].on') || {dataset: {}}).dataset.v") == v and not pg.errs, pg.errs[:3])
        ctx.close()
    mock = Mock(); ctx, pg = page(b, mock, role='look'); go(pg, 'es/#edit-x.y')
    chk('an edit link that does not work: said in its sheet', until(pg, "() => document.querySelector('#dlg').open && /no es válido/.test(document.querySelector('#dlg-c').innerText)"), txt(pg, '#dlg-c')[:120])
    ctx.close()
    mock = Mock(); ctx, pg = page(b, mock, role='look'); go(pg, '#r-999999')
    chk('not found in English too', until(pg, "() => document.querySelector('#dlg').open && document.querySelector('#dlg-h').textContent == 'We couldn’t find this'"), txt(pg, '#dlg-h'))
    ctx.close()

    # the question box knows the names in the data: who invested in a company and what an investor invested in, in six languages;
    # a name on its own; a name that is not here; the questions it already understood still read the same
    import urllib.request as _ur, unicodedata as _ud
    def pslug(x):  # the page's slug()
        x = _ud.normalize('NFD', str(x).lower()); x = ''.join(ch for ch in x if not _ud.combining(ch))
        return re.sub(r'^-|-$', '', re.sub(r'[^a-z0-9]+', '-', x))
    rq = published()
    byc = collections.Counter(pslug(r['c']) for r in rq)
    comp = 'Ramp' if byc.get('ramp') else max(rq, key=lambda r: (byc[pslug(r['c'])], len(r.get('v') or [])))['c']
    cinv = collections.Counter(n for r in rq if pslug(r['c']) == pslug(comp) for n in set((r.get('l') or []) + (r.get('v') or [])))
    byi = collections.Counter(n for r in rq for n in set(r.get('v') or []))
    inv = byi.most_common(1)[0][0]
    def ask(pg, q):
        pg.fill('#askq', q); pg.press('#askq', 'Enter'); pg.wait_for_timeout(250)
        return ev(pg, """() => ({chips: [...document.querySelectorAll('#parsed .chip')].map(c => [c.querySelector('small').textContent, c.lastChild.textContent]),
          parsed: document.querySelector('#parsed').innerText, who: (document.querySelector('#answer .who') || {}).innerText || '',
          rows: [...document.querySelectorAll('#answer .row .nm')].map(x => x.textContent), n: ([...document.querySelectorAll('#parsed > span:not(.chip)')].pop() || {textContent: ''}).textContent.replace(/\\D/g, '')})""")
    WHO = {'': 'Who invested in %s?', 'es': '¿Quién ha invertido en %s?', 'fr': 'Qui a investi dans %s ?', 'de': 'Wer hat in %s investiert?', 'it': 'Chi ha investito in %s?', 'pt': 'Quem investiu na %s?'}
    WHAT = {'': 'What has %s invested in?', 'es': '¿En qué ha invertido %s?', 'fr': 'Dans quoi a investi %s ?', 'de': 'Worin hat %s investiert?', 'it': 'In cosa ha investito %s?', 'pt': 'Em que investiu %s?'}
    CHIPC = {'': 'Company', 'es': 'Empresa', 'fr': 'Entreprise', 'de': 'Unternehmen', 'it': 'Azienda', 'pt': 'Empresa'}
    for lg in WHO:
        mock = Mock(); ctx, pg = page(b, mock, role='look'); go(pg, lg + ('/' if lg else '') + '#ask')
        a = ask(pg, WHO[lg] % comp)
        chk('question box %s: who invested in %s' % (lg or 'en', comp), [c[0] for c in a['chips']] == [CHIPC[lg]] and pslug(a['chips'][0][1]) == pslug(comp) and a['n'] == str(byc[pslug(comp)]) and a['rows'] and all(pslug(x) == pslug(comp) for x in a['rows'])
            and cinv.most_common(1)[0][0] in a['who'], a)
        a = ask(pg, WHAT[lg] % inv)
        chk('question box %s: what %s invested in' % (lg or 'en', inv), len(a['chips']) == 1 and a['chips'][0][1] == inv and a['n'] == str(byi[inv]), a)
        chk('question box %s: no page errors' % (lg or 'en'), not pg.errs, pg.errs[:3]); ctx.close()
    for lg in WHO:  # the example a phone starts with fits in its box and has an answer
        mock = Mock(); ctx, pg = page(b, mock, w=360, h=760, role='look'); go(pg, lg + ('/' if lg else '') + '#ask')
        a = ev(pg, """() => { const q = document.querySelector('#askq'), s = getComputedStyle(q), c = document.createElement('canvas').getContext('2d'); c.font = s.fontWeight + ' ' + s.fontSize + ' ' + s.fontFamily;
          return {q: q.value, ph: q.placeholder, w: Math.ceil(c.measureText(q.value).width), room: q.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight), chips: document.querySelectorAll('#parsed .chip').length, rows: document.querySelectorAll('#answer .row').length} }""")
        chk('question box %s: the example on a phone fits and has an answer' % (lg or 'en'), a['q'] and a['q'] == a['ph'] and a['w'] <= a['room'] and a['chips'] == 2 and a['rows'] >= 1, a); ctx.close()
    mock = Mock(); ctx, pg = page(b, mock, role='look'); go(pg, 'es/#ask')
    a = ask(pg, comp)
    one = next((r['c'] for r in rq if byc[pslug(r['c'])] == 1 and r['c'].isalpha() and len(r['c']) > 5), None)
    if one:
        a1 = ask(pg, '¿Quién ha invertido en %s?' % one)
        chk('question box: one round is said in the singular', [c[0] for c in a1['chips']] == ['Empresa'] and ev(pg, "() => [...document.querySelectorAll('#parsed > span:not(.chip)')].pop().textContent").strip() == '1 ronda', [one, a1])
    chk('question box: a company name on its own', [c[0] for c in a['chips']] == ['Empresa'] and pslug(a['chips'][0][1]) == pslug(comp) and a['who'].startswith('Quién ha invertido en '), a)
    a = ask(pg, '¿quién ha invertido en Zzqxv?')
    chk('question box: a company that is not here says so, and lists nothing', 'Ninguna empresa llamada «zzqxv»' in a['parsed'] and not a['rows'] and not a['chips'], a)
    a = ask(pg, '¿En qué ha invertido Zzqxv Partners?')
    chk('question box: an investor that is not here says so', 'Ningún inversor llamado «zzqxv partners»' in a['parsed'] and not a['rows'], a)
    a = ask(pg, '¿Quién ha invertido en fintech en Londres?')
    fl = sum(1 for r in rq if r.get('se') == 'Fintech' and r.get('ci') == 'London')
    chk('question box: who invested in a sector and a city reads both, and lists the investors of those rounds', [c[0] for c in a['chips']] == ['Sector', 'País', 'Ciudad'] and a['n'] == str(fl)
        and (a['who'].startswith('Inversores de estas rondas') if fl else not a['who']), a)
    a = ask(pg, 'Rondas lideradas por Balderton Capital')
    chk('question box: rounds led by an investor read as before', len(a['chips']) == 1 and 'Balderton Capital' in a['chips'][0][1] and not a['who'], a)
    a = ask(pg, 'Rondas seed en fintech')
    chk('question box: a stage and a sector read as before, no name', sorted(c[0] for c in a['chips']) == sorted(['Fase', 'Sector']) and not a['who'], a)
    ex = ev(pg, "() => [...document.querySelectorAll('#ex button')].map(b => b.textContent)")
    chk('question box: the examples ask who invested in a company and what an investor invested in', len(ex) == 8 and ex[6].startswith('¿Quién ha invertido en ') and ex[7].startswith('¿En qué ha invertido '), ex)
    pg.click('#ex button:nth-child(7)'); pg.wait_for_timeout(300)
    chk('question box: the who example answers with its investors', count(pg, '#parsed .chip') == 1 and len(txt(pg, '#answer .who')) > 20, txt(pg, '#parsed'))
    pg.click('#askopen'); pg.wait_for_timeout(500)
    chk('question box: opening the answer shows those rounds in Rounds', ev(pg, "() => location.hash") == '#rounds' and ev(pg, "() => document.querySelector('#f-q').value") != '', ev(pg, "() => [location.hash, document.querySelector('#f-q').value]"))
    chk('question box: no page errors', not pg.errs, pg.errs[:3]); ctx.close()


def sec_N(b):
    """the section pills on a phone; images and contrast"""
    print('N. the section pills on a phone; images and contrast')
    rq = published()
    # phones: the section pills that do not fit say so, with an arrow on the faded side that scrolls them
    NAVST = "() => { const l = document.querySelector('nav .links'), v = s => { const e = document.querySelector(s); return !!e && getComputedStyle(e).display !== 'none' }; return [Math.round(l.scrollLeft), l.scrollWidth > l.clientWidth + 4, v('nav .nar.r'), v('nav .nar.l')] }"
    for lg in ['es/', 'de/']:
        mock = Mock(); ctx, pg = page(b, mock, w=390, h=844, role='look'); go(pg, lg)
        a = ev(pg, NAVST)
        chk('phone nav %s: more sections than fit, and an arrow says so (on the right only, at the start)' % lg, a[1] and a[2] and not a[3], a)
        LEFT = "x => document.querySelector('nav .links').scrollLeft"   # the scroll is animated: wait for it, not for a fixed time
        pg.click('nav .nar.r'); until(pg, LEFT + " > x + 60 && getComputedStyle(document.querySelector('nav .nar.l')).display !== 'none'", a[0]); pg.wait_for_timeout(500)
        a2 = ev(pg, NAVST)
        chk('phone nav %s: the arrow scrolls the sections, and the left one appears' % lg, a2[0] > a[0] + 60 and a2[3], a2)
        pg.click('nav .nar.l'); until(pg, LEFT + " < x", a2[0]); pg.wait_for_timeout(200)
        chk('phone nav %s: and back' % lg, ev(pg, NAVST)[0] < a2[0], ev(pg, NAVST))
        chk('phone nav %s: the arrows stay out of the tab order and of screen readers (the links are reachable as they were)' % lg,
            ev(pg, "() => [...document.querySelectorAll('nav .nar')].every(b => b.tabIndex === -1 && b.getAttribute('aria-hidden') === 'true') && document.querySelectorAll('nav .links a').length >= 7"))
        chk('phone nav %s: no sideways scroll, no page errors' % lg, overflow(pg) <= 0 and not pg.errs, [overflow(pg), pg.errs[:3]]); ctx.close()
    mock = Mock(); ctx, pg = page(b, mock, w=1440, h=900, role='look'); go(pg, 'es/')
    chk('wide screen nav: arrows only when the sections do not fit', ev(pg, "() => { const l = document.querySelector('nav .links'), hid = [...document.querySelectorAll('nav .nar')].every(b => getComputedStyle(b).display === 'none'); return l.scrollWidth <= l.clientWidth + 4 ? hid : !hid }"))
    ctx.close()

    # accessibility: an image either says what it shows or is decorative next to the name it illustrates (a logo beside the company);
    # no text under 4.5:1 against its background (3:1 when large), in either theme, on the views and in a round's sheet
    NOALT = """() => [...document.querySelectorAll('img')].filter(i => { if (!i.hasAttribute('alt')) return true; if (i.alt.trim()) return false;
      const c = i.closest('button,a,tr,li,.row,.dh,.inm,[aria-label]') || i.parentElement.parentElement;
      return ((c.getAttribute('aria-label') || '') + ' ' + (c.innerText || '')).replace(/\\s+/g, ' ').trim().length < 4 }).map(i => i.outerHTML.slice(0, 90))"""
    LOWC = """root => {
      const parse = c => { let m = c.match(/^rgba?\\(([^)]+)\\)/); if (m) { const v = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return [v[0], v[1], v[2], v[3] ?? 1] }
        m = c.match(/^color\\(srgb ([^)]+)\\)/); if (m) { const v = m[1].split(/[ /]+/).filter(Boolean).map(Number); return [v[0] * 255, v[1] * 255, v[2] * 255, v[3] ?? 1] } return null };
      const blend = (f, b) => [0, 1, 2].map(i => f[i] * f[3] + b[i] * (1 - f[3])).concat(1);
      const lum = c => { const [r, g, b] = c.slice(0, 3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4 }); return .2126 * r + .7152 * g + .0722 * b };
      const page = parse(getComputedStyle(document.body).backgroundColor) || [255, 255, 255, 1];
      const bgOf = e => { const st = []; while (e) { const s = getComputedStyle(e); if (s.backgroundImage !== 'none') return null; const c = parse(s.backgroundColor);
        if (c && c[3] > 0) { st.push(c); if (c[3] >= 1) break } e = e.parentElement } let b = page; for (const c of st.reverse()) b = blend(c, b); return b };
      const low = [];
      for (const e of document.querySelector(root).querySelectorAll('*')) {
        if (![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
        const s = getComputedStyle(e); if (s.visibility === 'hidden' || !e.offsetWidth || e.closest('.av,[aria-hidden=true],svg')) continue;
        let op = 1, x = e; while (x) { op *= +getComputedStyle(x).opacity; x = x.parentElement } if (op < .5) continue;
        const b = bgOf(e), f0 = parse(s.color); if (!b || !f0) continue;
        const fg = blend([f0[0], f0[1], f0[2], f0[3] * op], b), L1 = lum(fg), L2 = lum(b), r = (Math.max(L1, L2) + .05) / (Math.min(L1, L2) + .05);
        const big = parseFloat(s.fontSize) >= 24 || (parseFloat(s.fontSize) >= 18.66 && +s.fontWeight >= 700);
        if (r < (big ? 3 : 4.5)) low.push((e.className || e.tagName) + ' ' + r.toFixed(2) + ': ' + e.textContent.trim().slice(0, 30)) }
      return low }"""
    for scheme in ['light', 'dark']:
        mock = Mock(); ctx, pg = page(b, mock, scheme=scheme, role='look'); go(pg, 'es/')
        pg.add_style_tag(content='*,*::before,*::after{transition:none!important;animation:none!important}')  # colours at rest, not mid-fade
        for v in ['home', 'match', 'rounds', 'raising', 'investors', 'companies', 'funds', 'method']:
            hash_(pg, v, 0.8)
            for y in range(0, 15000, 900):
                pg.evaluate("y => window.scrollTo(0, y)", y); pg.wait_for_timeout(60)
            pg.wait_for_timeout(500)
            if scheme == 'light':
                na = ev(pg, NOALT); chk('images on %s: each says what it shows, or sits beside the name it illustrates' % v, not na, na[:3])
            low = ev(pg, LOWC, 'body'); chk('contrast %s on %s: no text under AA' % (scheme, v), not low, low[:4])
        hash_(pg, 'r-' + str(max(rq, key=lambda r: len(r.get('v') or []))['i']), 1.0)
        low = ev(pg, LOWC, '#dlg'); chk('contrast %s in a round sheet: no text under AA' % scheme, dlg(pg) and not low, low[:4])
        if scheme == 'light':
            na = ev(pg, NOALT); chk('images in a round sheet: alt or beside the name', not na, na[:3])
        chk('accessibility %s: no page errors' % scheme, not pg.errs, pg.errs[:3]); ctx.close()


def sec_O(b):
    """inferred cities; the weight of the home"""
    print('O. inferred cities; the weight of the home')
    rq = published()
    # a city the article did not give, taken from another round of the company or from its website, is marked as inferred
    mock = Mock(); ctx, pg = page(b, mock, role='look'); go(pg, 'es/')
    for cf, said in [('web', 'deducida de la web de la empresa'), ('co', 'deducida de otra de sus rondas')]:
        x = next((r for r in rq if r.get('cf') == cf and r.get('ci')), None)
        if x:
            hash_(pg, 'r-%d' % x['i'], 1.0)
            chk('an inferred city (%s) says so in its sheet' % cf, dlg(pg) and said in txt(pg, '#dlg-c .kv'), [x['c'], txt(pg, '#dlg-c .kv')[:160]])
            pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
    y = next(r for r in rq if r.get('ci') and not r.get('cf'))
    hash_(pg, 'r-%d' % y['i'], 1.0)
    chk('a city the article gave is not marked', dlg(pg) and count(pg, '#dlg-c .kv .inf') == 0, txt(pg, '#dlg-c .kv')[:120])
    pg.keyboard.press('Escape'); hash_(pg, 'method', 0.8)
    chk('the method page explains where cities come from', 'deducida' in txt(pg, '[data-v="method"]'), txt(pg, '[data-v="method"]')[-200:])
    chk('inferred cities: no page errors', not pg.errs, pg.errs[:3]); ctx.close()

    # weight: the home paints its first screen from home.json (a few KB) while the whole base (rounds.json) is still on its way,
    # then the same figures again from the whole base; the texts in every language no longer hold the first paint
    hj_raw = _ur.urlopen(_ur.Request(BASE + 'home.json', headers={'User-Agent': 'site-check'}), timeout=40).read(); hj = json.loads(hj_raw)
    chk('home.json is light: under 12 KB', len(hj_raw) < 12000 and len(hj['t']) == 40 and hj['n'] == len(rq), [len(hj_raw), hj['n'], len(rq)])
    es_html = _ur.urlopen(_ur.Request(BASE + 'es/', headers={'User-Agent': 'site-check'}), timeout=40).read().decode()
    head = es_html[:es_html.index('</head>')]
    chk('the head asks for the data at once and does not wait for i18n.js', "'home.json'" in head and 'rounds.json' in head and '<script src="../i18n.js"' not in head
        and 'rel="preload" href="../i18n.js"' in head and es_html.index('<script src="../i18n.js"') > es_html.index('<main>'))
    FIRST = ("() => [!!document.querySelector('#boot'), ...['#hr', '#hc', '#hk'].map(s => (document.querySelector(s) || {}).textContent || ''), "
             "document.querySelector('#week').innerText, document.querySelector('#tick').children.length, "
             "[...document.querySelectorAll('#grank li')].map(l => l.innerText.replace(/\\s+/g, ' ')).join(' | '), document.querySelector('#live').textContent]")
    for w, h in [(390, 844), (1280, 860)]:
        mock = Mock(); ctx, pg = page(b, mock, w=w, h=h, role='look', globe=w < 500); held = []
        pg.route('**/rounds.json', lambda r: held.append(r))  # the whole base waits until we let it go
        pg.goto(BASE + 'es/', wait_until='domcontentloaded')
        until(pg, "n => document.querySelector('#week').textContent.length > 10 && document.querySelector('#hr').textContent.replace(/\\D/g, '') == n", str(hj['n']), ms=30000)
        a = ev(pg, FIRST)
        for _ in range(40):  # the count-ups end: two looks alike
            pg.wait_for_timeout(300); z = ev(pg, FIRST)
            if z == a: break
            a = z
        chk('%d px: the first screen paints from home.json while rounds.json is still coming' % w,
            a[0] and len(held) == 1 and a[5] == 2 * len(hj['t']) and a[6].count(' | ') == 7 and all(a[1:4]), a[:5])
        for r in held:
            r.continue_()
        pg.wait_for_function("() => !document.querySelector('#boot')", timeout=40000); pg.wait_for_timeout(900)
        z = ev(pg, FIRST)
        chk('%d px: the whole base shows the same first screen' % w, a[1:] == z[1:], [x for x in zip(a[1:], z[1:]) if x[0] != x[1]][:3])
        chk('%d px: light first screen, no page errors' % w, not pg.errs, pg.errs[:3])
        if w < 500:  # a phone gets the 2k Earth
            until(pg, "() => document.querySelectorAll('#gl canvas').length >= 1", ms=30000)
            for _ in range(100):  # the texture is asked for a moment after the canvas appears
                tex = [u.rsplit('/', 1)[-1] for u in pg.reqs if '/vendor/earth-' in u and 'k.jpg' in u]
                if tex: break
                pg.wait_for_timeout(200)
            chk('a phone gets the 2k Earth, not the 4k', tex and all(u == 'earth-2k.jpg' for u in tex), tex)
        ctx.close()
    mock = Mock(); ctx, pg = page(b, mock, role='look'); go(pg, 'es/#r-%d' % rq[0]['i'])
    chk('a link to a round skips home.json and opens the round',
        dlg(pg) and not any(u.endswith('/home.json') for u in pg.reqs) and sum(u.endswith('/rounds.json') for u in pg.reqs) == 1,
        [u.rsplit('/', 1)[-1] for u in pg.reqs if u.endswith('.json')])
    pg.keyboard.press('Escape'); hash_(pg, 'home', 0.8)
    chk('then the home from the whole base, no second download', len(txt(pg, '#week')) > 10 and sum(u.endswith('/rounds.json') for u in pg.reqs) == 1, txt(pg, '#week')[:80])
    chk('weight checks: no page errors', not pg.errs, pg.errs[:3]); ctx.close()


def sec_P(b):
    """links people type, keys, unsaved forms, Google"""
    print('P. links people type, keys, unsaved forms, Google')
    # links people type: only http(s) ever becomes a link
    mock = Mock(); sbad = {'about': 'x', 'traction': '', 'created': NOW, 'updated': NOW, 'id': 'sbad', 'name': 'ZZ Malo', 'pitch': 'Una prueba de enlaces raros.', 'sector': 'Fintech', 'stage': 'Seed',
        'country': 'Spain', 'city': 'Madrid', 'target': 900000, 'calendar': 'javascript:alert(1)', 'website': 'javascript:alert(2)', 'linkedin': 'data:text/html,hola', 'deck': 'vbscript:x', 'email': 'x@prueba.example', 'founder': 'ZZ', 'role': 'CEO'}
    mock.S.append(sbad); mock.I[0]['website'] = 'javascript:alert(3)'; mock.I[0]['dv'] = True; mock.S[0]['dv'] = True
    ctx, pg = page(b, mock, role='look'); go(pg, 'es/#raising'); until(pg, "() => document.querySelectorAll('#s-list .scard').length == 4")
    # the site's own pages (privacy.html, legal.html, linked from the footer and the consent boxes) are the only plain relative links
    unsafe = "() => [...document.querySelectorAll('a[href]')].filter(a => !/^(https?:|mailto:|#|\\.|\\/|(privacy|legal)\\.html$)/.test(a.getAttribute('href'))).map(a => a.getAttribute('href'))"
    chk('typed links: nothing but http(s) becomes a link in the list', ev(pg, unsafe) == [], ev(pg, unsafe))
    chk('typed links: no booking button without a real booking link', ev(pg, "() => { const c = [...document.querySelectorAll('#s-list .scard')].find(x => x.textContent.includes('ZZ Malo')); return !!c && !c.querySelector('a.btn') }"))
    chk('verified mark on the card that has it, and only there', count(pg, '#s-list .scard .dv') == 1 and 'ZZ Finlo' in ev(pg, "() => document.querySelector('#s-list .scard .dv').closest('.scard').textContent"))
    hash_(pg, 's-sbad', 0.8)
    chk('typed links: the sheet shows no site, booking or source links', dlg(pg) and ev(pg, unsafe) == [] and count(pg, '#dlg-c a.dsite') == 0 and count(pg, '#dlg-c .src a') == 0 and count(pg, '#dlg-c a.btn') == 0)
    pg.keyboard.press('Escape'); pg.wait_for_timeout(300); hash_(pg, 's-sfin', 0.8)
    chk('verified mark on the sheet, named for screen readers', count(pg, '#dlg-c h2 .dv') == 1 and len(ev(pg, "() => document.querySelector('#dlg-c h2 .dv .srt').textContent")) > 5)
    pg.keyboard.press('Escape'); pg.wait_for_timeout(300); hash_(pg, 'iv-ia', 0.8)
    chk('investor sheet: verified mark, and no unsafe site link', count(pg, '#dlg-c h2 .dv') == 1 and ev(pg, unsafe) == [] and count(pg, '#dlg-c .src a') == 0)
    chk('M links: no page errors', not pg.errs, pg.errs[:4]); ctx.close()

    # one startup: singular
    mock = Mock(); mock.S = mock.S[:1]; ctx, pg = page(b, mock, role='look'); go(pg, '#raising'); until(pg, "() => !!document.querySelector('#s-sum span')")
    chk('one startup: the count says startup, not startups', ev(pg, "() => document.querySelector('#s-sum span').textContent") == 'startup', ev(pg, "() => document.querySelector('#s-sum span').textContent"))
    ctx.close()

    # keys: sign out here, sign out everywhere
    mock = Mock(); ctx, pg = page(b, mock, role='st', store={'raised-mine': json.dumps({'sfin': 'tokS'})}); go(pg, 'es/#list')
    chk('a device with a listing edits it instead of publishing a second one', until(pg, "() => location.hash == '#edit-sfin.tokS' && !!document.querySelector('#fdel')") and count(pg, '#sform .stn') == 0)
    chk('edit: both key buttons, no raw keys', count(pg, '#fout') == 1 and count(pg, '#frekey') == 1 and not rawkeys(pg), rawkeys(pg)[:4])
    n0 = len(mock.gets); pg.click('#frekey')
    chk('sign out everywhere: a new private link, kept on this device', until(pg, "() => ((document.querySelector('#plink') || {}).value || '').includes('#edit-sfin.newkey')") and
        ev(pg, "() => JSON.parse(localStorage.getItem('raised-mine')).sfin").startswith('newkey') and any(x.get('op') == 'rekey' and x.get('token') == 'tokS' for x in mock.posts))
    chk('sign out everywhere: the list is asked for fresh', any('fresh=1' in u for u in mock.gets[n0:]), mock.gets[n0:])
    pg.keyboard.press('Escape'); until(pg, "() => !document.querySelector('#dlg').open && !/^#edit-/.test(location.hash)")  # closing puts the address back a moment later
    tk = ev(pg, "() => JSON.parse(localStorage.getItem('raised-mine')).sfin"); hash_(pg, 'edit-sfin.' + tk, 0.8)
    pg.click('#fout'); pg.wait_for_timeout(500)
    chk('sign out here: the key leaves this device, the dialog closes', ev(pg, "() => localStorage.getItem('raised-mine')") in ('{}', None) and not dlg(pg))
    chk('M keys: no page errors', not pg.errs, pg.errs[:4]); ctx.close()

    # a link from a confirmation email carries a code; the directory gets it
    mock = Mock(); ctx, pg = page(b, mock, role=None); go(pg, 'es/#in-s-sfin.tokS.' + 'A' * 22)
    chk('confirmation link: signed in, the code sent once, no gate', until(pg, "() => location.hash == '#match-st'") and not gate(pg) and
        until(pg, "() => JSON.parse(localStorage.getItem('raised-mine') || '{}').sfin == 'tokS'") and [x.get('ok') for x in mock.posts if x.get('op') == 'get'] == ['A' * 22])
    chk('M confirm: no page errors', not pg.errs, pg.errs[:4]); ctx.close()

    # the side switch follows in the address
    mock = Mock(); ctx, pg = page(b, mock, role='inv'); go(pg, 'es/#match-inv'); pg.click('[data-role="st"]'); pg.wait_for_timeout(500)
    chk('side switch: the address follows', ev(pg, "() => location.hash") == '#match-st' and role(pg) == 'st')
    ctx.close()

    # a form in steps with something typed: a stray click outside does not lose it; Escape asks first
    mock = Mock(); ctx, pg = page(b, mock, role='inv'); go(pg, 'es/#ilist'); until(pg, "() => !!document.querySelector('#iv-name')")
    pg.fill('#iv-name', 'ZZ Algo escrito'); pg.mouse.click(4, 4); pg.wait_for_timeout(300)
    chk('typed form: a click outside keeps it open', dlg(pg) and ev(pg, "() => document.querySelector('#iv-name').value") == 'ZZ Algo escrito')
    pg.ans = False; pg.keyboard.press('Escape'); pg.wait_for_timeout(400)
    chk('typed form: Escape asks, and staying keeps it', dlg(pg) and len(pg.asked) == 1 and len(pg.asked[0]) > 10, pg.asked)
    pg.ans = True; pg.keyboard.press('Escape'); pg.wait_for_timeout(400)
    chk('typed form: confirming closes it', not dlg(pg))
    hash_(pg, 'ilist', 0.8); pg.mouse.click(4, 4); pg.wait_for_timeout(400)
    chk('untouched form: a click outside closes it', not dlg(pg))
    chk('M forms: no page errors', not pg.errs, pg.errs[:4]); ctx.close()

    # Google: off until the directory gives a client id; then the gate, the panel and the forms offer it
    mock = Mock(); ctx, pg = page(b, mock, role=None); go(pg, 'es/'); pg.wait_for_timeout(600)
    chk('Google off: nothing shown, nothing loaded from Google', gate(pg) and not vis(pg, '#gate .gsi') and not any('accounts.google.com' in u for u in pg.reqs))
    ctx.close()
    mock = Mock(); mock.gid = 'zz-test.apps.googleusercontent.com'; mock.gprof = [{'who': 'i', 'id': 'ia', 'name': 'ZZ Alba Ruiz', 'token': 'tokA'}]
    ctx, pg = page(b, mock, role=None); gstub(ctx); go(pg, 'es/')
    chk('Google on: the gate offers it, without loading Google yet', until(pg, "() => { const e = document.querySelector('#gate .gsi'); return !!e && !e.hidden }") and
        not any('accounts.google.com' in u for u in pg.reqs) and not rawkeys(pg), rawkeys(pg)[:4])
    pg.click('#gate [data-gsi]')
    chk('Google on: asking loads the official button with this site\'s client id', until(pg, "() => !!document.querySelector('#gbtn')") and
        ev(pg, "() => window.__g.client_id") == mock.gid and ev(pg, "() => window.__g.auto_select") is False)
    pg.click('#gbtn')
    chk('Google sign-in: the account\'s profile is on this device, straight to its panel', until(pg, "() => location.hash == '#match-inv' && !!document.querySelector('#rq-inbox')", ms=15000) and
        not gate(pg) and ev(pg, "() => JSON.parse(localStorage.getItem('raised-imine') || '{}').ia") == 'tokA')
    gp = next((x for x in mock.posts if x.get('kind') == 'google'), {})
    chk('Google sign-in: the token goes to the directory, with what the device already holds', gp.get('op') == 'in' and gp.get('credential', '').startswith('eyJ') and gp.get('own') == [], gp)
    chk('M google: no page errors', not pg.errs, pg.errs[:4]); ctx.close()
    mock = Mock(); mock.gid = 'zz-test.apps.googleusercontent.com'; ctx, pg = page(b, mock, role='inv'); gstub(ctx); go(pg, 'es/#ilist')
    until(pg, "() => !!document.querySelector('#iform [data-gsi]')"); pg.click('#iform [data-gsi]'); until(pg, "() => !!document.querySelector('#gbtn')"); pg.click('#gbtn')
    chk('Google, no profile yet: the form fills in name and email', until(pg, "() => document.querySelector('#iv-email').value == 'zz.google@prueba.example'") and
        ev(pg, "() => document.querySelector('#iv-name').value") == 'ZZ Google Prueba' and dlg(pg) and len(lastToast(pg)) > 8)
    pg.select_option('#iv-type', 'Angel'); nxt(pg, '#iform'); nxt(pg, '#iform')
    pg.check('#iform input[name=consent]'); pg.wait_for_timeout(4200); sub(pg, '#iform'); pg.wait_for_timeout(800)
    cr = next((x for x in mock.posts if x.get('op') == 'create'), {})
    chk('Google, no profile yet: the new profile goes with the sign-in, to be tied to the account',
        cr.get('kind') == 'investor' and cr.get('credential', '').startswith('eyJ') and cr.get('email') == 'zz.google@prueba.example' and cr.get('name') == 'ZZ Google Prueba', cr)
    ctx.close()
    mock = Mock(); mock.gid = 'zz-test.apps.googleusercontent.com'; mock.gbad = True; ctx, pg = page(b, mock, role='look'); gstub(ctx); go(pg, 'es/#match-inv')
    until(pg, "() => !!document.querySelector('#mcrit [data-gsi], #mres [data-gsi]')"); pg.click('[data-gsi]'); until(pg, "() => !!document.querySelector('#gbtn')"); pg.click('#gbtn')
    chk('Google refused: said in words, nothing stored', until(pg, "() => document.querySelectorAll('.toast').length > 0") and ev(pg, "() => localStorage.getItem('raised-imine')") in (None, '{}'), lastToast(pg))
    chk('M google errors: no page errors', not pg.errs, pg.errs[:4]); ctx.close()


def sec_Q(b):
    """the review of 23 December 2026: the home on a phone, the latest rounds, sharing, focus, filters"""
    print('Q. review of the home and the sheets')
    rq = sorted(published(), key=lambda r: r['d'], reverse=True)
    mock = Mock(); ctx, pg = page(b, mock, 1440, 900); go(pg, 'es/')
    until(pg, "() => document.querySelectorAll('#ltlist .row').length == 10 && document.querySelectorAll('#tm button').length > 5")
    got = ev(pg, "() => [...document.querySelectorAll('#ltlist .row')].map(r => +r.dataset.r)")
    day = {r['i']: r['d'] for r in rq}
    chk('home: the 10 latest rounds, newest first', len(got) == 10 and [day.get(i) for i in got] == [r['d'] for r in rq[:10]], got)
    chk('home: a section further down is in its place, never transparent, before it is reached', ev(pg, "() => [...document.querySelectorAll('.rv')].every(e => getComputedStyle(e).opacity == '1')"))
    chk('treemap: every tile says whose it is (name or logo), and no name is cut', ev(pg, """() => [...document.querySelectorAll('#tm button')].filter(t => { const n = t.querySelector('b'), on = n && getComputedStyle(n).display != 'none', a = t.querySelector('.av');
        return on ? n.scrollWidth > n.clientWidth + 1 || n.getBoundingClientRect().bottom > t.getBoundingClientRect().bottom : !a }).map(t => t.title)""") == [])
    chk('the button on the dark band can be read in the light theme', ev(pg, "() => { const c = getComputedStyle(document.querySelector('.how .btn.glass, .deep .btn.glass')).color.match(/\\d+/g).map(Number); return Math.min(...c.slice(0, 3)) > 200 }"))
    chk('footer: the six languages in a row of their own, the current one marked', ev(pg, """() => { const a = [...document.querySelectorAll('#flangs a')], y = new Set(a.map(x => Math.round(x.getBoundingClientRect().top)));
        return a.length == 6 && y.size == 1 && a.filter(x => x.getAttribute('aria-current')).map(x => x.lang).join() == 'es' }"""))
    # the ranking: one line of detail under every name, all rows the same height
    chk('ranking: every row has the same height and keeps its whole sentence in the tooltip', ev(pg, "() => { const b = [...document.querySelectorAll('#grank button')], h = b.map(x => Math.round(x.offsetHeight)); return b.length == 8 && Math.max(...h) - Math.min(...h) <= 1 && b.every(x => x.title.length > 10) }"))
    # sharing a sheet copies its public address
    ev(pg, "() => Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: t => { window.__copied = t; return Promise.resolve() } } })")
    two = next((x for x in rq if x.get('src') and any(m.get('t') == x['src'] for m in x.get('m') or [])), None)
    hash_(pg, 'r-%d' % two['i'], 0.7)
    chk('a sheet opens with the focus on its title', ev(pg, "() => document.activeElement && document.activeElement.id == 'dlg-h'"))
    pg.click('#dlg-c [data-share]'); pg.wait_for_timeout(300)
    chk('share: copies the address of the sheet and says so', ev(pg, "() => window.__copied") == BASE + 'es/#r-%d' % two['i'] and ev(pg, "() => document.querySelector('#dlg-c [data-share]').innerText.trim()") != 'Compartir', ev(pg, "() => window.__copied"))
    pg.wait_for_timeout(2300); chk('share: the button goes back to its name', ev(pg, "() => document.querySelector('#dlg-c [data-share]').innerText.trim()") == 'Compartir')
    src = ev(pg, "() => [...document.querySelectorAll('#dlg-c .src a span')].map(x => x.textContent)")
    chk('sources: two articles of one outlet are told apart', len(src) >= 2 and len(set(src)) == len(src), src)
    pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
    # an investor's sheet marks the rounds it led
    lead = collections.Counter(n for x in rq for n in x['l']); all_ = collections.Counter(n for x in rq for n in x['v'])
    name = next(n for n, c in lead.most_common() if 3 <= c < all_[n])
    hash_(pg, 'investors', 0.6); pg.fill('#i-q', name); pg.wait_for_timeout(400)
    chk('investors: the name is a real link, for the keyboard', ev(pg, "n => [...document.querySelectorAll('#itab tbody a.nm')].some(a => a.textContent == n && /^#i-/.test(a.getAttribute('href')))", name))
    ev(pg, "n => [...document.querySelectorAll('#itab tbody a.nm')].find(a => a.textContent == n).click()", name); pg.wait_for_timeout(600)
    chk('investor sheet: the rounds it led are marked', dlg(pg) and ev(pg, "() => [...document.querySelectorAll('#dlg-c .list .row .kd')].length") == lead[name] and count(pg, '#dlg-c .list .row') == all_[name], [name, lead[name], all_[name]])
    pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
    # a filter shows its own name, and the way back once something is chosen
    hash_(pg, 'rounds', 0.6); o0 = lambda: ev(pg, "() => document.querySelector('#f-st').options[0].textContent")
    was = o0(); pg.select_option('#f-st', 'Seed'); pg.wait_for_timeout(200); then = o0(); pg.select_option('#f-st', ''); pg.wait_for_timeout(200)
    chk('filters: "Fase", then "Todas las fases" once one is chosen, then "Fase" again', [was, then, o0()] == ['Fase', 'Todas las fases', 'Fase'], [was, then, o0()])
    hash_(pg, 'method', 0.5); m = txt(pg, '#method-body')
    chk('method: says what happens with monthly recaps and with listed companies', 'resumen mensual' in m and 'cotizan en bolsa' in m)
    chk('Q no page errors (desktop)', not pg.errs, pg.errs[:4]); ctx.close()
    # a phone
    for w, h in [(390, 844), (360, 740)]:
        mock = Mock(); ctx, pg = page(b, mock, w, h, role=None); go(pg, 'es/'); until(pg, "() => document.querySelector('#gate').open")
        chk('%dx%d: the first choice fits on one screen, with the way to the data' % (w, h), ev(pg, "() => [...document.querySelectorAll('#gate-doors .btn, #gate [data-gate=\"look\"]')].every(e => { const r = e.getBoundingClientRect(); return r.height > 0 && r.bottom <= innerHeight })"),
            ev(pg, "() => [...document.querySelectorAll('#gate-doors .btn, #gate [data-gate=\"look\"]')].map(e => Math.round(e.getBoundingClientRect().bottom))"))
        ctx.close()
    mock = Mock(); ctx, pg = page(b, mock, 390, 844); go(pg, 'es/#investors'); pg.wait_for_timeout(500)
    chk('phone: an investor is two short lines: name, rounds, sectors, typical round', ev(pg, """() => { const r = [...document.querySelectorAll('#itab tbody tr')].slice(0, 10); return r.length == 10 && r.every(t => t.offsetHeight < 96 && [...t.cells].filter(c => c.offsetWidth).length == 4) }""") and overflow(pg) == 0)
    pg.click('#itab tbody a.nm'); pg.wait_for_timeout(600)
    X = "() => { const x = document.querySelector('#dlg-c .x').getBoundingClientRect(), g = document.createRange(); return [...document.querySelectorAll('#dlg-c .dh *')].filter(e => !e.closest('.x') && [...e.childNodes].some(n => n.nodeType == 3 && n.textContent.trim())).filter(e => { g.selectNodeContents(e); return [...g.getClientRects()].some(r => r.right > x.left && r.left < x.right && r.bottom > x.top && r.top < x.bottom) }).map(e => e.textContent.slice(0, 40)) }"
    for h in ['i-' + slug_(name), 'r-%d' % two['i'], 's-sfin', 'iv-ia', 'list', 'ilist']:
        hash_(pg, h, 0.7)
        chk('phone, #%s: nothing runs under the close button' % h.split('-')[0], dlg(pg) and ev(pg, X) == [], ev(pg, X))
    chk('Q no page errors (phone)', not pg.errs, pg.errs[:4]); ctx.close()


def sec_R(b):
    """the first moments on a slow line: what is on screen before the scripts and the data are in, and what is clicked meanwhile"""
    print('R. the first moments on a slow line')
    def slow(path, hold, role=None, w=390, h=844, **kw):
        """a page whose files in hold do not arrive until free(name) lets them"""
        mock = Mock(); ctx, pg = page(b, mock, w, h, role=role, **kw); held, stop = [], set(hold)
        ctx.route('**/globe.js', lambda r: r.abort())
        def keep(name): return lambda r: held.append((name, r)) if name in stop else r.continue_()
        for x in hold: ctx.route('**/' + x, keep(x))
        def free(*names):
            for x in names or list(stop): stop.discard(x)
            for x, r in [y for y in held if y[0] not in stop]: held.remove((x, r)); r.continue_()
        pg.goto(BASE + path, wait_until='commit'); return ctx, pg, free
    ready = lambda pg: until(pg, "() => !document.querySelector('#boot')")
    scripts = lambda pg: until(pg, "() => document.querySelector('[data-v].on')")   # show() has run
    onscreen = "s => { const e = document.querySelector(s); if (!e) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.top >= 0 && r.bottom <= innerHeight && getComputedStyle(e).visibility === 'visible' }"
    BOTH = ('i18n.js', 'rounds.json')
    # a first visit: the choice is there before the scripts, and what is chosen then is taken up when they are in
    ctx, pg, free = slow('es/', BOTH)
    chk('first visit, no scripts yet: the choice is open, in Spanish, with both sides', until(pg, "() => document.querySelector('#gate').open") and count(pg, '#gate-doors .door') == 2
        and txt(pg, '#gate-h') == 'Primero, ¿quién eres?' and 'Soy inversor' in txt(pg, '#gate-doors') and ev(pg, "() => document.querySelector('#gate-lang').value") == 'es', txt(pg, '#gate')[:200])
    chk('first visit: the photo is asked for at once', any('horizon.webp' in u for u in pg.reqs))
    pg.click('#gate-doors .door[data-gate="inv"]')
    chk('a side chosen before the scripts: the button says it is on its way', ev(pg, "() => [...document.querySelectorAll('#gate-doors [aria-busy=true]')].map(e => e.dataset.gate)") == ['inv'])
    free('i18n.js'); scripts(pg); pg.wait_for_timeout(200)
    chk('the scripts are in, the data is not: still open, still on its way, no form yet', gate(pg) and ev(pg, "() => document.querySelector('#gate-doors [data-gate=inv]').getAttribute('aria-busy')") == 'true' and not dlg(pg))
    free(); ready(pg)
    chk('the data is in: the investor form opens by itself', until(pg, "() => !!document.querySelector('#iform')") and not gate(pg) and role(pg) == 'inv' and count(pg, '[aria-busy=true]') == 0)
    chk('R first visit: no page errors', not pg.errs, pg.errs[:4]); ctx.close()
    ctx, pg, free = slow('es/', BOTH); until(pg, "() => document.querySelector('#gate').open"); pg.click('#gate [data-gate="look"]')
    chk('only looking, before the scripts: the landing at once', not gate(pg) and ev(pg, onscreen, 'h1'))
    free(); ready(pg); pg.wait_for_timeout(300)
    chk('only looking: remembered, and the choice does not come back', role(pg) == 'look' and not gate(pg) and not pg.errs, pg.errs[:4]); ctx.close()
    # someone who has been here: the landing, whole, and nothing moves when the figures come
    PLACE = "() => ['h1', '.lead', '.hero .ctas', '.stage', '.rankp'].map(s => Math.round(document.querySelector(s).getBoundingClientRect().top + scrollY))"
    for w, h in [(390, 844), (1440, 900)]:
        ctx, pg, free = slow('es/', BOTH + ('home.json',), role='look', w=w, h=h); until(pg, "() => document.querySelector('footer')"); pg.wait_for_timeout(1400)
        chk('%d px, no scripts yet: the title, what it is and both buttons; not the footer' % w, all(ev(pg, onscreen, x) for x in ('h1', '.lead', '.hero .ctas .btn')) and ev(pg, "() => document.querySelector('footer').getBoundingClientRect().top > innerHeight"))
        chk('%d px, no scripts yet: the language menu says Español' % w, ev(pg, "() => { const s = document.querySelector('#lang'); return s.options[s.selectedIndex].textContent }") == 'Español')
        ev(pg, "() => Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 1500))])"); a = ev(pg, PLACE)   # WebKit: not ready while the page is loading
        free('i18n.js', 'home.json'); until(pg, "() => /\\d/.test(document.querySelector('#week').textContent)"); m = ev(pg, PLACE)
        free(); ready(pg); pg.wait_for_timeout(300); z = ev(pg, PLACE)
        chk('%d px: nothing in the first screen moves when the figures and the data come' % w, all(abs(x[i] - a[i]) <= (2, 2, 2, 2, 6)[i] for x in (m, z) for i in range(5)), [a, m, z])   # the ranking: its rows are a hair shorter in Safari
        chk('R %d px: no page errors' % w, not pg.errs, pg.errs[:4]); ctx.close()
    # reading on while the data comes
    ctx, pg, free = slow('es/', ('rounds.json',), role='look'); scripts(pg); pg.wait_for_timeout(300)
    ev(pg, "() => scrollTo(0, 700)"); pg.wait_for_timeout(200); y = ev(pg, 'scrollY'); free(); ready(pg); pg.wait_for_timeout(400)
    chk('the data comes while someone reads further down: they stay there', y > 500 and abs(ev(pg, 'scrollY') - y) < 60, [y, ev(pg, 'scrollY')]); ctx.close()
    # a link to a view, and a click on the menu, before the data
    ctx, pg, free = slow('es/#rounds', BOTH, role='look'); until(pg, "() => document.querySelector('footer')")
    chk('a link to the rounds, no scripts yet: its title', ev(pg, onscreen, '[data-v=rounds] h2') and not ev(pg, onscreen, 'h1'))
    free('i18n.js'); scripts(pg)
    chk('its data on the way: the shape of the rows, never "0 rounds" or "no results"', not vis(pg, '#f-list .row') and ev(pg, "() => getComputedStyle(document.querySelector('#f-list')).visibility") == 'hidden' and not re.search(r'\b0\b', txt(pg, '[data-v=rounds]')), txt(pg, '[data-v=rounds]')[:200])
    pg.evaluate("() => document.querySelector('nav a[href=\"#investors\"]').click()"); pg.wait_for_timeout(300)
    chk('the menu answers before the data: the title of the investors', ev(pg, onscreen, '[data-v=investors] h2') and ev(pg, "() => document.querySelector('nav a[aria-current=page]').getAttribute('href')") == '#investors')
    free(); ready(pg)
    chk('the data is in: the investors are listed', until(pg, "() => document.querySelectorAll('#itab tbody tr').length > 20") and vis(pg, '#itab') and not pg.errs, pg.errs[:4]); ctx.close()
    # another language, before the scripts and before the data
    ctx, pg, free = slow('es/', BOTH); until(pg, "() => document.querySelector('#gate').open")
    pg.select_option('#gate-lang', 'fr'); free()
    chk('another language before the scripts: its page, with the choice open in it', until(pg, "() => /\\/fr\\/$/.test(location.pathname) && document.querySelector('#gate').open") and ready(pg) and txt(pg, '#gate-h').startswith('D’abord'), [ev(pg, 'location.pathname'), txt(pg, '#gate-h')]); ctx.close()
    ctx, pg, free = slow('es/', ('rounds.json',), role='look'); scripts(pg); pg.wait_for_timeout(200); pg.select_option('#lang', 'it')
    chk('another language before the data: the texts change at once', until(pg, "() => document.documentElement.lang === 'it' && document.querySelector('.hero .btn').textContent === 'Sono un investitore'"), txt(pg, '.hero .btn'))
    free(); ready(pg); pg.wait_for_timeout(300)
    chk('another language before the data: and the data comes in it', 'round' in txt(pg, '#week') and txt(pg, '#ltlist') and not pg.errs, [txt(pg, '#week'), pg.errs[:4]]); ctx.close()
    # the bare address opens in the reader's language
    for loc, store, want in [('es-ES', {}, 'es/'), ('pt-BR', {}, 'pt/'), ('en-GB', {}, ''), ('ja-JP', {}, ''), ('es-ES', {'raised-lang': 'en'}, ''), ('en-US', {'raised-lang': 'de'}, 'de/')]:
        mock = Mock(); ctx, pg = page(b, mock, 390, 844, store=store, locale=loc); ctx.route('**/globe.js', lambda r: r.abort()); pg.goto(BASE + '?x=1#rounds'); ready(pg)
        chk('the bare address, browser in %s%s: /%s, and the rest of the address stays' % (loc, ', %s chosen here before' % store['raised-lang'] if store else '', want),
            pg.url == BASE + want + '?x=1#rounds' and ev(pg, 'document.documentElement.lang') == (want.strip('/') or 'en') and not pg.errs, [pg.url, pg.errs[:3]]); ctx.close()
    # the data does not come
    mock = Mock(); ctx, pg = page(b, mock, 390, 844, role=None); broken = [True]
    ctx.route('**/rounds.json', lambda r: r.abort() if broken[0] else r.continue_()); pg.goto(BASE + 'es/')
    chk('the data fails: said on screen, whole, and not under the choice', until(pg, "() => /Recarga/.test(document.querySelector('#boot').textContent)") and ev(pg, onscreen, '#boot') and ev(pg, "() => { const r = document.querySelector('#boot').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth }") and not gate(pg), txt(pg, '#boot'))
    broken[0] = False; pg.click('.hero [data-gate="st"]')
    chk('a side chosen after that loads the page again, with the choice', until(pg, "() => !document.querySelector('#boot') && document.querySelector('#gate').open"), [gate(pg)]); ctx.close()
    # Back from a sheet: the list stays where it was
    mock = Mock(); ctx, pg = page(b, mock, 390, 844); ctx.route('**/globe.js', lambda r: r.abort()); go(pg, 'es/#rounds')
    for how in ('Back', 'the close button'):
        ev(pg, "() => scrollTo(0, 2600)"); pg.wait_for_timeout(200); y = ev(pg, 'scrollY')
        ev(pg, "() => [...document.querySelectorAll('#f-list [data-r]')].find(e => { const r = e.getBoundingClientRect(); return r.top > 150 && r.bottom < 800 }).click()")
        was = until(pg, "() => document.querySelector('#dlg').open")
        pg.go_back() if how == 'Back' else pg.click('#dlg .x'); shut = until(pg, "() => !document.querySelector('#dlg').open"); pg.wait_for_timeout(300)
        chk('a round opened from far down the list, closed with %s: the list is where it was' % how, was and shut and y > 2000 and abs(ev(pg, 'scrollY') - y) < 4 and ev(pg, 'location.hash') == '#rounds', [y, ev(pg, 'scrollY'), ev(pg, 'location.hash')])
    chk('R back: no page errors', not pg.errs, pg.errs[:4]); ctx.close()
    # nothing jumps while the page loads (what Google calls layout shift; only Chromium measures it)
    if ENGINE == 'chromium':
        for path, role_, w, h in [('es/', None, 390, 844), ('pt/', 'look', 390, 844), ('es/', 'look', 1440, 900), ('de/#rounds', 'look', 390, 844), ('es/#investors', 'look', 1440, 900)]:
            mock = Mock(); ctx, pg = page(b, mock, w, h, role=role_); ctx.route('**/globe.js', lambda r: r.abort())
            pg.add_init_script("window.__cls = 0; new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__cls += e.value }).observe({type: 'layout-shift', buffered: true})")
            cdp = ctx.new_cdp_session(pg); cdp.send('Network.enable'); cdp.send('Network.emulateNetworkConditions', {'offline': False, 'latency': 60, 'downloadThroughput': 700000, 'uploadThroughput': 300000})
            pg.goto(BASE + path); ready(pg); pg.wait_for_timeout(600); v = ev(pg, 'window.__cls')
            chk('/%s at %d px%s: nothing jumps while it loads (under 0.05; 0.1 is the limit of a good page)' % (path, w, '' if role_ else ', first visit'), v < 0.05, round(v, 3)); ctx.close()


SECS = {n[4:]: f for n, f in list(globals().items()) if re.fullmatch('sec_[A-Z]', n)}
ORDER = 'MOBPRNAKJEGCIQFDLH'   # the long ones first, so that no process waits for one of them at the end


def here(names):
    with sync_playwright() as p:
        for n in names:
            b = getattr(p, ENGINE).launch(headless=True, args=ARGS if ENGINE == 'chromium' else [])
            SECS[n](b)
            b.close()
    print('\n%d checks, %d passed, %d failed' % (ok + bad, ok, bad))
    for f in fails: print(' -', f)


def child(n):
    """One section in its own process: (its output, checks, failures). A section that breaks halfway counts as a failure."""
    t = time.time()
    p = subprocess.run([sys.executable, os.path.abspath(__file__), *sys.argv[1:]], env={**os.environ, 'ONLY': n}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    m = re.findall(r'^(\d+) checks, (\d+) passed, (\d+) failed$', p.stdout, re.M)
    c, f = (int(m[-1][0]), int(m[-1][2])) if m else (1, 1)
    print('%s  %3d checks%s  %ds' % (n, c, ', %d FAILED' % f if f else '', time.time() - t), flush=True)
    return p.stdout, c, f


if __name__ == '__main__':
    if os.environ.get('ONLY'):
        here(os.environ['ONLY'].split(',')); sys.exit(bool(bad))
    assert sorted(ORDER) == sorted(SECS), 'ORDER does not name every section'
    todo, res, lock = list(ORDER), {}, threading.Lock()

    def worker():
        while True:
            with lock:
                if not todo: return
                n = todo.pop(0)
            res[n] = child(n)
    ts = [threading.Thread(target=worker) for _ in range(int(os.environ.get('JOBS', '3')))]
    [t.start() for t in ts]; [t.join() for t in ts]
    first = [n for n in ORDER if res[n][2]]
    for n in first:
        print('\n--- %s, first try\n%s\n--- %s again, on its own' % (n, res[n][0][-3000:], n), flush=True)
        res[n] = child(n)
        if res[n][2]: print(res[n][0][-3000:])
    n, f = sum(r[1] for r in res.values()), sum(r[2] for r in res.values())
    print('\n%s: %d checks, %d passed, %d failed%s' % (ENGINE, n, n - f, f, ' (sections run twice: %s)' % ', '.join(first) if first else ''))
    sys.exit(bool(f))
