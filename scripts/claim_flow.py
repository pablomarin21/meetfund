"""Claiming an investor of the rounds database, and the startups section while it is young, against raised-staging.

A firm with a known website and an angel: the sheet offers the claim, the investor form starts from the press data, the
profile keeps the claim, and the sheet shows it as the firm's own only when an email at that very website is confirmed
(simulated in the API answer, since a test cannot receive email at a real firm's domain). Nothing is left on staging.

  python3 scripts/serve.py &          # docs/ on 8772, as GitHub Pages serves it
  python3 scripts/claim_flow.py"""
import atexit, json, os, re, time, urllib.request
from playwright.sync_api import sync_playwright
B='http://127.0.0.1:8772/es/'
PROD='https://enzbrjqdxurrwdpoezxr.supabase.co/functions/v1/raised-startups'; STAGE='https://enzbrjqdxurrwdpoezxr.supabase.co/functions/v1/raised-staging'
get=lambda u: json.loads(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'site-check'}),timeout=30).read())
res=[]
def ok(n,c,x=''): res.append(bool(c)); print(('ok   ' if c else 'FAIL ')+n, '' if c else str(x)[:300])
D=json.load(open(os.path.join(os.path.dirname(__file__), '..', 'docs', 'rounds.json')))
il=D.get('il',{}); ia=set(D.get('ia',[]))
with sync_playwright() as p:
    b=p.chromium.launch(); ctx=b.new_context(viewport={'width':1280,'height':900}); ctx.set_default_timeout(90000)  # a busy machine is slow, not broken
    MUT={}
    def to_stage(r):
        u=STAGE+r.request.url[len(PROD):]
        if r.request.method=='GET' and MUT and '?logo' not in u:
            resp=r.fetch(url=u); j=resp.json()
            for v in j.get('investors',[]):
                if v['id']==MUT['id']: v.update(MUT['set'])
            r.fulfill(response=resp, json=j); return
        r.continue_(url=u)
    ctx.route(re.compile('^'+re.escape(PROD)), to_stage)
    pg=ctx.new_page(); errs=[]; pg.on('pageerror',lambda e: errs.append(str(e))); pg.on('dialog', lambda d: d.accept())
    pg.goto(B+'#raising'); pg.wait_for_function("() => !document.querySelector('#boot')")
    pg.evaluate("() => { localStorage.setItem('raised-role','look') }")
    pg.wait_for_function("() => !!document.querySelector('#s-list .first')")
    ok('startups: fewer than five, the first-ones block with an honest count', 'Sé de las primeras' in pg.inner_text('#s-list .first') and 'Todavía no hay ninguna startup' in pg.inner_text('#s-list .first'), pg.inner_text('#s-list'))
    # a firm of the database with a known website
    import unicodedata, collections
    slug=lambda x: re.sub(r'^-|-$','',re.sub(r'[^a-z0-9]+','-',''.join(c for c in unicodedata.normalize('NFD',str(x).lower()) if not unicodedata.combining(c))))
    cnt=collections.Counter(n for r in D['rounds'] if r.get('k')=='round' or True for n in set((r.get('v') or [])+(r.get('l') or [])))
    angels=set(D.get('ia',[]))|set(D.get('in',[]))
    nm=next(n for n,c in cnt.most_common() if c>=3 and n in il and n not in angels and re.match(r'^[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$', il[n], re.I))
    firm=[slug(nm), nm, il[nm].lower(), cnt[nm]]
    an=next(n for n,c in cnt.most_common() if n in D.get('ia',[]) and n not in il)
    print('firm', firm, 'angel', an)
    pg.evaluate("s => { location.hash = 'i-' + s }", firm[0]); pg.wait_for_selector('#dlg-c .claim')
    t=pg.inner_text('#dlg-c .claim')
    ok('database sheet: stages shown', 'Fases' in pg.inner_text('#dlg-c .kv'), pg.inner_text('#dlg-c .kv'))
    ok('database sheet of a firm: "do you work at", with its domain to confirm', ('¿Trabajas en %s?' % firm[1]) in t and firm[2] in t, t)
    pg.click('#dlg-c [data-claim]'); pg.wait_for_selector('#iform')
    ok('claim: the investor form opens, saying what it claims', ('Reclamando %s' % firm[1]) in pg.inner_text('#iform .clh'))
    ok('claim: firm and website filled in from the database', pg.input_value('#iv-firm')==firm[1] and pg.input_value('#iv-website')=='https://'+firm[2] and pg.input_value('#iv-name')=='', [pg.input_value('#iv-firm'), pg.input_value('#iv-website')])
    pg.fill('#iv-name','ZZ Prueba reclamo'); pg.click('#iform [data-next]'); pg.wait_for_timeout(300)
    sel=pg.evaluate("() => [...document.querySelectorAll('#iform .tg[aria-pressed=true]')].map(b => b.dataset.cg + ':' + b.dataset.val)")
    ok('claim: sectors, stages and regions filled in', any(x.startswith('sectors:') for x in sel) and any(x.startswith('stages:') for x in sel) and any(x.startswith('regions:') for x in sel), sel)
    pg.click('#iform [data-next]'); pg.wait_for_timeout(300); pg.fill('#iv-email','zz-reclamo@example.com'); pg.check('#iform input[name=consent]'); pg.wait_for_timeout(4300)
    pg.click('#iform button[type=submit]'); pg.wait_for_selector('#plink')
    m=re.search(r'#iedit-([a-z0-9]+)\.([A-Za-z0-9_-]+)$', pg.input_value('#plink')); iid,tok=m.group(1),m.group(2)
    def clean():  # leaves nothing behind on staging, also when the run stops halfway
        rq=urllib.request.Request(STAGE, data=json.dumps({'kind':'investor','op':'delete','id':iid,'token':tok}).encode(), headers={'Content-Type':'text/plain','Origin':'http://127.0.0.1:8772','User-Agent':'site-check'}, method='POST')
        return urllib.request.urlopen(rq,timeout=30).status
    atexit.register(clean)
    v=next(x for x in get(STAGE+'?fresh=1')['investors'] if x['id']==iid)
    ok('server: the profile keeps the claim, and is not verified', v.get('claim')==firm[0] and not v.get('dv'), v)
    pg.evaluate("s => { location.hash = 'i-' + s }", firm[0]); pg.wait_for_selector('#dlg-c .claim')
    ok('an unverified claim is not shown as the firm\'s profile', 'Perfil verificado' not in pg.inner_text('#dlg-c .claim') and pg.locator('#dlg-c .claim [data-claim]').count()==1, pg.inner_text('#dlg-c .claim'))
    # the same profile, as if verified: an email confirmed at the firm's own website
    MUT.update(id=iid, set={'dv': True, 'website': 'https://www.' + firm[2]})
    def fresh():  # a new visitor: nothing cached from the directory
        c=b.new_context(viewport={'width':1280,'height':900}); c.set_default_timeout(90000); c.route(re.compile('^'+re.escape(PROD)), to_stage); q=c.new_page(); q.on('pageerror',lambda e: errs.append(str(e))); return q
    pg=fresh(); pg.goto(B+'#i-'+firm[0]); pg.wait_for_function("() => !document.querySelector('#boot')"); pg.wait_for_selector('#dlg-c .claim'); pg.wait_for_timeout(1500)
    pg.evaluate("() => { location.hash = 'investors' }"); pg.evaluate("s => { location.hash = 'i-' + s }", firm[0]); pg.wait_for_selector('#dlg-c .claim')
    try: pg.wait_for_selector('#dlg-c .claim [data-iv]', timeout=40000)  # the sheet opens at once and is put right when the directory answers
    except Exception: pass
    ok('verified at the firm\'s domain: shown as its profile, with a link to it', 'Perfil verificado en MeetFund' in pg.inner_text('#dlg-c .claim') and pg.locator('#dlg-c .claim [data-iv]').count()==1, pg.inner_text('#dlg-c .claim'))
    pg.click('#dlg-c .claim [data-iv]'); pg.wait_for_selector('#dlg-c p.claim')
    ok('the directory profile points back to the database, with its rounds', firm[1] in pg.inner_text('#dlg-c p.claim') and ('%d rondas' % firm[3]) in pg.inner_text('#dlg-c p.claim'), pg.inner_text('#dlg-c p.claim'))
    MUT.update(id=iid, set={'dv': True, 'website': 'https://otra-web.example.org'})
    pg=fresh(); pg.goto(B+'#investors'); pg.wait_for_function("() => !document.querySelector('#boot')"); pg.wait_for_timeout(1500); pg.evaluate("s => { location.hash = 'i-' + s }", firm[0]); pg.wait_for_selector('#dlg-c .claim')
    ok('verified at another domain: not shown as the firm\'s profile', 'Perfil verificado' not in pg.inner_text('#dlg-c .claim'), pg.inner_text('#dlg-c .claim'))
    MUT.clear(); pg=fresh(); pg.goto(B+'#investors'); pg.wait_for_function("() => !document.querySelector('#boot')")
    # an angel: asks "are you", no domain to confirm
    ang=[slug(an), an]
    pg.evaluate("s => { location.hash = 'i-' + s }", ang[0]); pg.wait_for_selector('#dlg-c .claim')
    ok('database sheet of an angel: "are you", and the way to start', ('¿Eres %s?' % ang[1]) in pg.inner_text('#dlg-c .claim'), pg.inner_text('#dlg-c .claim'))
    pg.click('#dlg-c [data-claim]'); pg.wait_for_selector('#iform')
    ok('claim of an angel: name and type filled in', pg.input_value('#iv-name')==ang[1] and pg.input_value('#iv-type')=='Angel')
    ok('no page errors', not errs, errs[:3])
    atexit.unregister(clean)
    ok('cleanup', clean()==200 and not any(x['id']==iid for x in get(STAGE+'?fresh=1')['investors']))
    b.close()
print(sum(res),'of',len(res))
