"""Builds the public site in docs/ from the data in data/.

Inputs (all committed):
  data/articles.json   one row per EU-Startups funding article: title, link, date, tags, outbound links and the euro amounts found in its body
  data/extracted.json  the fields read from each article (company, amount, stage, investors...), see pipeline/EXTRACT.md
  data/what_i18n.json  the one-line company description in es, fr, de, it, pt
  data/geo_cities.json coordinates of each (city, country)
Checks every extracted amount and stage against the article title and body amounts, cleans investor names, merges spellings,
attaches the sources, and writes docs/rounds.json, docs/w/<lang>.json, docs/geo.json and one page per language.
Run: python3 -I build.py
"""
import json, re, collections, unicodedata, os, sys, datetime, shutil
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
D, OUT, SRC = os.path.join(ROOT, 'data'), os.path.join(ROOT, 'docs'), os.path.join(ROOT, 'src')
SITE = 'https://pablomarin21.github.io/raised-europe/'
LANGS = ['en', 'es', 'fr', 'de', 'it', 'pt']
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
from amounts import amounts  # noqa: E402

raw = {x['id']: x for x in json.load(open(os.path.join(D, 'articles.json')))}
ext = json.load(open(os.path.join(D, 'extracted.json')))
log = []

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

COUNTRY = {'uk': 'United Kingdom', 'u.k.': 'United Kingdom', 'england': 'United Kingdom', 'scotland': 'United Kingdom', 'wales': 'United Kingdom',
           'great britain': 'United Kingdom', 'britain': 'United Kingdom', 'the netherlands': 'Netherlands', 'holland': 'Netherlands',
           'czech republic': 'Czechia', 'the uk': 'United Kingdom', 'northern ireland': 'United Kingdom', 'usa': 'United States', 'us': 'United States',
           'the united states': 'United States', 'türkiye': 'Turkey', 'turkiye': 'Turkey'}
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
                    r'Belgian|Norwegian|Austrian|Polish|Portuguese|Estonian|Japanese|Chinese|European|Nordic|Luxembourg|Icelandic|Lithuanian)'
                    r' (?:VC|VC firm|venture capital firm|investor|investment firm|fund|growth investor|deeptech investor|firm) )', re.I)
MEDIA = ('linkedin', 'lnkd.in', 'twitter', 'x.com', 'youtube', 'gov.uk', 'europa.eu', 'oecd', 'dealroom', 'crunchbase', 'techcrunch',
         'sifted', 'bloomberg', 'reuters', 'ft.com', 'nvidia', 'bcg.com', 'investeurope', 'esa.int', 'wikipedia', 'chatgpt', 'google')

def clean_inv(n):
    n = re.sub(r'\s+', ' ', n).strip(' .,;')
    for _ in range(2):
        n = PREFIX.sub('', n).strip()
    n = re.sub(r'\s*\((?:lead|co-lead|existing|new)\)$', '', n, flags=re.I)
    n = re.sub(r'^(and|as well as|plus) ', '', n, flags=re.I)
    return n.strip(' .,;')

# checked by hand against the article (the title's figure is not the new money)
OVERRIDE = {
    217: dict(a=None, at=None, s='Undisclosed'),  # QuoIntelligence: undisclosed follow-on; the €7.3M Series A was in April 2026
    380: dict(a=None, at=None, s='Seed'),          # Aeon: Seed extension of undisclosed size; €12M is the Seed total since 2025
    368: dict(a=8600000, at='about €8.6M new money; Series A now €43M'),  # Isometric: EU-Startups' estimate of the new money
}

rows = []
for e in ext:
    r = raw.get(e.get('id'))
    if not r or e.get('kind') not in ('round', 'fund', 'grant') or not (e.get('company') or '').strip():
        continue
    if re.search(r'weekly funding round-up', r['title'], re.I):
        continue
    t = r['title']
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
    if a is not None:
        a = round(float(a))
    st = e.get('stage') if e.get('stage') in STAGES else 'Undisclosed'
    ts = title_stage(t)
    if ts and st != ts and e['kind'] == 'round':
        if st in ('Undisclosed', 'Growth') or (st == 'Seed' and ts == 'Pre-seed'):
            log.append(f"stage {e['company']}: {st} -> {ts}")
            st = ts
    if e['kind'] == 'grant':
        st = 'Grant'
    if e['kind'] == 'fund':
        st = 'Undisclosed'
    co = (e.get('country') or '').strip()
    co = COUNTRY.get(co.lower(), co)
    if not co:
        tags = [c.replace('-Startups', '').replace(' Startups', '') for c in r['cats'] if c.endswith('Startups')]
        if tags:
            co = TAG.get(tags[0], tags[0])
    ci = (e.get('city') or '').strip() or None
    if ci and ci.lower() in ('uk', 'europe', co.lower()):
        ci = None
    se = e.get('sector') if e.get('sector') in SECTORS else 'Other'
    inv, seen = [], set()
    for n in (e.get('investors') or []) + (e.get('lead_investors') or []):
        if not isinstance(n, str):
            continue
        n = clean_inv(n)
        if not n or len(n) < 2 or GENERIC.search(n) or slug(n) == slug(e['company']) or slug(n) in seen:
            continue
        seen.add(slug(n)); inv.append(n)
    leads = []
    for n in e.get('lead_investors') or []:
        if not isinstance(n, str):
            continue
        n = clean_inv(n)
        if n and slug(n) in seen and not GENERIC.search(n):
            leads.append(next(x for x in inv if slug(x) == slug(n)))
    # sources: the company's own site and release, if the article links them
    x = []
    ck = slug(e['company'])[:6]
    for l in r.get('links', []):
        host = urlparse(l).netloc.lower().replace('www.', '')
        if not host or any(m in host for m in MEDIA):
            continue
        if ck and len(ck) >= 3 and ck[:4] in slug(host):
            path = urlparse(l).path.lower()
            kind = 'Official release' if re.search(r'press|news|blog|announc|media|insight', path) else 'Company website'
            u = l.split('?utm')[0]
            if not any(s['u'] == u for s in x) and not any(s['n'] == kind == 'Company website' for s in x):
                x.append({'n': kind, 'u': u})
    x.sort(key=lambda s: s['n'] != 'Official release')
    f = e.get('founded')
    rows.append(dict(i=r['id'], k=e['kind'], c=e['company'].strip(), d=r['date'], a=a, at=e.get('amount_text'), s=st, se=se,
                     ci=ci, co=co or None, f=f if isinstance(f, int) and 1950 < f <= datetime.date.today().year else None,
                     l=leads, v=inv, w=(e.get('what') or '').strip(), u=r['link'], t=t, x=x[:2], src='EU-Startups'))
    rows[-1].update(OVERRIDE.get(r['id'], {}))

# merge investor spellings: same slug, or one slug is the other plus a generic suffix
SUF = ('capital', 'ventures', 'venturecapital', 'partners', 'vc', 'investments', 'group', 'management', 'gmbh', 'ltd', 'ab', 'bv', 'sa', 'sgr')
def base(s):
    for suf in SUF:
        if s.endswith(suf) and len(s) - len(suf) >= 4:
            return s[:-len(suf)]
    return s
forms = collections.defaultdict(collections.Counter)
for r in rows:
    for n in r['v']:
        forms[base(slug(n))][n] += 1
canon = {}
for b, c in forms.items():
    best = max(c.items(), key=lambda kv: (kv[1], len(kv[0])))[0]
    for n in c:
        canon[n] = best
        if n != best:
            log.append(f'investor merge: {n} -> {best}')
for r in rows:
    r['v'] = list(dict.fromkeys(canon.get(n, n) for n in r['v']))
    r['l'] = list(dict.fromkeys(canon.get(n, n) for n in r['l']))

# drop exact duplicates (same company, same amount, within 10 days)
rows.sort(key=lambda r: (r['d'], r['i']))
out, seen = [], {}
for r in rows:
    k = (slug(r['c']), r['a'])
    if k in seen and abs((datetime.date.fromisoformat(r['d']) - datetime.date.fromisoformat(seen[k]['d'])).days) <= 10:
        log.append(f"duplicate dropped: {r['c']} {r['d']}")
        continue
    seen[k] = r; out.append(r)

# coordinates for the globe (new cities are looked up, at most 40 a run)
from geocode import fill  # noqa: E402
pairs = sorted({(r['ci'], r['co']) for r in out if r['ci'] and r['co']})
try:
    geo = fill(pairs, 40)
except Exception as ex:  # never block the build on the geocoder
    print('geocoder skipped:', ex)
    geo = json.load(open(os.path.join(D, 'geo_cities.json')))

nogeo = sorted(k for k in {f'{a}|{b}' for a, b in pairs} if not geo.get(k))
if nogeo:
    print('cities without coordinates (add them to data/geo_cities.json as [lat, lng]):', ', '.join(nogeo))

dates = [r['d'] for r in out]
built = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
res = dict(since=min(dates), updated=max(dates), built=built, rounds=out,
           notes='Amounts reported in other currencies use the euro figure published by the source.')
os.makedirs(os.path.join(OUT, 'w'), exist_ok=True)
json.dump(res, open(os.path.join(OUT, 'rounds.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
keys = {f'{a}|{b}' for a, b in pairs}
json.dump({k: v for k, v in geo.items() if v and k in keys}, open(os.path.join(OUT, 'geo.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
wi = json.load(open(os.path.join(D, 'what_i18n.json')))
ids = {str(r['i']) for r in out}
for lg in LANGS[1:]:
    json.dump({k: v[lg] for k, v in wi.items() if k in ids and v.get(lg)}, open(os.path.join(OUT, 'w', lg + '.json'), 'w'),
              ensure_ascii=False, separators=(',', ':'))

# pages: one per language, same app; the language comes from the folder
TITLE = {'en': 'Raised · European startup rounds, with sources', 'es': 'Raised · Rondas de startups europeas, con fuente',
         'fr': 'Raised · Levées de fonds des startups européennes, avec sources', 'de': 'Raised · Finanzierungsrunden europäischer Startups, mit Quellen',
         'it': 'Raised · Round delle startup europee, con le fonti', 'pt': 'Raised · Rondas de startups europeias, com fonte'}
DESC = {'en': 'Every European startup funding round with its source: who raised, how much, at what stage and from which investors. A 3D globe, the most active investors, new funds and startups raising now. Updated daily.',
        'es': 'Cada ronda de financiación de startups europeas, con su fuente: quién levantó, cuánto, en qué fase y con qué inversores. Globo 3D, inversores más activos, fondos nuevos y startups que buscan inversión. Se actualiza a diario.',
        'fr': 'Chaque levée de fonds des startups européennes, avec sa source : qui a levé, combien, à quel stade et auprès de quels investisseurs. Globe 3D, investisseurs les plus actifs, nouveaux fonds et startups qui lèvent. Mis à jour chaque jour.',
        'de': 'Jede Finanzierungsrunde europäischer Startups mit Quelle: wer wie viel in welcher Phase von welchen Investoren erhalten hat. 3D-Globus, aktivste Investoren, neue Fonds und Startups, die Kapital suchen. Täglich aktualisiert.',
        'it': 'Ogni round di finanziamento delle startup europee, con la sua fonte: chi ha raccolto, quanto, in che fase e da quali investitori. Globo 3D, investitori più attivi, nuovi fondi e startup in raccolta. Aggiornato ogni giorno.',
        'pt': 'Cada ronda de financiamento de startups europeias, com a sua fonte: quem levantou, quanto, em que fase e com que investidores. Globo 3D, investidores mais ativos, novos fundos e startups à procura de investimento. Atualizado todos os dias.'}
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
for f in ('i18n.js', 'globe.js'):
    shutil.copy(os.path.join(SRC, f), os.path.join(OUT, f))
open(os.path.join(OUT, '.nojekyll'), 'w').write('')
open(os.path.join(OUT, 'robots.txt'), 'w').write(f'User-agent: *\nAllow: /\nSitemap: {SITE}sitemap.xml\n')
today = datetime.date.today().isoformat()
open(os.path.join(OUT, 'sitemap.xml'), 'w').write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
    ''.join(f'<url><loc>{SITE}{"" if lg == "en" else lg + "/"}</loc><lastmod>{today}</lastmod><changefreq>daily</changefreq></url>\n' for lg in LANGS) + '</urlset>\n')

c = collections.Counter(r['k'] for r in out)
print('rows', len(out), dict(c), 'since', res['since'], 'updated', res['updated'], 'built', built)
print('with amount', sum(1 for r in out if r['a']), 'with investors', sum(1 for r in out if r['v']), 'with leads', sum(1 for r in out if r['l']),
      'with company source', sum(1 for r in out if r['x']), 'cities', len(pairs), 'missing translations', len(ids - set(wi)))
if '-v' in sys.argv:
    print('\n'.join(log))
print('log lines', len(log))
