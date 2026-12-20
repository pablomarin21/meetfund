"""Site checks: every language and view, the investor-startup matching rules, both forms, sizes and themes.
The directory API is mocked, so nothing reaches production.

  python3 -m http.server 8772 --bind 127.0.0.1 --directory docs    # in another shell
  python3 scripts/site_checks.py                                    # local build
  python3 scripts/site_checks.py https://pablomarin21.github.io/raised/

Needs Playwright with Chromium. On the public site the globe can take about a second to appear after load."""
import sys, json, time, re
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
def startups0():
    return [
        {'id': 'sfin', 'name': 'ZZ Finlo', 'pitch': 'Treasury for small exporters.', 'sector': 'Fintech', 'stage': 'Seed', 'country': 'Spain', 'city': 'Madrid', 'target': 1500000, 'traction': '40 customers', 'calendar': 'https://calendly.com/zz/finlo', 'website': 'https://finlo.example', 'linkedin': '', 'email': 'zz1@prueba.example', 'about': 'Texto de prueba.', 'founder': 'Ana Prueba', 'role': 'CEO', 'created': NOW, 'updated': NOW},
        {'id': 'sai', 'name': 'ZZ Cortexa', 'pitch': 'Agents for claims handling.', 'sector': 'AI & data', 'stage': 'Series A', 'country': 'United States', 'city': 'Austin', 'target': 8000000, 'traction': '', 'calendar': 'https://calendly.com/zz/cortexa', 'website': '', 'linkedin': '', 'email': 'zz2@prueba.example', 'about': '', 'founder': 'Bo Test', 'role': 'CEO', 'created': NOW, 'updated': NOW},
        {'id': 'shea', 'name': 'ZZ Medra', 'pitch': 'Remote cardiac rehab.', 'sector': 'Health & medtech', 'stage': 'Pre-seed', 'country': 'Germany', 'city': 'Berlin', 'target': None, 'traction': '', 'calendar': 'https://calendly.com/zz/medra', 'website': '', 'linkedin': '', 'email': 'zz3@prueba.example', 'about': '', 'founder': 'Cy Test', 'role': 'CTO', 'created': NOW, 'updated': NOW},
    ]
def investors0():
    return [
        {'id': 'ia', 'name': 'ZZ Alba Ruiz', 'firm': 'ZZ Norte Capital', 'type': 'VC', 'sectors': ['Fintech'], 'stages': ['Seed'], 'regions': ['EU'], 'tmin': 500000, 'tmax': 2000000, 'thesis': 'European fintech at seed.', 'country': 'Spain', 'website': 'https://norte.example', 'linkedin': 'https://linkedin.com/in/zz-alba', 'calendar': '', 'email': '', 'created': NOW, 'updated': NOW},
        {'id': 'ib', 'name': 'ZZ Ben Large', 'firm': '', 'type': 'Family office', 'sectors': [], 'stages': [], 'regions': [], 'tmin': 5000000, 'tmax': None, 'thesis': '', 'country': '', 'website': '', 'linkedin': '', 'calendar': 'https://calendly.com/zz/ben', 'email': '', 'created': NOW, 'updated': NOW},
    ]

class Mock:
    def __init__(self): self.S = startups0(); self.I = investors0(); self.tok = {}; self.posts = []; self.n = 0; self.down = False
    def handle(self, route):
        rq = route.request
        if self.down: return route.abort()
        if rq.method == 'GET':
            return route.fulfill(status=200, content_type='application/json', headers={'access-control-allow-origin': '*'}, body=json.dumps({'updated': NOW, 'startups': self.S, 'investors': self.I}))
        if rq.method == 'OPTIONS':
            return route.fulfill(status=204, headers={'access-control-allow-origin': '*', 'access-control-allow-headers': '*'})
        b = json.loads(rq.post_data or '{}'); self.posts.append(b)
        inv = b.get('kind') == 'investor'; lst = self.I if inv else self.S; key = 'investor' if inv else 'startup'
        def out(code, o): return route.fulfill(status=code, content_type='application/json', headers={'access-control-allow-origin': '*'}, body=json.dumps(o))
        op = b.get('op')
        if op == 'create':
            self.n += 1; i = ('nv' if inv else 'ns') + str(self.n); tk = 'tok' + str(self.n); self.tok[i] = tk
            rec = {k: v for k, v in b.items() if k not in ('op', 'kind', 'hp', 'el', 'consent', 'lang')}
            for k in ('tmin', 'tmax', 'target'):
                if k in rec: rec[k] = int(rec[k]) if str(rec[k]).strip() else None
            rec.update({'id': i, 'created': NOW, 'updated': NOW}); lst.insert(0, rec)
            return out(201, {'id': i, 'token': tk})
        rec = next((x for x in lst if x['id'] == b.get('id')), None)
        if op == 'report': return out(200, {'ok': True})
        if not rec or self.tok.get(b.get('id')) != b.get('token'): return out(404, {'error': 'not_found'})
        if op == 'get': return out(200, {key: rec})
        if op == 'update':
            for k, v in b.items():
                if k in ('op', 'kind', 'hp', 'el', 'id', 'token', 'lang'): continue
                rec[k] = (int(v) if str(v).strip() else None) if k in ('tmin', 'tmax', 'target') else v
            return out(200, {'ok': True})
        if op == 'delete': lst.remove(rec); return out(200, {'ok': True})
        return out(400, {'error': 'invalid'})

ARGS = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']
def page(b, mock, w=1280, h=860, scheme='light'):
    mob = w < 500
    ctx = b.new_context(viewport={'width': w, 'height': h}, color_scheme=scheme, is_mobile=mob, has_touch=mob)
    ctx.route(API + '*', mock.handle)
    pg = ctx.new_page(); pg.errs = []
    pg.on('console', lambda m: pg.errs.append('console: ' + m.text[:200]) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: pg.errs.append('pageerror: ' + str(e)[:300]))
    pg.on('dialog', lambda d: d.accept())
    return ctx, pg
def go(pg, path):
    pg.goto(BASE + path, wait_until='domcontentloaded')
    pg.wait_for_function("() => !document.querySelector('#boot')", timeout=40000)
    pg.wait_for_timeout(1000*0.5)
def hash_(pg, h, wait=0.5):
    pg.evaluate("h => { location.hash = h }", h); pg.wait_for_timeout(1000*wait)
RAW = re.compile(r'^(mv|if|iv|door|mt|cta|info|ity|tk|nav|fm|st|err|reg|th|d|fig|g|end)\.[a-z0-9.]+$', re.I)
def rawkeys(pg):
    return pg.evaluate("""() => { const o = []; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      while (w.nextNode()) { const s = w.currentNode.nodeValue.trim(); if (s && s.length < 40 && !/\\s/.test(s)) o.push(s) } return o }""")
overflow = lambda pg: pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
count = lambda pg, sel: pg.evaluate("s => document.querySelectorAll(s).length", sel)
txt = lambda pg, sel: pg.evaluate("s => (document.querySelector(s) || {}).innerText || ''", sel)
def badge(pg, i):  # the number next to the i-th results heading, or None
    return pg.evaluate("i => { const h = document.querySelectorAll('#mres .msec h3')[i]; const s = h && h.querySelector('span'); return s ? s.textContent.trim() : null }", i)

with sync_playwright() as p:
    b = p.chromium.launch(headless=True, args=ARGS)

    # ---- A. every language: home, the two doors, every view, no untranslated key
    print('A. languages')
    for L in LANGS:
        mock = Mock(); ctx, pg = page(b, mock); go(pg, L)
        n = L or 'en/'
        chk(n + ' h1', len(txt(pg, 'h1')) > 20)
        chk(n + ' h1 two parts', count(pg, 'h1 em') == 1 and len(txt(pg, 'h1 em')) > 10)
        chk(n + ' nav has match link', count(pg, 'nav .links a[href="#match"]') == 1 and len(txt(pg, 'nav .links a[href="#match"]')) > 3)
        chk(n + ' hero CTAs', count(pg, '.hero a[href="#match-inv"], header a[href="#match-inv"], [data-v="home"] a[href="#match-inv"]') >= 1 and count(pg, '[data-v="home"] a[href="#match-st"]') >= 1)
        chk(n + ' two doors', count(pg, '#meet .door') == 2 and len(txt(pg, '#meet')) > 200)
        chk(n + ' door counts', '3' in txt(pg, '#dn-i') and '2' in txt(pg, '#dn-s'), txt(pg, '#dn-i') + ' | ' + txt(pg, '#dn-s'))
        chk(n + ' globe canvas', count(pg, '#gl canvas') >= 1)
        chk(n + ' hero figures', count(pg, '#hstats dd') == 3)
        chk(n + ' startups band shown when there are listings', pg.evaluate("() => !document.querySelector('#raise-band').hidden"))
        chk(n + ' no feature-card leftovers', count(pg, '#fc1,#fc2,#fc3,.fc') == 0)
        chk(n + ' home overflow', overflow(pg) == 0, overflow(pg))
        for v in ['match', 'rounds', 'raising', 'investors', 'companies', 'funds', 'method']:
            hash_(pg, v, 0.45)
            on = pg.evaluate("() => { const s = document.querySelector('[data-v].on'); return s ? [s.dataset.v, s.innerText.length] : ['', 0] }")
            chk(n + ' view ' + v, on[0] == v and on[1] > 150, on)
            cur = pg.evaluate("() => { const a = document.querySelector('nav .links a[aria-current=page]'); return a ? a.getAttribute('href') : '' }")
            chk(n + ' nav current ' + v, cur == '#' + ('match' if v == 'raising' else v), cur)
        for role in ['inv', 'st']:
            hash_(pg, 'match-' + role, 0.5)
            raw = [s for s in rawkeys(pg) if RAW.match(s)]
            chk(n + ' match ' + role + ' no raw keys', not raw, raw[:5])
            chk(n + ' match ' + role + ' pressed', pg.evaluate("r => document.querySelector('[data-role=\"'+r+'\"]').getAttribute('aria-pressed')", role) == 'true')
        hash_(pg, 'ilist', 0.6)
        raw = [s for s in rawkeys(pg) if RAW.match(s)]
        chk(n + ' investor form no raw keys', not raw and count(pg, '#iform') == 1, raw[:5])
        chk(n + ' investor form chips', count(pg, '#iform [data-cg="sectors"]') >= 15 and count(pg, '#iform [data-cg="stages"]') == 6 and count(pg, '#iform [data-cg="regions"]') == 7)
        pg.keyboard.press('Escape'); pg.wait_for_timeout(1000*0.3)
        hash_(pg, 'iv-ia', 0.5)
        raw = [s for s in rawkeys(pg) if RAW.match(s)]
        chk(n + ' investor profile', 'ZZ Alba Ruiz' in txt(pg, '#dlg-c') and not raw, raw[:5])
        pg.keyboard.press('Escape'); pg.wait_for_timeout(1000*0.2)
        chk(n + ' no page errors', not pg.errs, pg.errs[:4])
        ctx.close()

    # ---- B. investor side: the matching rules
    print('B. investor matching')
    mock = Mock(); ctx, pg = page(b, mock); go(pg, 'es/#match-inv')
    names = lambda: pg.evaluate("() => [...document.querySelectorAll('#mres .msec:first-of-type .scard b')].map(x => x.textContent)")
    first = lambda: pg.evaluate("() => { const s = document.querySelector('#mres .msec'); return [...s.querySelectorAll('.scard .sc-h b')].map(x => x.textContent) }")
    tg = lambda g, v: pg.click('#mcrit .tg[data-cg="%s"][data-val="%s"]' % (g, v))
    chk('no criteria: all 3 startups', sorted(first()) == ['ZZ Cortexa', 'ZZ Finlo', 'ZZ Medra'], first())
    chk('no criteria: badge 3', badge(pg, 0) == '3', badge(pg, 0))
    r_all = int(re.sub(r'\D', '', badge(pg, 1) or '0'))
    chk('no criteria: rounds listed', r_all > 500 and count(pg, '#mres .msec:nth-of-type(2) .row') == 8, r_all)
    chk('no criteria: no reason chips', count(pg, '#mres .chip.y') == 0)
    tg('sectors', 'Fintech'); pg.wait_for_timeout(1000*0.2)
    chk('sector Fintech: only Finlo', first() == ['ZZ Finlo'], first())
    chk('sector Fintech: reason chip', 'Fintech' in pg.evaluate("() => [...document.querySelectorAll('#mres .scard .chip.y')].map(x => x.textContent).join('|')"))
    r_fin = int(re.sub(r'\D', '', badge(pg, 1) or '0'))
    chk('sector Fintech: fewer rounds', 0 < r_fin < r_all, r_fin)
    chk('sector Fintech: rounds are fintech', pg.evaluate("() => [...document.querySelectorAll('#mres .msec:nth-of-type(2) .row')].every(r => /Fintech/.test(r.innerText))"))
    chk('simple criteria: open-in-rounds button', count(pg, '[data-mopen]') == 1)
    pg.select_option('#m-tmin', '5000000'); pg.wait_for_timeout(1000*0.2)
    chk('ticket 5 M: Finlo (1.5 M) out', first() == [], first())
    chk('ticket 5 M: empty state with CTA', count(pg, '#mres .msec:first-of-type .empty a[href="#ilist"]') == 1)
    r_fin5 = int(re.sub(r'\D', '', badge(pg, 1) or '0'))
    chk('ticket 5 M: fewer rounds still', r_fin5 < r_fin, (r_fin5, r_fin))
    tg('sectors', 'Fintech'); pg.wait_for_timeout(1000*0.2)
    chk('ticket 5 M, any sector: Cortexa (8 M) and Medra (target unknown)', sorted(first()) == ['ZZ Cortexa', 'ZZ Medra'], first())
    tg('regions', 'EU'); pg.wait_for_timeout(1000*0.2)
    chk('region Europe: Medra only', first() == ['ZZ Medra'], first())
    tg('stages', 'Series A'); pg.wait_for_timeout(1000*0.2)
    chk('stage Series A + Europe: none', first() == [], first())
    chk('stage set: no open-in-rounds button', count(pg, '[data-mopen]') == 0)
    tg('regions', 'EU'); tg('regions', 'NA'); pg.wait_for_timeout(1000*0.2)
    chk('Series A + North America + 5 M: Cortexa', first() == ['ZZ Cortexa'], first())
    chk('reasons name stage, region and ticket', count(pg, '#mres .scard .chip.y') == 3, count(pg, '#mres .scard .chip.y'))
    st = pg.evaluate("() => JSON.parse(localStorage.getItem('raised-thesis'))")
    chk('criteria saved in the browser', st == {'sectors': [], 'stages': ['Series A'], 'regions': ['NA'], 'tmin': 5000000}, st)
    pg.reload(); pg.wait_for_function("() => !document.querySelector('#boot')"); pg.wait_for_timeout(1000*0.8)
    chk('criteria survive a reload', first() == ['ZZ Cortexa'] and pg.evaluate("() => document.querySelector('#mcrit .tg[data-val=\"NA\"]').getAttribute('aria-pressed')") == 'true', first())
    pg.click('[data-mclear]'); pg.wait_for_timeout(1000*0.2)
    chk('clear: all 3 again', len(first()) == 3 and pg.evaluate("() => document.querySelector('#m-tmin').value") == '')
    tg('sectors', 'Fintech'); tg('regions', 'EU'); pg.select_option('#m-tmin', '1000000'); pg.wait_for_timeout(1000*0.2)
    pg.click('[data-mopen]'); pg.wait_for_timeout(1000*0.6)
    chk('open in rounds: filters carried', pg.evaluate("() => [location.hash, document.querySelector('#f-se').value, document.querySelector('#f-re').value, document.querySelector('#f-min').value]") == ['#rounds', 'Fintech', 'EU', '1000000'], pg.evaluate("() => [location.hash, document.querySelector('#f-se').value, document.querySelector('#f-re').value, document.querySelector('#f-min').value]"))
    hash_(pg, 'match-inv')
    pg.click('#mres .scard .sc-h'); pg.wait_for_timeout(1000*0.5)
    chk('startup card opens its profile', pg.evaluate("() => document.querySelector('#dlg').open") and 'ZZ Finlo' in txt(pg, '#dlg-c'))
    pg.keyboard.press('Escape'); pg.wait_for_timeout(1000*0.3)
    chk('B no page errors', not pg.errs, pg.errs[:4]); ctx.close()

    # ---- C. startup side
    print('C. startup matching')
    mock = Mock(); ctx, pg = page(b, mock); go(pg, 'es/#match-st')
    reg = lambda: pg.evaluate("() => [...document.querySelector('#mres .msec').querySelectorAll('.icard .sc-h b')].map(x => x.textContent)")
    chk('nothing chosen: asks for sector and stage', count(pg, '#mres .msec:first-of-type .empty') == 1 and badge(pg, 0) is None)
    chk('nothing chosen: all registered investors listed', 'ZZ Alba Ruiz' in txt(pg, '#mres') and 'ZZ Ben Large' in txt(pg, '#mres'))
    pg.select_option('#m-se', 'Fintech'); pg.select_option('#m-st', 'Seed'); pg.select_option('#m-co', 'Spain'); pg.fill('#m-tg', '1500000'); pg.wait_for_timeout(1000*0.3)
    chk('Fintech seed Spain 1.5 M: Alba fits, Ben (min 5 M) does not', reg() == ['ZZ Alba Ruiz'], reg())
    chk('reasons shown on the investor card', count(pg, '#mres .msec:first-of-type .icard .chip.y') == 4, count(pg, '#mres .msec:first-of-type .icard .chip.y'))
    chk('ticket chip on investor card', 'Ticket' in txt(pg, '#mres .icard .sc-k'))
    pg.fill('#m-tg', '6000000'); pg.wait_for_timeout(1000*0.3)
    chk('6 M: both fit', sorted(reg()) == ['ZZ Alba Ruiz', 'ZZ Ben Large'], reg())
    pg.fill('#m-tg', ''); pg.wait_for_timeout(1000*0.3)
    chk('target unknown: both fit', len(reg()) == 2, reg())
    pg.select_option('#m-st', 'Series B'); pg.wait_for_timeout(1000*0.3)
    chk('Series B: Alba (seed only) out', reg() == ['ZZ Ben Large'], reg())
    pg.select_option('#m-st', 'Seed'); pg.select_option('#m-co', 'United States'); pg.wait_for_timeout(1000*0.3)
    chk('United States: Alba (Europe only) out', reg() == ['ZZ Ben Large'], reg())
    act = pg.evaluate("() => { const s = document.querySelectorAll('#mres .msec')[1]; return [s.querySelectorAll('.row[data-i]').length, s.querySelector('h3 span').textContent] }")
    chk('active investors from the rounds database', act[0] > 3 and int(re.sub(r'\D', '', act[1])) >= act[0], act)
    pg.click('#mres .row[data-i]'); pg.wait_for_timeout(1000*0.6)
    chk('active investor opens its page with rounds', pg.evaluate("() => document.querySelector('#dlg').open && /^#i-/.test(location.hash)") and count(pg, '#dlg-c .row') >= 1)
    pg.keyboard.press('Escape'); pg.wait_for_timeout(1000*0.3)
    pt = pg.evaluate("() => JSON.parse(localStorage.getItem('raised-pitch'))")
    chk('pitch saved in the browser', pt == {'sector': 'Fintech', 'stage': 'Seed', 'country': 'United States', 'target': 0}, pt)
    pg.click('#mres .icard [data-iv]'); pg.wait_for_timeout(1000*0.5)
    chk('investor card opens the profile', pg.evaluate("() => location.hash").startswith('#iv-') and count(pg, '#dlg-c .kv div') == 6)
    chk('profile has a contact button', count(pg, '#dlg-c .sc-a a.btn, #dlg-c .sc-a button.btn') >= 1)
    chk('profile has a report link', count(pg, '#dlg-c [data-report][data-rk="investor"]') == 1)
    pg.click('#dlg-c [data-report]'); pg.wait_for_timeout(1000*0.4)
    chk('report goes to the investor endpoint', any(x.get('op') == 'report' and x.get('kind') == 'investor' for x in mock.posts), mock.posts[-1:] )
    pg.keyboard.press('Escape'); pg.wait_for_timeout(1000*0.3)
    chk('C no page errors', not pg.errs, pg.errs[:4]); ctx.close()

    # ---- D. investor form: validation, create, edit, delete
    print('D. investor form')
    mock = Mock(); ctx, pg = page(b, mock); go(pg, 'es/#match-inv')
    pg.click('#mcrit .tg[data-val="Fintech"]'); pg.click('#mcrit .tg[data-val="EU"]'); pg.select_option('#m-tmin', '250000'); pg.wait_for_timeout(1000*0.2)
    pg.click('#mcrit a[href="#ilist"]'); pg.wait_for_timeout(1000*0.6)
    chk('form opens', count(pg, '#iform') == 1)
    chk('form prefilled from criteria', pg.evaluate("() => [document.querySelector('#iform .tg[data-val=\"Fintech\"]').getAttribute('aria-pressed'), document.querySelector('#iform .tg[data-val=\"EU\"]').getAttribute('aria-pressed'), document.querySelector('#iv-tmin').value]") == ['true', 'true', '250000'])
    sub = lambda: (pg.click('#iform button[type=submit]'), pg.wait_for_timeout(1000*0.35))
    msg = lambda: txt(pg, '#fmsg')
    errk = lambda: pg.evaluate("() => [...document.querySelectorAll('#iform .fld.err')].map(f => f.dataset.k)")
    sub(); chk('empty: name required', errk() == ['name'] and len(msg()) > 5, (errk(), msg()))
    pg.fill('#iv-name', 'ZZ Prueba interna'); sub(); chk('no type: type required', errk() == ['type'], errk())
    pg.select_option('#iv-type', 'Angel'); pg.fill('#iv-tmax', '100000'); sub(); chk('min above max: flagged', errk() == ['tmax'], errk())
    pg.fill('#iv-tmax', '900000'); sub(); chk('no contact: asks for one', sorted(errk()) == ['calendar', 'email', 'linkedin'] and 'contacto' in msg(), (errk(), msg()))
    pg.fill('#iv-email', 'no-es-un-correo'); sub(); chk('bad email flagged', errk() == ['email'], errk())
    pg.fill('#iv-email', 'zz@prueba.example'); pg.fill('#iv-website', 'ht tp://x'); sub(); chk('bad website flagged', errk() == ['website'], errk())
    pg.fill('#iv-website', ''); sub(); chk('no consent: asked', 'casilla' in msg() and not any(x.get('op') == 'create' for x in mock.posts), msg())
    pg.fill('#iv-firm', 'ZZ Fondo de prueba'); pg.fill('#iv-thesis', 'Solo una prueba interna.'); pg.click('#iform .tg[data-val="Seed"]')
    pg.check('#iform input[name=consent]'); pg.wait_for_timeout(1000*4.2); sub(); pg.wait_for_timeout(1000*0.8)
    cr = next((x for x in mock.posts if x.get('op') == 'create'), {})
    chk('create sent as investor', cr.get('kind') == 'investor' and cr.get('name') == 'ZZ Prueba interna' and cr.get('type') == 'Angel', cr)
    chk('create carries the thesis', cr.get('sectors') == ['Fintech'] and cr.get('stages') == ['Seed'] and cr.get('regions') == ['EU'] and str(cr.get('tmin')) == '250000' and str(cr.get('tmax')) == '900000', cr)
    chk('create carries consent, timing, empty honeypot', cr.get('consent') is True and cr.get('el', 0) >= 4000 and cr.get('hp') == '', {k: cr.get(k) for k in ('consent', 'el', 'hp')})
    chk('success: private link shown', '#iedit-nv1.tok1' in pg.evaluate("() => (document.querySelector('#plink') || {}).value || ''"))
    chk('success: saved in this browser', pg.evaluate("() => JSON.parse(localStorage.getItem('raised-imine') || '{}')") == {'nv1': 'tok1'})
    pg.click('#dlg-c a[href="#match-inv"]'); pg.wait_for_timeout(1000*0.7)
    chk('after publishing: own profile bar', count(pg, '#mres .mine') == 1 and 'ZZ Prueba interna' in txt(pg, '#mres .mine'))
    chk('after publishing: sidebar offers edit, not save', count(pg, '#mcrit a[href^="#iedit-nv1"]') == 1 and count(pg, '#mcrit a[href="#ilist"]') == 0)
    hash_(pg, 'home', 0.6)
    chk('home door count includes the new investor', '3' in txt(pg, '#dn-s'), txt(pg, '#dn-s'))
    hash_(pg, 'iv-nv1', 0.5)
    d = txt(pg, '#dlg-c')
    chk('profile shows the data', all(s in d for s in ['ZZ Prueba interna', 'ZZ Fondo de prueba', 'Fintech', 'Europa', 'Solo una prueba interna.']), d[:300])
    chk('profile: ticket range', '250' in d and '900' in d)
    chk('profile: email is not in the page source in clear', 'zz@prueba.example' not in pg.evaluate("() => document.querySelector('#dlg-c').innerHTML"))
    chk('profile: owner sees edit', count(pg, '#dlg-c a[href^="#iedit-nv1"]') == 1)
    pg.click('#dlg-c a[href^="#iedit-nv1"]'); pg.wait_for_timeout(1000*0.7)
    chk('edit form prefilled', pg.evaluate("() => [document.querySelector('#iv-name').value, document.querySelector('#iv-type').value, document.querySelector('#iv-tmin').value, document.querySelector('#iform .tg[data-val=\"Seed\"]').getAttribute('aria-pressed')]") == ['ZZ Prueba interna', 'Angel', '250000', 'true'])
    chk('edit form has no consent box and has delete', count(pg, '#iform input[name=consent]') == 0 and count(pg, '#fdel') == 1)
    pg.fill('#iv-tmin', '400000'); pg.click('#iform .tg[data-val="Fintech"]'); sub(); pg.wait_for_timeout(1000*0.5)
    up = next((x for x in reversed(mock.posts) if x.get('op') == 'update'), {})
    chk('update sent', up.get('kind') == 'investor' and str(up.get('tmin')) == '400000' and up.get('sectors') == [] and up.get('token') == 'tok1', up)
    chk('update kept in mock', mock.I[0]['tmin'] == 400000 and mock.I[0]['sectors'] == [])
    pg.click('#fdel'); pg.wait_for_timeout(1000*0.9)
    chk('delete sent and removed', any(x.get('op') == 'delete' and x.get('kind') == 'investor' for x in mock.posts) and all(x['id'] != 'nv1' for x in mock.I))
    chk('after delete: browser forgets it', pg.evaluate("() => localStorage.getItem('raised-imine')") in ('{}', None) and not pg.evaluate("() => document.querySelector('#dlg').open"))
    chk('after delete: save CTA is back', count(pg, '#mcrit a[href="#ilist"]') == 1 and count(pg, '#mres .mine') == 0)
    hash_(pg, 'iedit-ia.wrongtoken', 0.7)
    chk('wrong private link: not found message', count(pg, '#iform') == 0 and len(txt(pg, '#dlg-c .db')) > 10)
    pg.keyboard.press('Escape'); pg.wait_for_timeout(1000*0.3)
    chk('D no page errors', not pg.errs, pg.errs[:4]); ctx.close()

    # ---- E. startup form still works and leads to the investors that fit
    print('E. startup form')
    mock = Mock(); ctx, pg = page(b, mock); go(pg, 'es/#list')
    chk('startup form opens', count(pg, '#sform, #dlg-c form.frm') >= 1)
    fid = pg.evaluate("() => document.querySelector('#dlg-c form').id")
    fields = pg.evaluate("() => [...document.querySelectorAll('#dlg-c form [name]')].map(e => [e.name, e.tagName, e.type, e.required])")
    vals = {'name': 'ZZ Prueba interna', 'pitch': 'Solo una prueba interna del formulario.', 'founder': 'ZZ Persona', 'role': 'CEO', 'city': 'Madrid', 'target': '1500000', 'calendar': 'https://calendly.com/zz/prueba', 'website': 'https://prueba.example', 'email': 'zz@prueba.example', 'traction': '', 'linkedin': '', 'about': 'Texto de prueba interna.', 'raised': '', 'team': '3', 'founded': '2025'}
    for nme, tag, typ, req in fields:
        sel = '#dlg-c form [name="%s"]' % nme
        if nme in ('hp',): continue
        if tag == 'SELECT':
            pg.select_option(sel, {'sector': 'Fintech', 'stage': 'Seed', 'country': 'Spain'}.get(nme) or pg.evaluate("s => document.querySelector(s).options[1].value", sel))
        elif typ == 'checkbox': pg.check(sel)
        elif nme in vals: pg.fill(sel, vals[nme])
        elif req: pg.fill(sel, '2' if typ == 'number' else 'ZZ prueba')
    pg.wait_for_timeout(1000*4.2); pg.click('#dlg-c form button[type=submit]'); pg.wait_for_timeout(1000*0.9)
    cr = next((x for x in mock.posts if x.get('op') == 'create'), None)
    chk('startup create sent (no kind)', bool(cr) and 'kind' not in cr and cr.get('sector') == 'Fintech', txt(pg, '#fmsg') if not cr else '')
    chk('success offers the investors that fit', count(pg, '#dlg-c a[href="#match-st"]') == 1)
    if count(pg, '#dlg-c a[href="#match-st"]'):
        pg.click('#dlg-c a[href="#match-st"]'); pg.wait_for_timeout(1000*0.7)
        chk('lands on the startup side with its data', pg.evaluate("() => [document.querySelector('[data-role=st]').getAttribute('aria-pressed'), document.querySelector('#m-se').value, document.querySelector('#m-st').value, document.querySelector('#m-co').value, document.querySelector('#m-tg').value]") == ['true', 'Fintech', 'Seed', 'Spain', '1500000'], pg.evaluate("() => [document.querySelector('#m-se').value, document.querySelector('#m-st').value, document.querySelector('#m-co').value, document.querySelector('#m-tg').value]"))
        chk('and sees the investor that fits', 'ZZ Alba Ruiz' in txt(pg, '#mres .msec'))
        chk('own listing bar', count(pg, '#mres .mine') == 1)
    hash_(pg, 'raising', 0.5)
    chk('raising view lists startups and links to investors', count(pg, '#s-list .scard') == 4 and count(pg, '[data-v="raising"] a[href="#match-st"]') >= 1, count(pg, '#s-list .scard'))
    chk('E no page errors', not pg.errs, pg.errs[:4]); ctx.close()

    # ---- F. empty directory and API down
    print('F. empty and offline')
    mock = Mock(); mock.S = []; mock.I = []; ctx, pg = page(b, mock); go(pg, 'es/')
    chk('empty: no invented counts', 'primeros' in txt(pg, '#dn-i') and not re.search(r'registrad\w+:\s*\d', txt(pg, '#dn-s')), txt(pg, '#dn-i') + ' | ' + txt(pg, '#dn-s'))
    chk('empty: startups band hidden on home', pg.evaluate("() => document.querySelector('#raise-band').hidden"))
    hash_(pg, 'match-inv', 0.6)
    chk('empty: investor side explains and offers to save', count(pg, '#mres .msec:first-of-type .empty a[href="#ilist"]') == 1 and badge(pg, 0) == '0')
    chk('empty: rounds still listed', count(pg, '#mres .msec:nth-of-type(2) .row') == 8)
    hash_(pg, 'match-st', 0.5)
    pg.select_option('#m-se', 'Fintech'); pg.select_option('#m-st', 'Seed'); pg.wait_for_timeout(1000*0.3)
    chk('empty: startup side offers to publish, still shows active investors', count(pg, '#mres .msec:first-of-type .empty a[href="#list"]') == 1 and count(pg, '#mres .row[data-i]') > 3)
    chk('F empty no page errors', not pg.errs, pg.errs[:4]); ctx.close()
    mock = Mock(); mock.down = True; ctx, pg = page(b, mock); go(pg, 'es/#match-inv')
    chk('offline: says so, rounds still work', len(txt(pg, '#mres .msec:first-of-type')) > 30 and badge(pg, 0) is None and count(pg, '#mres .msec:nth-of-type(2) .row') == 8, txt(pg, '#mres .msec:first-of-type')[:120])
    hash_(pg, 'home', 0.5)
    chk('offline: home still renders', len(txt(pg, 'h1')) > 20 and count(pg, '#gl canvas') >= 1)
    chk('F offline no page errors', not pg.errs, pg.errs[:4]); ctx.close()

    # ---- G. the rest of the site still works
    print('G. rest of the site')
    mock = Mock(); ctx, pg = page(b, mock, 1440, 900); go(pg, 'es/')
    pg.wait_for_timeout(1000*2.5)
    chk('globe: tour card filled', len(txt(pg, '#tour-c')) > 2 and len(txt(pg, '#tour-a')) > 2)
    chk('globe: ranking has 8 rows', count(pg, '#grank li, #grank .rank, #grank > *') >= 8)
    chk('ticker filled', count(pg, '#tick span') > 5)
    chk('figures band', count(pg, '#figs .fig') == 4)
    pg.evaluate("() => document.querySelector('#market').scrollIntoView()"); pg.wait_for_timeout(1000*1.2)
    chk('3D market: towers drawn', pg.evaluate("() => document.querySelector('#sk-scene .sk-sway').children.length") > 10)
    chk('3D market: top list', count(pg, '#sk-top > *') >= 5)
    chk('treemap drawn', count(pg, '#tm > *') > 5)
    chk('bars drawn', count(pg, '#b-co .bar') > 3 and count(pg, '#b-se .bar') > 3 and count(pg, '#b-st .bar') > 3)
    chk('how band: sources', count(pg, '#srcs > *') >= 8)
    hash_(pg, 'rounds', 0.6)
    n0 = count(pg, '#f-list .row')
    chk('rounds list', n0 >= 20, n0)
    pg.select_option('#f-se', 'Fintech'); pg.wait_for_timeout(1000*0.4)
    chk('rounds filter by sector', pg.evaluate("() => [...document.querySelectorAll('#f-list .row')].slice(0, 10).every(r => /Fintech/.test(r.innerText))"))
    pg.click('#f-list .row'); pg.wait_for_timeout(1000*0.6)
    chk('round dialog with source link', pg.evaluate("() => document.querySelector('#dlg').open") and count(pg, '#dlg-c .src a') >= 1)
    pg.keyboard.press('Escape'); pg.wait_for_timeout(1000*0.3)
    hash_(pg, 'investors', 0.6)
    chk('investors table', count(pg, '#itab tr, #itab .row') > 10)
    hash_(pg, 'companies', 0.5); chk('companies list', count(pg, '#clist > *') > 10)
    hash_(pg, 'funds', 0.5); chk('funds list', count(pg, '#flist > *') >= 1)
    hash_(pg, 'method', 0.5); chk('method text', len(txt(pg, '#method-body')) > 400)
    pg.select_option('#lang', 'en'); pg.wait_for_function("() => !document.querySelector('#boot')"); pg.wait_for_timeout(1000*0.8)
    chk('language switch keeps the view', pg.evaluate("() => document.documentElement.lang") == 'en' and pg.evaluate("() => location.hash") == '#method', pg.evaluate("() => [document.documentElement.lang, location.pathname, location.hash]"))
    chk('G no page errors', not pg.errs, pg.errs[:4]); ctx.close()

    # ---- H. sizes and themes
    print('H. sizes and themes')
    for w, h in [(390, 844), (820, 1100), (1440, 900)]:
        for scheme in ['light', 'dark']:
            mock = Mock(); ctx, pg = page(b, mock, w, h, scheme); go(pg, 'es/')
            tag = '%d %s' % (w, scheme)
            chk(tag + ' home overflow', overflow(pg) == 0, overflow(pg))
            for v in ['match-inv', 'match-st', 'rounds', 'raising']:
                hash_(pg, v, 0.5); chk(tag + ' ' + v + ' overflow', overflow(pg) == 0, overflow(pg))
            hash_(pg, 'match-inv', 0.4)
            jv = pg.evaluate("() => { const b = document.querySelector('.mjump'); return b ? getComputedStyle(b).display : 'none' }")
            chk(tag + ' jump button only when stacked', (jv != 'none') == (w <= 900), jv)
            if w == 390:
                y0 = pg.evaluate("() => scrollY"); pg.click('.mjump'); pg.wait_for_timeout(1000*1.0)
                chk(tag + ' jump scrolls to results', pg.evaluate("() => scrollY") > y0 + 300 and pg.evaluate("() => document.querySelector('#mres').getBoundingClientRect().top") < 200)
            hash_(pg, 'ilist', 0.6)
            chk(tag + ' investor form fits', pg.evaluate("() => { const d = document.querySelector('#dlg'); return d.open && d.scrollWidth <= d.clientWidth + 1 }"))
            con = pg.evaluate("""() => { const lum = c => { const m = c.match(/[\\d.]+/g).map(Number).slice(0,3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4) }); return .2126 * m[0] + .7152 * m[1] + .0722 * m[2] };
              const b = document.querySelector('#iform .tg'), s = getComputedStyle(b), a = lum(s.color), c = lum(s.backgroundColor); return (Math.max(a, c) + .05) / (Math.min(a, c) + .05) }""")
            chk(tag + ' chip contrast', con >= 4.5, round(con, 2))
            chk(tag + ' no page errors', not pg.errs, pg.errs[:4]); ctx.close()
    b.close()

print('\n%d checks, %d passed, %d failed' % (ok + bad, ok, bad))
for f in fails: print(' -', f)
