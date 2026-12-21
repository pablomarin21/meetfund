"""Builds the public site in docs/ from the data in data/.

Inputs (all committed):
  data/articles.json   one row per funding article: source, title, link, date, tags, outbound links and the money amounts in its text
  data/extracted.json  the rounds read from each article (company, amount, currency, stage, investors...), see pipeline/EXTRACT.md
  data/what_i18n.json  the one-line company description in es, fr, de, it, pt
  data/geo_cities.json coordinates of each (city, country)
  data/fx.json         ECB euro reference rates, to convert amounts
Checks every extracted amount against the amounts in the article, converts it to euros, cleans investor names, merges spellings,
merges the same round reported by several sources, attaches the sources, and writes docs/rounds.json, docs/w/<lang>.json,
docs/geo.json and one page per language.
Run: python3 -I build.py [--geo N]   (N = most new cities to look up, default 40)
"""
import json, re, collections, unicodedata, os, sys, datetime, shutil
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
D, OUT, SRC = os.path.join(ROOT, 'data'), os.path.join(ROOT, 'docs'), os.path.join(ROOT, 'src')
SITE = 'https://pablomarin21.github.io/raised/'
LANGS = ['en', 'es', 'fr', 'de', 'it', 'pt']
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
from amounts import amounts  # noqa: E402
from money import money  # noqa: E402
from world import WORLD, country  # noqa: E402
from fetch_new import NAME, MULTI  # noqa: E402
import fx  # noqa: E402

raw = {x['id']: x for x in json.load(open(os.path.join(D, 'articles.json')))}
ext = json.load(open(os.path.join(D, 'extracted.json')))
log = []
try:
    fx.update()
except Exception as ex:  # never block the build on the rates service
    print('exchange rates not updated:', ex)

def slug(s):
    s = unicodedata.normalize('NFD', s).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '', s)

def title_amount(t):
    a = amounts(t)
    return a[0] if a else None

def title_stage(t):
    t = t.lower()
    for pat, st in [(r'pre-?seed', 'Pre-seed'), (r'\bseed\b', 'Seed'), (r'series a\b', 'Series A'), (r'series b\b', 'Series B'),
                    (r'series c\b', 'Series C'), (r'series [d-h]\b', 'Series D+'), (r'venture debt|debt financing', 'Debt')]:
        if re.search(pat, t):
            return st
    return None

TAG = {'UK': 'United Kingdom', 'Netherland': 'Netherlands'}
SECTORS = ["AI & data", "B2B software", "Fintech", "Health & medtech", "Biotech & pharma", "Energy & climate", "Mobility & logistics",
           "Defence & security", "Cybersecurity", "Space", "Quantum & semiconductors", "Robotics & hardware", "Agrifood",
           "Proptech & construction", "Consumer & commerce", "Edtech & HR", "Legal & govtech", "Industrial & materials", "Other"]
STAGES = ['Pre-seed', 'Seed', 'Series A', 'Series B', 'Series C', 'Series D+', 'Growth', 'Debt', 'Grant', 'Undisclosed']
GENERIC = re.compile(r'^(existing|other|several|various|undisclosed|a group of|unnamed|notable|individual|high-net|its existing|returning|industry business)\b'
                     r'|^(angels|investors|business angels|angel investors|family offices?|private investors|strategic investors)$'
                     r'|^(existing|new|other|current) (investors|backers|shareholders)$', re.I)
PREFIX = re.compile(r'^(the |existing investors? |new investors? |investors? |lead investor |US-based |UK-based |London-based |'
                    r'(?:[A-Z][a-z]+-based )|(?:Swedish|German|French|Dutch|Danish|Finnish|Swiss|Spanish|Italian|British|Irish|US|American|'
                    r'Belgian|Norwegian|Austrian|Polish|Portuguese|Estonian|Japanese|Chinese|European|Nordic|Luxembourg|Icelandic|Lithuanian|'
                    r'Indian|Canadian|Brazilian|Mexican|Nigerian|Kenyan|Egyptian|Saudi|Emirati|Australian|Singaporean|Korean|Israeli)'
                    r' (?:VC|VC firm|venture capital firm|investor|investment firm|fund|growth investor|deeptech investor|firm) )', re.I)
MEDIA = ('linkedin', 'lnkd.in', 'twitter', 'x.com', 'youtube', 'gov.uk', 'europa.eu', 'oecd', 'dealroom', 'crunchbase', 'techcrunch',
         'sifted', 'bloomberg', 'reuters', 'ft.com', 'nvidia', 'bcg.com', 'investeurope', 'esa.int', 'wikipedia', 'chatgpt', 'google',
         'alleywatch', 'latamlist', 'techcabal', 'disrupt-africa', 'inc42', 'betakit', 'startupdaily', 'wamda', 'pandaily', 'entrackr',
         'facebook', 'instagram', 'apple.com', 'wsj.com', 'cnbc', 'forbes', 'businessinsider', 'axios', 'pitchbook')

def clean_inv(n):
    n = re.sub(r'\s+', ' ', n).strip(' .,;')
    for _ in range(2):
        n = PREFIX.sub('', n).strip()
    n = re.sub(r'\s*\((?:lead|co-lead|existing|new)\)$', '', n, flags=re.I)
    n = re.sub(r'^(and|as well as|plus) ', '', n, flags=re.I)
    return n.strip(' .,;')

LOCAL_DOLLAR = ('AUD', 'CAD', 'NZD', 'SGD', 'HKD', 'MXN')


def rid(i, n):
    """The public id of a round: the article id, or for the 2nd, 3rd... round of a list article, a number of its own."""
    return i if not n else 1_000_000 + i * 100 + n

# checked by hand against the article (the title's figure is not the new money)
OVERRIDE = {
    217: dict(a=None, at=None, s='Undisclosed'),  # QuoIntelligence: undisclosed follow-on; the €7.3M Series A was in April 2026
    380: dict(a=None, at=None, s='Seed'),          # Aeon: Seed extension of undisclosed size; €12M is the Seed total since 2025
    368: dict(a=8600000, at='about €8.6M new money; Series A now €43M'),  # Isometric: EU-Startups' estimate of the new money
}

MULTI_IDS = {x['id'] for x in ext if (x.get('n') or 0) > 0}
rows = []
for e in ext:
    r = raw.get(e.get('id'))
    if not r or e.get('kind') not in ('round', 'fund', 'grant') or not (e.get('company') or '').strip():
        continue
    t = r['title']
    n = e.get('n') or 0
    multi = n > 0 or e['id'] in MULTI_IDS or bool(MULTI.search(t))
    if 'amount_eur' in e:  # EU-Startups rows read before amounts carried their currency: euros, checked against the title
        a = e.get('amount_eur')
        if not isinstance(a, (int, float)) or a <= 0:
            a = None
        ta = title_amount(t)
        body = r.get('amts') or []
        stated = a and any(abs(a - b) / b < 0.006 for b in body + amounts(t))
        if ta and a and not stated and abs(a - ta) / ta > 0.02:
            log.append(f"amount {e['company']}: extracted {a} -> title {ta}")
            a = ta
        elif a and ta and abs(a - ta) / ta > 0.02:
            log.append(f"amount kept {e['company']}: {a} (title says {ta}; the article body states {a})")
    else:
        a, cur = e.get('amount'), e.get('currency')
        if not isinstance(a, (int, float)) or a <= 0 or not cur:
            a = None
        if a is not None:
            said = [(c, v) for c, v in (r.get('money') or [])] + money(t)
            # a bare "$" is read as USD by money(); Australian or Canadian sources mean their own dollar by it
            if not any((c == cur or (c == 'USD' and cur in LOCAL_DOLLAR)) and abs(a - v) / v < 0.011 for c, v in said):
                log.append(f"amount dropped {e['company']}: {a} {cur} is not in the article ({said[:4]})")
                a = None
            else:
                eur = fx.to_eur(a, cur, r['date'])
                if eur is None:
                    log.append(f"amount not converted {e['company']}: no euro rate for {cur}")
                a = eur
    if a is not None:
        a = round(float(a))
    st = e.get('stage') if e.get('stage') in STAGES else 'Undisclosed'
    ts = None if multi else title_stage(t)
    if ts and st != ts and e['kind'] == 'round':
        if st in ('Undisclosed', 'Growth') or (st == 'Seed' and ts == 'Pre-seed'):
            log.append(f"stage {e['company']}: {st} -> {ts}")
            st = ts
    if e['kind'] == 'grant':
        st = 'Grant'
    if e['kind'] == 'fund':
        st = 'Undisclosed'
    co = country(TAG.get((e.get('country') or '').strip(), (e.get('country') or '').strip()))
    if not co and r.get('src', 'eus') == 'eus':
        tags = [c.replace('-Startups', '').replace(' Startups', '') for c in r['cats'] if c.endswith('Startups')]
        if tags:
            co = country(TAG.get(tags[0], tags[0]))
    ci = (e.get('city') or '').strip() or None
    if ci and (ci.lower() in ('uk', 'europe', 'usa', 'us') or (co and ci.lower() == co.lower())):
        ci = None
    se = e.get('sector') if e.get('sector') in SECTORS else 'Other'
    inv, seen = [], set()
    for x in (e.get('investors') or []) + (e.get('lead_investors') or []):
        if not isinstance(x, str):
            continue
        x = clean_inv(x)
        if not x or len(x) < 2 or GENERIC.search(x) or slug(x) == slug(e['company']) or slug(x) in seen:
            continue
        seen.add(slug(x)); inv.append(x)
    leads = []
    for x in e.get('lead_investors') or []:
        if not isinstance(x, str):
            continue
        x = clean_inv(x)
        if x and slug(x) in seen and not GENERIC.search(x):
            leads.append(next(y for y in inv if slug(y) == slug(x)))
    # sources: the company's own site and release, if the article links them
    xs = []
    ck = slug(e['company'])[:6]
    for l in [] if multi else r.get('links', []):
        host = urlparse(l).netloc.lower().replace('www.', '')
        if not host or any(m in host for m in MEDIA):
            continue
        if ck and len(ck) >= 3 and ck[:4] in slug(host):
            path = urlparse(l).path.lower()
            kind = 'Official release' if re.search(r'press|news|blog|announc|media|insight', path) else 'Company website'
            u = l.split('?utm')[0]
            if not any(s['u'] == u for s in xs) and not any(s['n'] == kind == 'Company website' for s in xs):
                xs.append({'n': kind, 'u': u})
    xs.sort(key=lambda s: s['n'] != 'Official release')
    f = e.get('founded')
    rows.append(dict(i=rid(r['id'], n), k=e['kind'], c=e['company'].strip(), d=r['date'], a=a, at=e.get('amount_text'), s=st, se=se,
                     ci=ci, co=co, f=f if isinstance(f, int) and 1950 < f <= datetime.date.today().year else None,
                     l=leads, v=inv, w=(e.get('what') or '').strip(), u=r['link'], t=t, x=xs[:2], src=NAME.get(r.get('src', 'eus'), 'EU-Startups'),
                     _w=f"{r['id']}" if not n else f"{r['id']}.{n}"))
    if not n:
        rows[-1].update(OVERRIDE.get(r['id'], {}))

# merge investor spellings: same slug, or one slug is the other plus a generic suffix
SUF = ('capital', 'ventures', 'venturecapital', 'partners', 'vc', 'investments', 'group', 'management', 'gmbh', 'ltd', 'ab', 'bv', 'sa', 'sgr', 'llc', 'inc')
def base(s):
    for suf in SUF:
        if s.endswith(suf) and len(s) - len(suf) >= 4:
            return s[:-len(suf)]
    return s
forms = collections.defaultdict(collections.Counter)
for r in rows:
    for x in r['v']:
        forms[base(slug(x))][x] += 1
canon = {}
for b, c in forms.items():
    best = max(c.items(), key=lambda kv: (kv[1], len(kv[0])))[0]
    for x in c:
        canon[x] = best
        if x != best:
            log.append(f'investor merge: {x} -> {best}')
for r in rows:
    r['v'] = list(dict.fromkeys(canon.get(x, x) for x in r['v']))
    r['l'] = list(dict.fromkeys(canon.get(x, x) for x in r['l']))

# one round reported by several sources (or twice by one): same company within 21 days, amounts that agree
rows.sort(key=lambda r: (r['d'], r['i']))
out, by = [], collections.defaultdict(list)
def agree(a, b):
    return a is None or b is None or abs(a - b) / max(a, b) < 0.12
for r in rows:
    k = slug(r['c'])
    hit = next((o for o in by[k] if o['k'] == r['k'] and abs((datetime.date.fromisoformat(r['d']) - datetime.date.fromisoformat(o['d'])).days) <= 21
                and agree(o['a'], r['a'])), None) if len(k) >= 3 else None
    if hit:
        log.append(f"same round: {r['c']} {r['d']} ({r['src']}) merged into {hit['d']} ({hit['src']})")
        if r['u'] != hit['u'] and not any(m['u'] == r['u'] for m in hit.get('m', [])):
            hit.setdefault('m', []).append({'t': r['src'], 'u': r['u']})
        for f in ('a', 'at', 'ci', 'co', 'f', 'w'):
            if not hit.get(f) and r.get(f):
                hit[f] = r[f]
                if f == 'a':
                    hit['at'] = r['at']
        if hit['s'] == 'Undisclosed' and r['s'] != 'Undisclosed':
            hit['s'] = r['s']
        hit['v'] = list(dict.fromkeys(hit['v'] + r['v']))
        hit['l'] = list(dict.fromkeys(hit['l'] + r['l']))
        hit['x'] = (hit['x'] + [x for x in r['x'] if x not in hit['x']])[:2]
        continue
    by[k].append(r); out.append(r)

# coordinates for the globe (new cities are looked up, at most --geo a run)
from geocode import fill  # noqa: E402
pairs = sorted({(r['ci'], r['co']) for r in out if r['ci'] and r['co']})
try:
    geo = fill(pairs, int(sys.argv[sys.argv.index('--geo') + 1]) if '--geo' in sys.argv else 40)
except Exception as ex:  # never block the build on the geocoder
    print('geocoder skipped:', ex)
    geo = json.load(open(os.path.join(D, 'geo_cities.json')))

nogeo = sorted(k for k in {f'{a}|{b}' for a, b in pairs} if not geo.get(k))
if nogeo:
    print(f'{len(nogeo)} cities without coordinates yet (looked up on later builds, or add them to data/geo_cities.json as [lat, lng])')

wi = json.load(open(os.path.join(D, 'what_i18n.json')))
wkeys = {}
for r in out:
    wkeys[str(r['i'])] = r.pop('_w')
dates = [r['d'] for r in out]
built = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
srcs = collections.Counter(r['src'] for r in out)
# a face for every company: the site its article links (or one found with evidence by pipeline/logos.py), and whether we hold the logo file
def _json(name):
    try:
        return json.load(open(os.path.join(D, name)))
    except Exception:
        return {}
_dom, _idom = _json('domains.json'), _json('investor_domains.json')
_dom = {k: v for k, v in _dom.items() if isinstance(v, dict) and v.get('ok', v.get('how') != 'guess')}  # guesses need the review's yes
_idom = {k: v for k, v in _idom.items() if isinstance(v, dict) and v.get('ok', False)}
_has = lambda d: bool(d) and os.path.exists(os.path.join(OUT, 'logos', d + '.webp'))
for r in out:
    d = next((urlparse(x['u']).netloc.lower() for x in r.get('x') or [] if x['n'] == 'Company website'), '') or (_dom.get(r['c']) or {}).get('dom', '')
    d = d[4:] if d.startswith('www.') else d
    if d:
        r['dm'] = d
        if _has(d):
            r['lg'] = 1
il = {n: v['dom'] for n, v in _idom.items() if isinstance(v, dict) and _has(v.get('dom'))}
print('with site', sum(1 for r in out if r.get('dm')), 'with logo', sum(1 for r in out if r.get('lg')), 'investor logos', len(il))
res = dict(since=min(dates), updated=max(dates), built=built, rounds=out, il=il, sources=dict(srcs.most_common()),
           notes='Amounts in other currencies are converted to euros at the ECB reference rate of the day the round was reported.')
os.makedirs(os.path.join(OUT, 'w'), exist_ok=True)
json.dump(res, open(os.path.join(OUT, 'rounds.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
keys = {f'{a}|{b}' for a, b in pairs}
json.dump({k: v for k, v in geo.items() if v and k in keys}, open(os.path.join(OUT, 'geo.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
for lg in LANGS[1:]:
    json.dump({i: wi[k][lg] for i, k in wkeys.items() if k in wi and wi[k].get(lg)}, open(os.path.join(OUT, 'w', lg + '.json'), 'w'),
              ensure_ascii=False, separators=(',', ':'))

# pages: one per language, same app; the language comes from the folder
TITLE = {'en': 'Raised · Startups meet investors. Funding rounds worldwide, sourced', 'es': 'Raised · Startups e inversores se encuentran. Rondas con fuente',
         'fr': 'Raised · Startups et investisseurs se rencontrent. Levées sourcées', 'de': 'Raised · Startups treffen Investoren. Finanzierungsrunden mit Quelle',
         'it': 'Raised · Startup e investitori si incontrano. Round con le fonti', 'pt': 'Raised · Startups e investidores encontram-se. Rondas com fonte'}
DESC = {'en': 'Investors set sector, stage, region and minimum ticket and see the startups that fit; founders see the investors that fit them. Behind it, startup funding rounds from around the world, each with its source. Updated daily.',
        'es': 'El inversor pone sector, fase, región y ticket mínimo y ve las startups que encajan; el fundador ve los inversores que encajan con él. Detrás, rondas de startups de todo el mundo, cada una con su fuente. Se actualiza a diario.',
        'fr': 'L’investisseur indique secteur, stade, région et ticket minimum et voit les startups qui correspondent ; le fondateur voit les investisseurs qui lui correspondent. Derrière, les levées de fonds du monde entier, chacune avec sa source. Mis à jour chaque jour.',
        'de': 'Investoren legen Sektor, Phase, Region und Mindestticket fest und sehen passende Startups; Gründer sehen die Investoren, die zu ihnen passen. Dahinter: Finanzierungsrunden aus aller Welt, jede mit Quelle. Täglich aktualisiert.',
        'it': 'L’investitore indica settore, fase, regione e ticket minimo e vede le startup in linea; il founder vede gli investitori in linea con lui. Dietro, i round delle startup di tutto il mondo, ognuno con la sua fonte. Aggiornato ogni giorno.',
        'pt': 'O investidor indica setor, fase, região e ticket mínimo e vê as startups que encaixam; o fundador vê os investidores que encaixam consigo. Por trás, rondas de startups de todo o mundo, cada uma com a sua fonte. Atualizado diariamente.'}
tpl = open(os.path.join(SRC, 'index.html')).read()
alt = ''.join(f'<link rel="alternate" hreflang="{lg}" href="{SITE}{"" if lg == "en" else lg + "/"}">' for lg in LANGS) + \
      f'<link rel="alternate" hreflang="x-default" href="{SITE}">'
for lg in LANGS:
    page = (tpl.replace('%LANG%', lg).replace('%PATHLANG%', '' if lg == 'en' else lg).replace('%ROOT%', '' if lg == 'en' else '../')
            .replace('%TITLE%', TITLE[lg]).replace('%DESC%', DESC[lg]).replace('%ALT%', alt)
            .replace('%URL%', SITE + ('' if lg == 'en' else lg + '/')))
    d = OUT if lg == 'en' else os.path.join(OUT, lg)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, 'index.html'), 'w').write(page)
i18n = open(os.path.join(SRC, 'i18n.js')).read()
assert '/*WORLD*/[]' in i18n, 'src/i18n.js lost its /*WORLD*/[] placeholder'
open(os.path.join(OUT, 'i18n.js'), 'w').write(i18n.replace('/*WORLD*/[]', json.dumps(WORLD, ensure_ascii=False, separators=(',', ':'))))
shutil.copy(os.path.join(SRC, 'globe.js'), os.path.join(OUT, 'globe.js'))
open(os.path.join(OUT, '.nojekyll'), 'w').write('')
open(os.path.join(OUT, 'robots.txt'), 'w').write(f'User-agent: *\nAllow: /\nSitemap: {SITE}sitemap.xml\n')
today = datetime.date.today().isoformat()
open(os.path.join(OUT, 'sitemap.xml'), 'w').write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
    ''.join(f'<url><loc>{SITE}{"" if lg == "en" else lg + "/"}</loc><lastmod>{today}</lastmod><changefreq>daily</changefreq></url>\n' for lg in LANGS) + '</urlset>\n')

c = collections.Counter(r['k'] for r in out)
reg = collections.Counter(next((w[3] for w in WORLD if w[0] == r['co']), '?') for r in out)
print('rows', len(out), dict(c), 'since', res['since'], 'updated', res['updated'], 'built', built)
print('regions', dict(reg.most_common()), '| sources', dict(srcs.most_common()))
print('with amount', sum(1 for r in out if r['a']), 'with investors', sum(1 for r in out if r['v']), 'with leads', sum(1 for r in out if r['l']),
      'with company source', sum(1 for r in out if r['x']), 'with 2+ sources', sum(1 for r in out if r.get('m')), 'cities', len(pairs),
      'missing translations', sum(1 for k in wkeys.values() if k not in wi))
if '-v' in sys.argv:
    print('\n'.join(log))
print('log lines', len(log), '| amounts dropped', sum(1 for x in log if x.startswith('amount dropped')))
