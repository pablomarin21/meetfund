"""One real pass through the marketplace, as two visitors in two browsers: an investor and a startup, both labelled
"ZZ Prueba interna". Each one goes through the first choice and its onboarding and confirms its address from the
welcome email; the startup asks the investor for contact; the investor declines and then accepts from the buttons of
the email; the startup gets both notices; the investor gets the private link back by email on a new device.
Then both are deleted and the directory must be left as it was.

It runs against raised-staging, the test copy of the directory API (scripts/staging.sh): its own schema, and every
email kept there instead of sent, so the checks can read them. The pages are the built ones, served on this machine:

  python3 scripts/serve.py &          # docs/ on 8772, as GitHub Pages serves it
  python3 scripts/live_flow.py

Production is never written to by default. Only with both --prod and RAISED_PROD_TEST=1 does it run the part that
works without reading emails against the real directory (which allows 3 listings a day per connection)."""
import json, os, re, sys, time, urllib.parse, urllib.request
from playwright.sync_api import sync_playwright
SECTOR = 'Health & medtech'  # one whose name changes with the language
PROD_API = 'https://enzbrjqdxurrwdpoezxr.supabase.co/functions/v1/raised-startups'
STAGE_API = 'https://enzbrjqdxurrwdpoezxr.supabase.co/functions/v1/raised-staging'
args = [a for a in sys.argv[1:] if not a.startswith('--')]
PROD = '--prod' in sys.argv
if PROD and os.environ.get('RAISED_PROD_TEST') != '1':
    sys.exit('refused: writing to the real directory needs both --prod and RAISED_PROD_TEST=1')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from siteurl import site  # noqa: E402
B = (args[0] if args else (site() if PROD else 'http://127.0.0.1:8772/')) + 'es/'
API = PROD_API if PROD else STAGE_API
ORIGIN = (lambda u: u.scheme + '://' + u.netloc)(urllib.parse.urlsplit(site())) if PROD else 'http://127.0.0.1:8772'
IMAIL, SMAIL = 'zz-inversor@example.com', 'zz-startup@example.com'
ICAL, ILI = 'https://calendly.com/zz-inversor-prueba/20min', 'https://www.linkedin.com/in/zz-inversor-prueba'
UA = {'User-Agent': 'site-check'}
def get(url):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read())
def directory(api=None):
    j = get((api or API) + '?fresh=1')  # not the copy the directory keeps for a few seconds
    return j.get('startups', []), j.get('investors', [])
def post(body):
    # the directory takes changes only from its own site's pages
    rq = urllib.request.Request(API, data=json.dumps(body).encode(), headers={'Content-Type': 'text/plain;charset=UTF-8', 'Origin': ORIGIN, **UA}, method='POST')
    try: return urllib.request.urlopen(rq, timeout=30).status
    except Exception as e: return str(e)
def mails(addr):
    """The emails the test copy kept for an address during this run, newest first (staging only). Staging keeps them and the
    addresses are the same on every run, so the ones that were there before the run started are left out."""
    return [] if PROD else [m for m in get(STAGE_API + '?mails=' + urllib.parse.quote(addr)).get('mails', [])
                            if (addr, m.get('created'), m.get('subject')) not in SEEN]
SEEN = set()
for _a in (IMAIL, SMAIL):
    SEEN.update((_a, m.get('created'), m.get('subject')) for m in mails(_a))
def mail(addr, pred, ms=30000):
    end = time.time() + ms / 1000
    while time.time() < end:
        m = next((m for m in mails(addr) if pred(m)), None)
        if m: return m
        time.sleep(1.5)
    return None
def link(m, pat):
    x = re.search(pat, (m or {}).get('text', ''))
    return x.group(0) if x else None
p0 = directory(PROD_API); s0, i0 = directory()
print('against', 'PRODUCTION' if PROD else 'staging', '· before: startups', len(s0), 'investors', len(i0))
res = []; ok = lambda n, c, x='': (res.append((n, bool(c))), print(('  ok   ' if c else '  FAIL ') + n, '' if c else str(x)[:300]))
notes = []
def posting(pg, op, act):
    """Do act() and note what the directory says about the email notice of that operation."""
    try:
        with pg.expect_response(lambda r: r.url.startswith(API) and r.request.method == 'POST' and json.loads(r.request.post_data or '{}').get('op') == op, timeout=90000) as ri:
            act()
        notes.append((op, ri.value.json().get('notice')))
    except Exception as e:
        notes.append((op, 'no answer: ' + str(e)[:80]))
inv = st = None; errs = []; leaks = []
def visitor(b):
    ctx = b.new_context(viewport={'width': 1280, 'height': 900}); ctx.set_default_timeout(90000)  # a busy machine is slow, not broken
    if not PROD:
        # the page asks the real API; on these checks every such request goes to the test copy instead, and none may slip through
        def to_stage(route):
            u = route.request.url
            if u.startswith(PROD_API): route.continue_(url=STAGE_API + u[len(PROD_API):])
            else: route.continue_()
        ctx.route(re.compile('^' + re.escape(PROD_API)), to_stage)
        ctx.on('requestfinished', lambda r: r.url.startswith(PROD_API) and r.method != 'GET' and leaks.append(r.url))
    # a notice stays on screen for three seconds, less than a busy machine may take to look: the page writes each one down
    ctx.add_init_script("window.__said=[];new MutationObserver(l=>l.forEach(x=>x.addedNodes.forEach(n=>{if(n.classList&&n.classList.contains('toast'))__said.push(n.textContent)}))).observe(document,{childList:true,subtree:true})")
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: errs.append(str(e)[:200])); pg.on('dialog', lambda d: d.accept())
    return pg
def boot(pg, h=''):
    pg.goto(B + h, wait_until='domcontentloaded'); pg.wait_for_function("() => !document.querySelector('#boot')")
T = lambda pg, s: pg.evaluate("s => (document.querySelector(s) || {}).innerText || ''", s)
N = lambda pg, s: pg.evaluate("s => document.querySelectorAll(s).length", s)
toasts = lambda pg: pg.evaluate("() => (window.__said || []).join(' | ')")
def until(pg, js, arg=None, ms=60000):
    try: pg.wait_for_function(js, arg=arg, timeout=ms); return True
    except Exception: return False
def toasted(pg, rx):
    """The page has said it since it was opened, or since the last thing this function found."""
    return until(pg, "rx => { const i = (window.__said || []).findIndex(t => new RegExp(rx).test(t)); if (i >= 0) __said.splice(0, i + 1); return i >= 0 }", rx)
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
        for v in [SECTOR, 'Seed', 'EU']: pi.click('#iform .tg[data-val="%s"]' % v)
        pi.fill('#iv-tmin', '250000'); pi.fill('#iv-tmax', '2000000'); pi.fill('#iv-thesis', 'Prueba interna del formulario; se borra enseguida.'); pi.click('#iform [data-next]'); pi.wait_for_timeout(300)
        pi.fill('#iv-email', IMAIL); pi.fill('#iv-calendar', ICAL); pi.fill('#iv-linkedin', ILI)
        pi.check('#iform input[name=consent]'); pi.wait_for_timeout(4300); posting(pi, 'create', lambda: pi.click('#iform button[type=submit]'))
        inv = plink(pi, 'iedit'); ok('investor: profile published through the three steps', inv, T(pi, '#fmsg'))
        s1, i1 = directory(); mine = next((x for x in i1 if inv and x['id'] == inv[0]), None)
        ok('investor: in the public directory with its criteria', mine and mine['sectors'] == [SECTOR] and mine['stages'] == ['Seed'] and mine['regions'] == ['EU'] and mine['tmin'] == 250000 and mine['tmax'] == 2000000, mine)
        ok('investor: the public directory carries no contact details', mine and not any(k in mine for k in ('email', 'calendar', 'linkedin')) and IMAIL not in json.dumps(i1), list((mine or {}).keys()))
        if inv and not PROD:
            # ---- the welcome email: the private link, which also confirms the address (notices go only to confirmed ones)
            w = mail(IMAIL, lambda m: 'enlace privado' in m['subject'])
            wl = link(w, r'#in-i-[a-z0-9]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{22}')
            ok('investor: welcome email in Spanish, with the private link', w and wl and wl.startswith('#in-i-%s.%s.' % inv) and 'https://' in w['text'], (w or {}).get('subject'))
            pw = visitor(b); boot(pw, wl or '')
            ok('investor: the welcome link opens the profile on another device', toasted(pw, 'Has entrado') and pw.evaluate("() => location.hash") == '#match-inv', toasts(pw))
            pw.context.close()
        # ---- the startup: first choice, three steps, published
        boot(ps)
        ps.click('#gate-doors .door[data-gate="st"]'); ps.wait_for_selector('#sform')
        vals = {'name': 'ZZ Prueba interna', 'pitch': 'Prueba interna del formulario; se borra enseguida.', 'founder': 'ZZ Persona de prueba', 'role': 'CEO', 'city': 'Madrid', 'target': '1500000', 'calendar': 'https://calendly.com/zz-prueba-interna/30min', 'website': 'https://example.com', 'email': SMAIL, 'about': 'Texto de prueba interna del formulario; se borra enseguida.', 'team': '3', 'founded': '2025'}
        for step in range(3):
            for nme, tag, typ, req in ps.evaluate("() => [...document.querySelectorAll('#sform .stp:not([hidden]) [name]')].map(e => [e.name, e.tagName, e.type, e.required])"):
                sel = '#sform [name="%s"]' % nme
                if tag == 'SELECT': ps.select_option(sel, {'sector': SECTOR, 'stage': 'Seed', 'country': 'Spain'}.get(nme) or ps.evaluate("s => document.querySelector(s).options[1].value", sel))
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
            pr.context.close()
            if not PROD:
                w = mail(SMAIL, lambda m: 'enlace privado' in m['subject'])
                wl = link(w, r'#in-s-[a-z0-9]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{22}')
                pw = visitor(b); boot(pw, wl or '')
                ok('startup: the welcome link confirms the address', wl and toasted(pw, 'Has entrado'), (w or {}).get('subject'))
                pw.context.close()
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
            # ---- the investor comes back: sees it on the site
            boot(pi)
            ok('investor: the waiting request shows on the top button', until(pi, "() => (document.querySelector('#nav-go .nb') || {}).textContent == '1'"), T(pi, '#nav-go'))
            pi.click('#nav-go')
            ok('investor: inbox shows the startup and its note', until(pi, "() => document.querySelectorAll('#rq-inbox .rq [data-dec]').length == 2") and 'ZZ Prueba interna' in T(pi, '#rq-inbox') and 'se borra enseguida' in T(pi, '#rq-inbox'), T(pi, '#rq-inbox')[:300])
            ok('investor: the startup is also listed as a fit', until(pi, "() => /ZZ Prueba interna/.test((document.querySelector('#mres .msec:not([id])') || {}).innerText || '')"))
            if PROD:
                posting(pi, 'decide', lambda: pi.click('#rq-inbox [data-dec="accept"]'))
                ok('investor: accepted, nothing left to decide', until(pi, "() => document.querySelectorAll('#rq-inbox [data-dec]').length == 0 && document.querySelectorAll('#rq-inbox .rq').length == 1 && !document.querySelector('#nav-go .nb')"), T(pi, '#rq-inbox')[:300])
            else:
                # ---- the request email: Accept and Decline buttons, no contact details of anyone, the way out at the foot
                q = mail(IMAIL, lambda m: 'quiere contactar contigo' in m['subject'])
                acc, dec = link(q, r'#rq-i-[a-z0-9]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.a\b'), link(q, r'#rq-i-[a-z0-9]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.d\b')
                ok('request email: to the investor, in Spanish, with Accept and Decline', q and acc and dec and 'ZZ Prueba interna' in q['subject'] and 'Aceptar' in q['html'] and 'Rechazar' in q['html'], (q or {}).get('subject'))
                ok('request email: stage, sector and country in the language of the investor', q and '(Seed · Salud y medtech · España)' in q['text'], (q or {}).get('text', '')[:300])
                ok('request email: no contact details in it, and a way to stop the emails', q and SMAIL not in q['text'] and SMAIL not in q['subject'] and '#nomail-i-' in q['text'], (q or {}).get('text', '')[:300])
                # a key that is not the profile's opens nothing
                bad = re.sub(r'^(#rq-i-[a-z0-9]+\.)[A-Za-z0-9_-]+', r'\1xxxxxxxxxxxxxxxxxxxxxx', dec or '#rq-i-x.y.zzzz.d')
                pb = visitor(b); boot(pb, bad)
                ok('request email: a link with a wrong key opens nothing', toasted(pb, 'ya no es válido') and not pb.evaluate("() => document.querySelector('#dlg').open"), toasts(pb))
                pb.context.close()
                # ---- Decline, from the email, on another device: the request comes up to confirm, nothing is decided by the link alone
                pd = visitor(b); boot(pd, dec or '')
                ok('decline link: asks to confirm, showing the startup', until(pd, "() => document.querySelector('#dlg').open && !!document.querySelector('#dq [data-dec=\"decline\"]')") and 'ZZ Prueba interna' in T(pd, '#dlg-h') and pd.evaluate("() => location.hash") == '#match-inv', T(pd, '#dlg-c')[:200])
                ok('decline link: nothing decided before the click', not any('respondido' in m['subject'] for m in mails(SMAIL)))
                posting(pd, 'decide', lambda: pd.click('#dq [data-dec="decline"]'))
                ok('decline: done, the confirmation closes', until(pd, "() => !document.querySelector('#dlg').open && /Rechazadas · 1/.test((document.querySelector('#rq-inbox') || {}).innerText || '')"), T(pd, '#rq-inbox')[:200])
                d = mail(SMAIL, lambda m: 'ha respondido' in m['subject'])
                ok('declined email: to the founder, neutral, with no contact details', d and 'ZZ Fondo de prueba' in d['subject'] and IMAIL not in d['text'] and ICAL not in d['text'] and 'no seguirá adelante' in d['text'], (d or {}).get('text', '')[:300])
                pd.context.close()
                # ---- Accept, from the same email, later: a declined request can still be accepted
                pa = visitor(b); boot(pa, acc or '')
                ok('accept link: asks to confirm, saying what the startup will receive', until(pa, "() => document.querySelector('#dlg').open && !!document.querySelector('#dq [data-dec=\"accept\"]')") and 'recibe tu email' in T(pa, '#dq'), T(pa, '#dlg-c')[:200])
                posting(pa, 'decide', lambda: pa.click('#dq [data-dec="accept"]'))
                ok('accept: done, nothing left to decide', until(pa, "() => !document.querySelector('#dlg').open && document.querySelectorAll('#rq-inbox [data-dec]').length == 0 && /ZZ Prueba interna/.test((document.querySelector('#rq-inbox') || {}).innerText || '')"), T(pa, '#rq-inbox')[:300])
                a = mail(SMAIL, lambda m: 'ha aceptado' in m['subject'])
                ok('accepted email: to the founder, with the investor contact details', a and IMAIL in a['text'] and ICAL in a['text'] and ILI in a['text'] and 'mailto:' + IMAIL in a['html'], (a or {}).get('text', '')[:400])
                ok('accepted email: the contact is in the body, never in the subject', a and IMAIL not in a['subject'])
                # the same link again: already answered
                boot(pa, acc or '')
                ok('accept link again: says it is already answered', toasted(pa, 'ya está respondida'), toasts(pa))
                pa.context.close()
            # ---- the startup comes back: has the contact
            ps.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")  # coming back to the tab: the page updates itself
            ok('startup: accepted, and now it has the investor contact', until(ps, "() => /Aceptada/.test((document.querySelector('#rq-sent') || {}).innerText || '')") and ps.evaluate("() => (document.querySelector('#rq-sent [data-mail]') || {dataset: {}}).dataset.mail || ''")[::-1] == IMAIL, T(ps, '#rq-sent')[:300])
            # ---- another device: the link an email notice carries opens the profile there, with nothing stored beforehand
            pd = visitor(b); boot(pd, '#in-i-%s.%s' % inv)
            ok('another device: the email link opens the investor inbox', until(pd, "() => document.querySelectorAll('#rq-inbox .rq').length == 1") and pd.evaluate("() => location.hash") == '#match-inv'
               and not pd.evaluate("() => document.querySelector('#gate').open"), pd.evaluate("() => location.hash"))
            pd.context.close()
            pe = visitor(b); boot(pe, '#in-s-%s.%s' % st)
            ok('another device: the email link opens the founder requests, already accepted', until(pe, "() => /Aceptada/.test((document.querySelector('#rq-sent') || {}).innerText || '')") and pe.evaluate("() => location.hash") == '#match-st', pe.evaluate("() => location.hash"))
            pe.context.close()
            if PROD: ok('notices: the directory answers for each one (sent, or skipped while no sender is set)', len(notes) == 4 and all(n in ('sent', 'skipped') for _, n in notes), notes)
            else: ok('notices: every one sent (kept by the test copy)', len(notes) == 5 and all(n == 'sent' for _, n in notes), notes)
            print('  notices:', notes)
        if inv and not PROD:
            # ---- a lost link: a new device, nothing stored; the email of the profile brings it back
            pn = visitor(b); boot(pn, '#match-inv')
            ok('recovery: offered where the profile would be', until(pn, "() => { const b = document.querySelector('#mcrit [data-rc]'); return !!(b && !b.hidden && b.offsetParent) }"), T(pn, '#mcrit')[:200])
            pn.click('#mcrit [data-rc]'); pn.wait_for_selector('#rcform')
            pn.fill('#rc-mail', 'no-es-un-email'); pn.click('#rcform button[type=submit]')
            ok('recovery: a wrong address is caught on the page', 'Revisa' in T(pn, '#fmsg'), T(pn, '#fmsg'))
            n0 = len(mails(IMAIL))
            pn.fill('#rc-mail', IMAIL); pn.click('#rcform button[type=submit]')
            ok('recovery: the answer says what happens next', until(pn, "() => /Si algún perfil usa esa dirección/.test((document.querySelector('#fmsg') || {}).innerText || '')"), T(pn, '#fmsg'))
            r = mail(IMAIL, lambda m: 'Tu enlace privado' in m['subject'] and '#rc-i-' in m['text'])
            rl = link(r, r'#rc-i-[a-z0-9]+\.\d+\.[A-Za-z0-9_-]{22}')
            ok('recovery email: one link for the profile, valid for an hour', r and rl and rl.startswith('#rc-i-%s.' % inv[0]) and len(mails(IMAIL)) == n0 + 1 and 'una hora' in r['text'], (r or {}).get('text', '')[:300])
            boot(pn, re.sub(r'\.[A-Za-z0-9_-]{22}$', '.AAAAAAAAAAAAAAAAAAAAAA', rl or '#rc-i-x.1.y'))
            ok('recovery: a forged link gives nothing', toasted(pn, 'ya no es válido') and pn.evaluate("() => localStorage.getItem('raised-imine') || '{}'") == '{}', toasts(pn))
            boot(pn, rl or '')
            ok('recovery: the link brings the profile back on this device', toasted(pn, 'Tu perfil ha vuelto')
               and until(pn, "() => document.querySelectorAll('#rq-inbox .rq').length == 1") and pn.evaluate("() => location.hash") == '#match-inv', toasts(pn))
            ok('recovery: its link stays out of the address bar', '#rc-' not in pn.evaluate("() => location.href"))
            pn.context.close()
            pu = visitor(b); boot(pu, '#match-inv'); until(pu, "() => { const b = document.querySelector('#mcrit [data-rc]'); return !!(b && !b.hidden) }"); pu.click('#mcrit [data-rc]'); pu.wait_for_selector('#rcform')
            pu.fill('#rc-mail', 'zz-nadie@example.com'); pu.click('#rcform button[type=submit]')
            ok('recovery: an address with no profile gets the same answer, and no email', until(pu, "() => /Si algún perfil usa esa dirección/.test((document.querySelector('#fmsg') || {}).innerText || '')") and (time.sleep(3) or not mails('zz-nadie@example.com')), T(pu, '#fmsg'))
            pu.context.close()
        # ---- both leave
        if st:
            ps.evaluate("h => { location.hash = h }", 'edit-%s.%s' % st); ps.wait_for_selector('#fdel'); ps.click('#fdel'); ps.wait_for_timeout(2500)
        if inv:
            pi.evaluate("h => { location.hash = h }", 'iedit-%s.%s' % inv); pi.wait_for_selector('#fdel'); pi.click('#fdel'); pi.wait_for_timeout(2500)
            boot(pi, '#match-inv')
            ok('investor: after deleting, no profile and no requests left', until(pi, "() => document.querySelectorAll('#rq-need').length == 1") and N(pi, '#rq-inbox') == 0)
    except Exception as e:
        ok('flow ran to the end', False, e)
    ok('no page errors', not errs, errs[:3])
    if not PROD: ok('no request reached the real directory', not leaks, leaks[:3])
    b.close()
# whatever happened above, nothing labelled ZZ may stay
s2, i2 = directory()
if st and any(x['id'] == st[0] for x in s2): print('  cleanup startup via API', post({'op': 'delete', 'id': st[0], 'token': st[1]}))
if inv and any(x['id'] == inv[0] for x in i2): print('  cleanup investor via API', post({'kind': 'investor', 'op': 'delete', 'id': inv[0], 'token': inv[1]}))
s3, i3 = directory()
ok('directory left as it was', len(s3) == len(s0) and len(i3) == len(i0) and not any('ZZ' in (x.get('name') or '') for x in s3 + i3), (len(s3), len(i3)))
if not PROD:
    p3 = directory(PROD_API)
    ok('the real directory untouched', [len(x) for x in p3] == [len(x) for x in p0])
print('after: startups', len(s3), 'investors', len(i3)); print(sum(c for _, c in res), 'of', len(res), 'passed')
