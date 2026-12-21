#!/usr/bin/env python3
"""Logo pipeline: discover company domains (strict evidence) and fetch 128x128 webp logos.
Usage: python3 pipeline/logos.py discover|fetch|investors|all
"""
import asyncio, io, json, os, re, sys, time
try:
    import resource; resource.setrlimit(resource.RLIMIT_NOFILE, (8192, 8192))
except Exception: pass
from collections import Counter
from urllib.parse import urljoin, urlparse
import aiohttp
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = lambda *p: os.path.join(ROOT, *p)
UA = {"User-Agent": "Mozilla/5.0 (compatible; site-check)"}
LOGOS = D("docs", "logos")
MEDIA = ('linkedin', 'lnkd.in', 'twitter', 'x.com', 'youtube', 'gov.uk', 'europa.eu', 'oecd', 'dealroom', 'crunchbase', 'techcrunch',
         'sifted', 'bloomberg', 'reuters', 'ft.com', 'nvidia', 'bcg.com', 'investeurope', 'esa.int', 'wikipedia', 'chatgpt', 'google',
         'alleywatch', 'latamlist', 'techcabal', 'disrupt-africa', 'inc42', 'betakit', 'startupdaily', 'wamda', 'pandaily', 'entrackr',
         'elreferente', 'maddyness', 'startupticker', 'presse.bpifrance',
         'facebook', 'instagram', 'apple.com', 'wsj.com', 'cnbc', 'forbes', 'businessinsider', 'axios', 'pitchbook',
         'play.google', 'apps.apple', 'github', 'medium.com', 'notion.', 'linktr.ee', 'substack', 'f6s', 'wellfound', 'producthunt',
         'eu-startups', 'tech.eu', 'bit.ly', 't.co', 'tiktok', 'vimeo', 'spotify', 'eventbrite', 'angel.co', 'tracxn', 'cbinsights',
         'prnewswire', 'businesswire', 'globenewswire', 'wordpress', 'blogspot', 'wixsite', 'linkedin', 'telegram', 'whatsapp')
STOP = set("""platform company startup solution solutions software technology based using their which other provide provides develop develops
service services business businesses customer customers about would these those where while through across enables enable helps help
offers offer built builds building product products new and the for with that from into more also over such most many make makes
allows allow including used uses users user data company's firm focused focuses specialising specializing""".split())
PARKED = re.compile(r'for sale|buy this domain|parked|sedo|hugedomains|godaddy|afternic|dan\.com|namecheap|domain is available|coming soon|under construction|squarespace - |wix\.com', re.I)
CC = {"India": [".in", ".co.in"], "Germany": [".de"], "France": [".fr"], "Spain": [".es"], "Italy": [".it"], "United Kingdom": [".co.uk", ".uk"],
      "UK": [".co.uk", ".uk"], "Netherlands": [".nl"], "Sweden": [".se"], "Brazil": [".com.br"], "Mexico": [".mx", ".com.mx"],
      "Australia": [".com.au"], "Canada": [".ca"], "Finland": [".fi"], "Denmark": [".dk"], "Norway": [".no"], "Poland": [".pl"],
      "Portugal": [".pt"], "Ireland": [".ie"], "Switzerland": [".ch"], "Austria": [".at"], "Belgium": [".be"], "Estonia": [".ee"],
      "Lithuania": [".lt"], "Latvia": [".lv"], "Czech Republic": [".cz"], "Czechia": [".cz"], "Greece": [".gr"], "Romania": [".ro"],
      "Hungary": [".hu"], "Turkey": [".com.tr"], "Israel": [".co.il"], "Japan": [".jp"], "South Korea": [".kr"], "Singapore": [".sg"],
      "Nigeria": [".ng"], "Kenya": [".co.ke"], "South Africa": [".co.za"], "Egypt": [".com.eg"], "Argentina": [".com.ar"],
      "Colombia": [".com.co"], "Chile": [".cl"], "New Zealand": [".co.nz"], "Luxembourg": [".lu"], "Croatia": [".hr"], "Ukraine": [".ua"],
      "Indonesia": [".co.id"], "Vietnam": [".vn"], "China": [".cn"], "United Arab Emirates": [".ae"], "Saudi Arabia": [".com.sa"]}
TLDS = [".com", ".ai", ".io", ".co", ".app", ".tech", ".dev", ".health", ".bio", ".energy", ".xyz", ".so", ".inc"]
PRE = ["get", "try", "use", "join", "go", "hello", "we", "my"]
SUF = ["hq", "app", "ai", "labs", "tech", "io", "health", "bio", "hub", "group", "global"]
LEGAL = re.compile(r'\s+(inc|ltd|limited|gmbh|ab|sa|bv|ag|oy|as|llc|plc|sas|srl|nv|co)\.?$', re.I)


def norm(s): return re.sub(r'[^a-z0-9]', '', (s or '').lower())
def host_of(u):
    h = (urlparse(u if '//' in u else '//' + u).hostname or '').lower()
    return h[4:] if h.startswith('www.') else h
def is_media(h): return (not h) or any(m in h for m in MEDIA)
def load(p, default):
    try: return json.load(open(p))
    except Exception: return default
def save(p, o):
    tmp = p + ".tmp"
    json.dump(o, open(tmp, "w"), ensure_ascii=False, indent=1); os.replace(tmp, p)

WORDS = set()
if os.path.exists("/usr/share/dict/words"):
    WORDS = {w.strip().lower() for w in open("/usr/share/dict/words", errors="ignore")}

async def get(sess, url, limit=300_000, timeout=8):
    try:
        async with sess.get(url, headers=UA, timeout=aiohttp.ClientTimeout(total=timeout), allow_redirects=True, ssl=False) as r:
            body = await r.content.read(limit)
            return r.status, str(r.url), r.headers.get("content-type", ""), body
    except Exception:
        return None, url, "", b""

# ---------------------------------------------------------------- fetch
def make_logo(body):
    """bytes -> (128x128 RGBA image, source width) or None"""
    try:
        im = Image.open(io.BytesIO(body))
        if im.format == "ICO":
            sizes = im.info.get("sizes") or {im.size}
            im.size = max(sizes); im.load()
        im.load()
        im = im.convert("RGBA")
    except Exception:
        return None
    w, h = im.size
    if max(w, h) < 48 or min(w, h) < 40: return None
    if im.getchannel("A").getextrema()[1] == 0: return None
    cols = im.getcolors(2)
    if cols is not None and len(cols) == 1: return None
    s = 128 / max(w, h)
    nw, nh = max(1, round(w * s)), max(1, round(h * s))
    im2 = im.resize((nw, nh), Image.LANCZOS)
    out = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    out.paste(im2, ((128 - nw) // 2, (128 - nh) // 2))
    # one flat colour filling its own box is a blank tile, not a logo (cesiumastro.com gave a plain black square)
    vis = out.getchannel("A").point(lambda v: 255 if v > 32 else 0); bx = vis.getbbox()
    px = [p[:3] for p in out.getdata() if p[3] > 32]
    if not bx or not px: return None
    if all(max(c[i] for c in px) - min(c[i] for c in px) <= 8 for i in range(3)) and len(px) >= 0.9 * (bx[2] - bx[0]) * (bx[3] - bx[1]):
        return None
    return out, max(w, h)

def icon_links(html, base):
    res = []
    for m in re.finditer(r'<link\b[^>]*>', html, re.I):
        tag = m.group(0)
        rel = re.search(r'rel\s*=\s*["\']([^"\']+)["\']', tag, re.I)
        href = re.search(r'href\s*=\s*["\']([^"\']+)["\']', tag, re.I)
        if not rel or not href: continue
        rel = rel.group(1).lower()
        sz = re.search(r'sizes\s*=\s*["\'](\d+)x(\d+)', tag, re.I)
        size = int(sz.group(1)) if sz else 0
        u = urljoin(base, href.group(1).strip())
        if u.lower().split("?")[0].endswith(".svg"): continue
        if "apple-touch-icon" in rel: res.append(("apple-touch-icon", size or 180, u))
        elif "icon" in rel and size >= 96: res.append(("icon", size, u))
    res.sort(key=lambda t: (t[0] != "apple-touch-icon", -t[1]))
    return res

async def fetch_one(sess, dom):
    cands = []
    st, final, ct, body = await get(sess, "https://" + dom + "/")
    if st is None: st, final, ct, body = await get(sess, "http://" + dom + "/")
    if st == 200 and body:
        html = body.decode("utf-8", "ignore")
        cands += icon_links(html, final)
    cands.append(("apple-touch-icon", 0, f"https://{dom}/apple-touch-icon.png"))
    cands.append(("google", 0, f"https://t3.gstatic.com/faviconV2?client=SOCIAL&type=FAVICON&fallback_opts=TYPE,SIZE,URL&url=https://{dom}&size=128"))
    cands.append(("favicon", 0, f"https://{dom}/favicon.ico"))
    seen = set()
    for kind, _, u in cands:
        if u in seen: continue
        seen.add(u)
        st, _, ct, b = await get(sess, u, limit=2_000_000)
        if st != 200 or not b or b[:1] == b"<": continue
        r = make_logo(b)
        if r:
            return r[0], {"w": r[1], "from": kind}
    return None

async def run_fetch(domains, conc=30):
    logos = load(D("data", "logos.json"), {})
    os.makedirs(LOGOS, exist_ok=True)
    todo = [d for d in domains if not os.path.exists(os.path.join(LOGOS, d + ".webp"))]
    print(f"fetch: {len(domains)} domains, {len(todo)} to do", flush=True)
    sem = asyncio.Semaphore(conc); done = 0
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(limit=conc * 2, ssl=False)) as sess:
        async def w(d):
            nonlocal done
            async with sem:
                try: r = await fetch_one(sess, d)
                except Exception: r = None
            if r:
                r[0].save(os.path.join(LOGOS, d + ".webp"), "WEBP", quality=90, method=4)
                logos[d] = r[1]
            done += 1
            if done % 50 == 0:
                save(D("data", "logos.json"), logos); print(f"  {done}/{len(todo)}", flush=True)
        await asyncio.gather(*[w(d) for d in todo])
    # keep logos.json consistent with files on disk
    save(D("data", "logos.json"), {d: v for d, v in logos.items() if os.path.exists(os.path.join(LOGOS, d + ".webp"))})
    print("fetch done", flush=True)

def rounds(): return json.load(open(D("docs", "rounds.json")))["rounds"]

def trusted():
    out = set()
    for r in rounds():
        for x in r.get("x") or []:
            if x.get("n") == "Company website":
                h = host_of(x["u"])
                if not is_media(h): out.add(h)
    return sorted(out)

def all_domains():
    s = set(trusted())
    for f in ("domains.json", "investor_domains.json"):
        for v in load(D("data", f), {}).values():
            if v.get("ok") is not False: s.add(v["dom"])  # a guess the review turned down is never shown, so its logo is not fetched
    return sorted(s)

# ---------------------------------------------------------------- discover
def keywords(w):
    ws = {x for x in re.findall(r"[a-z]{5,}", (w or "").lower()) if x not in STOP}
    return sorted(ws)

def meta(html):
    t = re.search(r'<title[^>]*>(.*?)</title>', html, re.I | re.S)
    title = re.sub(r'\s+', ' ', t.group(1)).strip() if t else ""
    def og(p):
        m = re.search(r'<meta[^>]+(?:property|name)\s*=\s*["\']%s["\'][^>]*>' % p, html, re.I)
        if not m: return ""
        c = re.search(r'content\s*=\s*["\']([^"\']*)', m.group(0), re.I)
        return c.group(1) if c else ""
    desc = og("description") or og("og:description")
    names = [title, og("og:site_name"), og("og:title")]
    text = re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', html, flags=re.S | re.I)
    text = re.sub(r'<[^>]+>', ' ', text)[:30000]
    return title, names, desc, text

def candidates(name, slug, country):
    base = [slug + t for t in TLDS] + [slug + c for c in CC.get(country, [])]
    aff = []
    for p in PRE: aff += [p + slug + t for t in (".com", ".ai", ".io")]
    for s in SUF: aff += [slug + s + t for t in (".com", ".ai", ".io")]
    hy = re.sub(r'[^a-z0-9]+', '-', LEGAL.sub('', name).lower()).strip('-')
    if '-' in hy: aff += [hy + t for t in (".com", ".ai", ".io")]
    return base, aff

async def check(sess, dom, name, slug, kws, need, investor=False):
    st, final, ct, body = await get(sess, "https://" + dom + "/")
    if st is None: st, final, ct, body = await get(sess, "http://" + dom + "/")
    if st != 200 or not body: return None
    if slug not in norm(host_of(final)): return None
    html = body.decode("utf-8", "ignore")
    title, names, desc, text = meta(html)
    nn = norm(LEGAL.sub('', name))
    if not any(nn and nn in norm(x) for x in names): return None
    blob = (title + " " + desc + " " + text)
    if PARKED.search(title + " " + blob[:3000]): return None
    low = blob.lower()
    if investor:
        hits = [k for k in ("venture", "capital", "invest", "fund", "portfolio", "accelerator", "angels", "partners") if k in low]
        if not hits: return None
    else:
        hits = [k for k in kws if k in low]
        if len(hits) < need: return None
    return {"dom": host_of(final) if host_of(final) == dom or host_of(final).endswith("." + dom) else dom, "title": title[:120], "hits": hits[:8]}

async def guess(sess, name, country, w, investor=False):
    slug = norm(LEGAL.sub('', name))
    if len(slug) < 3: return None
    kws = keywords(w)
    need = 3 if (len(slug) < 5 or slug in WORDS) else 2
    base, aff = candidates(name, slug, country)
    for group in (base, aff):
        res = await asyncio.gather(*[check(sess, d, name, slug, kws, need, investor) for d in dict.fromkeys(group)])
        res = [r for r in res if r]
        if res:
            r = max(res, key=lambda r: len(r["hits"]))
            r["how"] = "guess"; return r
    return None

def link_match(slug, h):
    first = h.split(".")[0]
    f = first.replace("-", "")
    if f == slug: return True
    return any(f == p + slug for p in PRE) or any(f == slug + s for s in SUF)

async def run_discover(conc=30, limit=None):
    R = rounds()
    arts = {a["link"]: a.get("links") or [] for a in load(D("data", "articles.json"), [])}
    have = set()
    for r in R:
        if any(x.get("n") == "Company website" for x in r.get("x") or []): have.add(r["c"])
    out = load(D("data", "domains.json"), {})
    comps = {}
    for r in R:
        c = r["c"]
        if c in have or c in out or c in comps or len(norm(c)) < 3: continue
        comps[c] = r
    # article-link evidence first
    todo = []
    for c, r in comps.items():
        slug = norm(LEGAL.sub('', c)); art_host = host_of(r.get("u") or "")
        found = None
        for u in arts.get(r.get("u"), []):
            h = host_of(u)
            if is_media(h) or h == art_host: continue
            if link_match(slug, h):
                found = h; break
        if found: out[c] = {"dom": found, "how": "article-link", "title": "", "hits": []}
        else: todo.append(c)
    print(f"discover: {len(comps)} companies, {len(out)} by article-link, {len(todo)} to guess", flush=True)
    save(D("data", "domains.json"), out)
    sem = asyncio.Semaphore(conc); n = 0
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(limit=150, ssl=False)) as sess:
        async def one(c):
            nonlocal n
            async with sem:
                r = comps[c]
                try: g = await guess(sess, c, r.get("co"), r.get("w"))
                except Exception: g = None
            if g: out[c] = g
            n += 1
            if n % 40 == 0: save(D("data", "domains.json"), out); print(f"  {n}/{len(todo)} guessed, {sum(1 for v in out.values() if v['how']=='guess')} hits", flush=True)
        await asyncio.gather(*[one(c) for c in (todo[:limit] if limit else todo)])
    save(D("data", "domains.json"), out); print("discover done", flush=True)

async def run_investors(conc=30, top=150):
    cnt = Counter()
    for r in rounds():
        for v in r.get("v") or []: cnt[v] += 1
    out = load(D("data", "investor_domains.json"), {})
    names = [n for n, _ in cnt.most_common(top)]
    todo = [n for n in names if n not in out and len(norm(n)) >= 3]
    print(f"investors: {len(todo)} to guess", flush=True)
    sem = asyncio.Semaphore(conc)
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(limit=150, ssl=False)) as sess:
        async def one(n):
            async with sem:
                try: g = await guess(sess, n, None, "", investor=True)
                except Exception: g = None
            if g: out[n] = g
        await asyncio.gather(*[one(n) for n in todo])
    save(D("data", "investor_domains.json"), out); print(f"investors found {len(out)}", flush=True)

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    if cmd == "trusted": asyncio.run(run_fetch(trusted()))
    elif cmd == "discover": asyncio.run(run_discover())
    elif cmd == "investors": asyncio.run(run_investors())
    elif cmd == "fetch": asyncio.run(run_fetch(all_domains()))
    elif cmd == "all":
        asyncio.run(run_fetch(trusted())); asyncio.run(run_discover()); asyncio.run(run_investors()); asyncio.run(run_fetch(all_domains()))
