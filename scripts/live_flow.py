"""One real pass on the public site, against the real directory API, as two visitors in two browsers:
an investor and a startup, both labelled "ZZ Prueba interna". Each one goes through the first choice and its
onboarding; the startup asks the investor for contact, the investor accepts, the startup receives the contact.
Then both are deleted and the directory must be left as it was. The API allows 3 listings a day per connection.

  python3 scripts/live_flow.py [base]"""
import json, re, sys, urllib.request
from playwright.sync_api import sync_playwright
B = (sys.argv[1] if len(sys.argv) > 1 else 'https://pablomarin21.github.io/raised/') + 'es/'
API = 'https://enzbrjqdxurrwdpoezxr.supabase.co/functions/v1/raised-startups'
IMAIL, SMAIL = 'zz-inversor@example.com', 'zz-startup@example.com'
def directory():
    rq = urllib.request.Request(API + '?fresh=1', headers={'User-Agent': 'site-check'})  # not the copy the directory keeps for a few seconds
    j = json.loads(urllib.request.urlopen(rq, timeout=30).read()); return j.get('startups', []), j.get('investors', [])
def post(body):
    # the directory takes changes only from its own site's pages
    rq = urllib.request.Request(API, data=json.dumps(body).encode(), headers={'Content-Type': 'text/plain;charset=UTF-8', 'User-Agent': 'site-check', 'Origin': 'https://pablomarin21.github.io'}, method='POST')
    try: return urllib.request.urlopen(rq, timeout=30).status
    except Exception as e: return str(e)
s0, i0 = directory(); print('before: startups', len(s0), 'investors', len(i0))
res = []; ok = lambda n, c, x='': (res.append((n, bool(c))), print(('  ok   ' if c else '  FAIL ') + n, '' if c else str(x)[:300]))
notes = []
def posting(pg, op, act):
    """Do act() and note what the directory says about the email notice of that operation."""
    try:
        with pg.expect_response(lambda r: r.url.startswith(API) and r.request.method == 'POST' and json.loads(r.request.post_data or '{}').get('op') == op, timeout=40000) as ri:
            act()
        notes.append((op, ri.value.json().get('notice')))
    except Exception as e:
        notes.append((op, 'no answer: ' + str(e)[:80]))
inv = st = None; errs = []
def visitor(b):
    ctx = b.new_context(viewport={'width': 1280, 'height': 900}); pg = ctx.new_page()
    pg.on('pageerror', lambda e: errs.append(str(e)[:200])); pg.on('dialog', lambda d: d.accept())
    return pg
def boot(pg, h=''):
    pg.goto(B + h, wait_until='domcontentloaded'); pg.wait_for_function("() => !document.querySelector('#boot')", timeout=40000)
T = lambda pg, s: pg.evaluate("s => (document.querySelector(s) || {}).innerText || ''", s)
N = lambda pg, s: pg.evaluate("s => document.querySelectorAll(s).length", s)
def until(pg, js, arg=None, ms=20000):
    try: pg.wait_for_function(js, arg=arg, timeout=ms); return True
    except Exception: return False
def plink(pg, kind):
    until(pg, "() => document.querySelector('#plink')")
    m = re.search(r'#%s-([a-z0-9]+)\.([A-Za-z0-9_-]+)$' % kind, pg.evaluate("() => (document.querySelector('#plink') || {}).value || ''"))
    return (m.group(1), m.group(2)) if m else None
with sync_playwright() as p:
    b = p.chromium.launch(headless=True, args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
    pi, ps = visitor(b), visitor(b)
    try:
        # ---- the investor: first choice, three steps, published
        boot(pi)
        ok('investor: the first thing is the choice', pi.evaluate("() => document.querySelector('#gate').open") and N(pi, '#gate-doors .door') == 2)
        pi.click('#gate-doors .door[data-gate="inv"]'); pi.wait_for_selector('#iform')
        pi.fill('#iv-name', 'ZZ Prueba interna'); pi.fill('#iv-firm', 'ZZ Fondo de prueba'); pi.select_option('#iv-type', 'Angel'); pi.click('#iform [data-next]'); pi.wait_for_timeout(300)
        for v in ['Fintech', 'Seed', 'EU']: pi.click('#iform .tg[data-val="%s"]' % v)
        pi.fill('#iv-tmin', '250000'); pi.fill('#iv-tmax', '2000000'); pi.fill('#iv-thesis', 'Prueba interna del formulario; se borra enseguida.'); pi.click('#iform [data-next]'); pi.wait_for_timeout(300)
        pi.fill('#iv-email', IMAIL); pi.check('#iform input[name=consent]'); pi.wait_for_timeout(4300); posting(pi, 'create', lambda: pi.click('#iform button[type=submit]'))
        inv = plink(pi, 'iedit'); ok('investor: profile published through the three steps', inv, T(pi, '#fmsg'))
        s1, i1 = directory(); mine = next((x for x in i1 if inv and x['id'] == inv[0]), None)
        ok('investor: in the public directory with its criteria', mine and mine['sectors'] == ['Fintech'] and mine['stages'] == ['Seed'] and mine['regions'] == ['EU'] and mine['tmin'] == 250000 and mine['tmax'] == 2000000, mine)
        ok('investor: the public directory carries no contact details', mine and not any(k in mine for k in ('email', 'calendar', 'linkedin')) and IMAIL not in json.dumps(i1), list((mine or {}).keys()))
        # ---- the startup: first choice, three steps, published
        boot(ps)
        ps.click('#gate-doors .door[data-gate="st"]'); ps.wait_for_selector('#sform')
        vals = {'name': 'ZZ Prueba interna', 'pitch': 'Prueba interna del formulario; se borra enseguida.', 'founder': 'ZZ Persona de prueba', 'role': 'CEO', 'city': 'Madrid', 'target': '1500000', 'calendar': 'https://calendly.com/zz-prueba-interna/30min', 'website': 'https://example.com', 'email': SMAIL, 'about': 'Texto de prueba interna del formulario; se borra enseguida.', 'team': '3', 'founded': '2025'}
        for step in range(3):
            for nme, tag, typ, req in ps.evaluate("() => [...document.querySelectorAll('#sform .stp:not([hidden]) [name]')].map(e => [e.name, e.tagName, e.type, e.required])"):
                sel = '#sform [name="%s"]' % nme
                if tag == 'SELECT': ps.select_option(sel, {'sector': 'Fintech', 'stage': 'Seed', 'country': 'Spain'}.get(nme) or ps.evaluate("s => document.querySelector(s).options[1].value", sel))
                elif typ == 'checkbox': ps.check(sel)
                elif nme in vals: ps.fill(sel, vals[nme])
                elif req: ps.fill(sel, '2' if typ == 'number' else 'ZZ prueba')
            if step < 2: ps.click('#sform [data-next]'); ps.wait_for_timeout(300)
        ps.wait_for_timeout(4300); posting(ps, 'create', lambda: ps.click('#sform button[type=submit]'))
        st = plink(ps, 'edit'); ok('startup: published through the three steps', st, T(ps, '#fmsg'))
        if st:
            s1, i1 = directory()
            ok('startup: listed, and the public directory carries no founder email', any(x['id'] == st[0] for x in s1) and SMAIL not in json.dumps(s1))
            pr = visitor(b); boot(pr, '#s-' + st[0]); until(pr, "() => !!document.querySelector('#dlg-c [data-reveal]')")
            before = SMAIL in pr.evaluate("() => document.documentElement.outerHTML")
            pr.click('#dlg-c [data-reveal]')
            ok('visitor: the founder email appears only when asked for', not before and until(pr, "m => !!document.querySelector('#dlg-c a[href=\"mailto:' + m + '\"]')", SMAIL))
        if st and inv:
            ps.click('#dlg-c a[href="#match-st"]')
            fit = "() => { const e = document.querySelector('#mres .msec:not([id])'); return e ? e.innerText : '' }"
            until(ps, "() => /ZZ Fondo de prueba/.test((document.querySelector('#mres .msec:not([id])') || {}).innerText || '')")
            ok('startup: the test investor is listed as a fit, four reasons', 'ZZ Fondo de prueba' in ps.evaluate(fit) and ps.evaluate("i => document.querySelectorAll('#mres .msec:not([id]) .icard:has([data-req=\"' + i + '\"]) .chip.y').length", inv[0]) == 4, ps.evaluate(fit)[:300])
            html = ps.evaluate("() => document.documentElement.outerHTML")
            ok('startup: no investor contact before asking', IMAIL not in html and IMAIL[::-1] not in html)
            ps.click('#mres .msec:not([id]) [data-req="%s"]' % inv[0]); ps.wait_for_selector('#rq-msg')
            ps.fill('#rq-msg', 'Prueba interna: se borra enseguida.'); posting(ps, 'send', lambda: ps.click('#rform button[type=submit]'))
            ok('startup: request sent, shown as waiting', until(ps, "() => /pendiente/.test((document.querySelector('#rq-sent') || {}).innerText || '')") and N(ps, '[data-req="%s"]' % inv[0]) == 0, T(ps, '#fmsg') or T(ps, '#rq-sent'))
            html = ps.evaluate("() => document.documentElement.outerHTML")
            ok('startup: still no contact while waiting', IMAIL not in html and IMAIL[::-1] not in html)
            # ---- the investor comes back: sees it, accepts
            boot(pi)
            ok('investor: the waiting request shows on the top button', until(pi, "() => (document.querySelector('#nav-go .nb') || {}).textContent == '1'"), T(pi, '#nav-go'))
            pi.click('#nav-go')
            ok('investor: inbox shows the startup and its note', until(pi, "() => document.querySelectorAll('#rq-inbox .rq [data-dec]').length == 2") and 'ZZ Prueba interna' in T(pi, '#rq-inbox') and 'se borra enseguida' in T(pi, '#rq-inbox'), T(pi, '#rq-inbox')[:300])
            ok('investor: the startup is also listed as a fit', until(pi, "() => /ZZ Prueba interna/.test((document.querySelector('#mres .msec:not([id])') || {}).innerText || '')"))
            posting(pi, 'decide', lambda: pi.click('#rq-inbox [data-dec="accept"]'))
            ok('investor: accepted, nothing left to decide', until(pi, "() => document.querySelectorAll('#rq-inbox [data-dec]').length == 0 && document.querySelectorAll('#rq-inbox .rq').length == 1 && !document.querySelector('#nav-go .nb')"), T(pi, '#rq-inbox')[:300])
            # ---- the startup comes back: has the contact
            ps.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")  # coming back to the tab: the page updates itself
            ok('startup: accepted, and now it has the investor contact', until(ps, "() => /Aceptada/.test((document.querySelector('#rq-sent') || {}).innerText || '')") and ps.evaluate("() => (document.querySelector('#rq-sent [data-mail]') || {dataset: {}}).dataset.mail || ''")[::-1] == IMAIL, T(ps, '#rq-sent')[:300])
            # ---- another device: the link an email notice carries opens the profile there, with nothing stored beforehand
            pd = visitor(b); boot(pd, '#in-i-%s.%s' % inv)
            ok('another device: the email link opens the investor inbox', until(pd, "() => document.querySelectorAll('#rq-inbox .rq').length == 1") and pd.evaluate("() => location.hash") == '#match-inv'
               and not pd.evaluate("() => document.querySelector('#gate').open"), pd.evaluate("() => location.hash"))
            pe = visitor(b); boot(pe, '#in-s-%s.%s' % st)
            ok('another device: the email link opens the founder requests, already accepted', until(pe, "() => /Aceptada/.test((document.querySelector('#rq-sent') || {}).innerText || '')") and pe.evaluate("() => location.hash") == '#match-st', pe.evaluate("() => location.hash"))
            ok('notices: the directory answers for each one (sent, or skipped while no sender is set)', len(notes) == 4 and all(n in ('sent', 'skipped') for _, n in notes), notes)
            print('  notices:', notes)
        # ---- both leave
        if st:
            ps.evaluate("h => { location.hash = h }", 'edit-%s.%s' % st); ps.wait_for_selector('#fdel'); ps.click('#fdel'); ps.wait_for_timeout(2500)
        if inv:
            pi.evaluate("h => { location.hash = h }", 'iedit-%s.%s' % inv); pi.wait_for_selector('#fdel'); pi.click('#fdel'); pi.wait_for_timeout(2500)
            boot(pi, '#match-inv')
            ok('investor: after deleting, no profile and no requests left', until(pi, "() => document.querySelectorAll('#rq-need').length == 1") and N(pi, '#rq-inbox') == 0)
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
