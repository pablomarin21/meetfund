"""One real create, match and delete on the public site, against the real directory API.
Publishes an investor profile and a startup labelled "ZZ Prueba interna", checks each side finds the other,
deletes both and confirms the directory is left as it was. The API allows 3 listings a day per connection.

  python3 scripts/live_flow.py"""
import json, re, urllib.request
from playwright.sync_api import sync_playwright
B = 'https://pablomarin21.github.io/raised/es/'
API = 'https://enzbrjqdxurrwdpoezxr.supabase.co/functions/v1/raised-startups'
def directory():
    rq = urllib.request.Request(API, headers={'User-Agent': 'site-check'})
    j = json.loads(urllib.request.urlopen(rq, timeout=30).read()); return j.get('startups', []), j.get('investors', [])
def post(body):
    rq = urllib.request.Request(API, data=json.dumps(body).encode(), headers={'Content-Type': 'text/plain;charset=UTF-8', 'User-Agent': 'site-check'}, method='POST')
    try: return urllib.request.urlopen(rq, timeout=30).status
    except Exception as e: return str(e)
s0, i0 = directory(); print('before: startups', len(s0), 'investors', len(i0))
res = []; ok = lambda n, c, x='': (res.append((n, bool(c))), print(('  ok   ' if c else '  FAIL ') + n, '' if c else str(x)[:300]))
inv = st = None
with sync_playwright() as p:
    b = p.chromium.launch(headless=True, args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
    ctx = b.new_context(viewport={'width': 1280, 'height': 900}); pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)[:200])); pg.on('dialog', lambda d: d.accept())
    T = lambda s: pg.evaluate("s => (document.querySelector(s) || {}).innerText || ''", s)
    try:
        pg.goto(B + '#match-inv', wait_until='domcontentloaded'); pg.wait_for_function("() => !document.querySelector('#boot')", timeout=40000); pg.wait_for_selector('#mcrit .tg')
        for v in ['Fintech', 'Seed', 'EU']: pg.click('#mcrit .tg[data-val="%s"]' % v)
        pg.select_option('#m-tmin', '250000'); pg.click('#mcrit a[href="#ilist"]'); pg.wait_for_selector('#iform')
        pg.fill('#iv-name', 'ZZ Prueba interna'); pg.fill('#iv-firm', 'ZZ Fondo de prueba'); pg.select_option('#iv-type', 'Angel'); pg.fill('#iv-tmax', '2000000')
        pg.fill('#iv-thesis', 'Prueba interna del formulario; se borra enseguida.'); pg.fill('#iv-email', 'zz-prueba@example.com')
        pg.check('#iform input[name=consent]'); pg.wait_for_timeout(4300); pg.click('#iform button[type=submit]')
        try: pg.wait_for_selector('#plink', timeout=20000)
        except Exception: pass
        link = pg.evaluate("() => (document.querySelector('#plink') || {}).value || ''"); m = re.search(r'#iedit-([a-z0-9]+)\.([A-Za-z0-9_-]+)$', link)
        ok('investor profile published from the form', bool(m), T('#fmsg'))
        if m: inv = (m.group(1), m.group(2))
        s1, i1 = directory()
        mine = next((x for x in i1 if inv and x['id'] == inv[0]), None)
        ok('investor is in the public directory with its criteria', mine and mine['sectors'] == ['Fintech'] and mine['stages'] == ['Seed'] and mine['regions'] == ['EU'] and mine['tmin'] == 250000 and mine['tmax'] == 2000000, mine)
        # the startup
        pg.evaluate("() => { location.hash = 'list' }"); pg.wait_for_selector('#dlg-c form [name=name]')
        vals = {'name': 'ZZ Prueba interna', 'pitch': 'Prueba interna del formulario; se borra enseguida.', 'founder': 'ZZ Persona de prueba', 'role': 'CEO', 'city': 'Madrid', 'target': '1500000', 'calendar': 'https://calendly.com/zz-prueba-interna/30min', 'website': 'https://example.com', 'email': 'zz-prueba@example.com', 'about': 'Texto de prueba interna del formulario; se borra enseguida.', 'team': '3', 'founded': '2025'}
        for nme, tag, typ, req in pg.evaluate("() => [...document.querySelectorAll('#dlg-c form [name]')].map(e => [e.name, e.tagName, e.type, e.required])"):
            sel = '#dlg-c form [name="%s"]' % nme
            if nme == 'hp': continue
            if tag == 'SELECT': pg.select_option(sel, {'sector': 'Fintech', 'stage': 'Seed', 'country': 'Spain'}.get(nme) or pg.evaluate("s => document.querySelector(s).options[1].value", sel))
            elif typ == 'checkbox': pg.check(sel)
            elif nme in vals: pg.fill(sel, vals[nme])
            elif req: pg.fill(sel, '2' if typ == 'number' else 'ZZ prueba')
        pg.wait_for_timeout(4300); pg.click('#dlg-c form button[type=submit]')
        try: pg.wait_for_selector('#plink', timeout=20000)
        except Exception: pass
        link = pg.evaluate("() => (document.querySelector('#plink') || {}).value || ''"); m = re.search(r'#edit-([a-z0-9]+)\.([A-Za-z0-9_-]+)$', link)
        ok('startup published from the form', bool(m), T('#fmsg'))
        if m:
            st = (m.group(1), m.group(2))
            pg.click('#dlg-c a[href="#match-st"]'); pg.wait_for_selector('#mres .msec'); pg.wait_for_timeout(800)
            first = T('#mres .msec')
            ok('founder side: the test investor is listed as a fit', 'ZZ Prueba interna' in first and 'ZZ Fondo de prueba' in first, first[:300])
            ok('founder side: reasons shown (sector, stage, region, ticket)', pg.evaluate("() => document.querySelectorAll('#mres .msec:first-of-type .icard .chip.y').length") == 4, pg.evaluate("() => [...document.querySelectorAll('#mres .msec:first-of-type .icard .chip.y')].map(x => x.textContent)"))
            pg.click('[data-role="inv"]'); pg.wait_for_timeout(900)
            first = T('#mres .msec')
            ok('investor side: the test startup is listed as a fit', 'ZZ Prueba interna' in first and '1,5' in first, first[:300])
            ok('investor side: reasons shown', pg.evaluate("() => document.querySelectorAll('#mres .msec:first-of-type .scard .chip.y').length") == 4)
            pg.select_option('#m-tmin', '2500000'); pg.wait_for_timeout(500)
            ok('investor side: raising the minimum ticket above the round removes it', 'ZZ Prueba interna' not in pg.evaluate("() => [...document.querySelectorAll('#mres .msec:first-of-type .scard .sc-h b')].map(x => x.textContent).join('|')"))
            pg.evaluate("h => { location.hash = h }", 'edit-%s.%s' % st); pg.wait_for_selector('#fdel'); pg.click('#fdel'); pg.wait_for_timeout(2500)
        if inv:
            pg.evaluate("h => { location.hash = h }", 'iedit-%s.%s' % inv); pg.wait_for_selector('#fdel'); pg.click('#fdel'); pg.wait_for_timeout(2500)
    except Exception as e:
        ok('flow ran to the end', False, e)
    ok('no page errors', not errs, errs[:3]); b.close()
# whatever happened above, nothing labelled ZZ may stay
s2, i2 = directory()
if st and any(x['id'] == st[0] for x in s2): print('  cleanup startup via API', post({'op': 'delete', 'id': st[0], 'token': st[1]}))
if inv and any(x['id'] == inv[0] for x in i2): print('  cleanup investor via API', post({'kind': 'investor', 'op': 'delete', 'id': inv[0], 'token': inv[1]}))
s3, i3 = directory()
ok('directory left as it was', len(s3) == len(s0) and len(i3) == len(i0) and not any('ZZ' in (x.get('name') or '') for x in s3 + i3), (len(s3), len(i3)))
print('after: startups', len(s3), 'investors', len(i3)); print(sum(c for _, c in res), 'of', len(res), 'passed')
