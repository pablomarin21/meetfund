"""Where a company is based, read from its own website, for the rounds whose report does not say: data/hq.json.

For each round of the last build (docs/rounds.json) with a country and the company's website but no city, reads the home
page and, linked from it, up to three pages that carry the company's address (imprint, legal notice, privacy, contact,
about), with robots.txt respected, a pause between two requests and a plain user agent. It looks for:
  1. schema.org data in the page: a PostalAddress (addressLocality, addressCountry);
  2. a postal address in the text: a city next to a postal code in the format of the round's country
     (US 'Austin, TX 78701', UK 'London EC1V 2NX', India 'Bengaluru 560001', Brazil 'São Paulo - SP, 01310-100', ...);
  3. a city already known in that country (data/geo_cities.json) next to a postal code or a street.
A city is kept only when it belongs to the round's country and one city clearly wins over any other on those pages.
Only the city, the page it came from and the date are kept, never the page. build.py fills an empty city from here and
marks it as inferred ('cf': 'web'). A site is looked at again after 90 days.

Usage: python3 -I pipeline/hq.py [max_sites] [--dry] [--only=dom1,dom2]   (default 80 sites a run; --only reads those again)"""
import json, os, re, sys, time, html, socket, datetime, collections
import urllib.request, urllib.parse, urllib.robotparser

ROOT = os.environ.get('RAISED_ROOT') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.environ.get('HQ_OUT') or os.path.join(ROOT, 'data', 'hq.json')
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from siteurl import site  # noqa: E402
UA = f'raised-hq/1.0 (+{site()})'
PAUSE = 1.0
AGAIN = 90
socket.setdefaulttimeout(20)

# pages that usually carry the company's registered address
ADDR_LINK = re.compile(r'impressum|imprint|legal|mentions|aviso|avis-legal|note-legali|privacy|privacidad|datenschutz|confidentialit|'
                       r'contact|kontakt|contacto|contatti|contato|about|ueber-uns|uber-uns|sobre|quienes|chi-siamo|qui-sommes|a-propos|empresa|company', re.I)
STREET = re.compile(r'\b(street|st\.|str\.|strasse|straße|road|rd\.|avenue|ave\.|av\.|avenida|calle|c/|rue|via|viale|piazza|rua|alameda|'
                    r'carrera|calle|floor|piso|suite|building|weg|platz|gasse|allee|laan|straat|vej|gade|gatan|tie|katu|plaza)\b', re.I)
CONNECT = {'de', 'do', 'da', 'del', 'sur', 'am', 'an', 'im', 'upon', 'on', 'la', 'el'}
# British counties and US states read next to a postcode are not cities
REGIONS = {'cheshire', 'surrey', 'kent', 'essex', 'berkshire', 'hampshire', 'yorkshire', 'lancashire', 'middlesex', 'hertfordshire',
           'oxfordshire', 'buckinghamshire', 'cambridgeshire', 'sussex', 'west sussex', 'east sussex', 'devon', 'cornwall', 'dorset',
           'somerset', 'wiltshire', 'gloucestershire', 'warwickshire', 'staffordshire', 'derbyshire', 'nottinghamshire', 'leicestershire',
           'lincolnshire', 'norfolk', 'suffolk', 'northumberland', 'cumbria', 'durham', 'county durham', 'merseyside', 'greater london',
           'greater manchester', 'west midlands', 'scotland', 'wales', 'england', 'karnataka', 'maharashtra', 'haryana', 'telangana',
           'tamil nadu', 'gujarat', 'uttar pradesh', 'kerala', 'california', 'texas', 'new york state'}
STATES_US = 'AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY'.split()
CAP = r"[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ.'’-]+"
CITYW = rf"{CAP}(?:[ -](?:de |do |da |del |sur |am |an |im |upon )?{CAP}){{0,3}}"
PAT = {
    'United States': [re.compile(rf"({CITYW}),\s*(?:{'|'.join(STATES_US)})\s+\d{{5}}(?:-\d{{4}})?\b")],
    'United Kingdom': [re.compile(rf"({CITYW}),?\s+[A-Z]{{1,2}}\d[A-Z\d]?\s?\d[A-Z]{{2}}\b")],
    'India': [re.compile(rf"({CITYW})\s*[,–-]?\s*(?:[A-Z][a-z]+\s*[,–-]?\s*)?\d{{3}}\s?\d{{3}}\b")],
    'Brazil': [re.compile(rf"({CITYW})\s*[-–/,]\s*[A-Z]{{2}}\b[,\s]*(?:CEP:?\s*)?\d{{5}}-?\d{{3}}\b"),
               re.compile(rf"\b\d{{5}}-\d{{3}}\s*[,–-]?\s*({CITYW})\s*[-–/,]\s*[A-Z]{{2}}\b")],
    'Canada': [re.compile(rf"({CITYW}),?\s*(?:[A-Z]{{2}}|Ontario|Quebec|Québec|British Columbia|Alberta)\s+[A-Z]\d[A-Z]\s?\d[A-Z]\d\b")],
    'Australia': [re.compile(rf"({CITYW}),?\s+(?:NSW|VIC|QLD|WA|SA|TAS|ACT|NT)\s+\d{{4}}\b")],
}
FIVE = {'Germany', 'France', 'Spain', 'Italy', 'Finland', 'Estonia', 'Mexico', 'Turkey', 'Israel', 'Sweden', 'Greece', 'Croatia', 'Ukraine',
        'Saudi Arabia', 'Egypt', 'Morocco', 'Kenya', 'Indonesia', 'Malaysia', 'Thailand', 'Vietnam', 'Lithuania', 'Monaco', 'Uruguay'}
FOUR = {'Austria', 'Switzerland', 'Denmark', 'Norway', 'Belgium', 'Netherlands', 'Luxembourg', 'Hungary', 'Slovenia', 'Bulgaria', 'Cyprus',
        'Latvia', 'South Africa', 'Philippines', 'Bangladesh', 'Tunisia', 'Georgia', 'Armenia', 'New Zealand', 'Argentina'}
SEVEN = {'Chile', 'Japan', 'Portugal', 'Poland', 'Czech Republic', 'Czechia', 'Slovakia', 'Ireland', 'Colombia', 'Singapore', 'Iceland', 'Romania'}
# words a name next to a postal code can be, that are not a city
NOTCITY = re.compile(r'^(?:p\.?o\.? box|box|suite|floor|unit|tel|phone|fax|email|e-mail|copyright|all rights|vat|cif|nif|siren|siret|hrb|reg|'
                     r'gmbh|ltd|limited|inc|llc|sas|sarl|sl|s\.l|sa|s\.a|spa|srl|bv|ab|as|aps|oy|plc|street|road|avenue|calle|rua|rue|'
                     r'via|straße|strasse|germany|deutschland|france|spain|españa|italia|italy|india|brasil|brazil|usa|united states|'
                     r'united kingdom|uk|england|ireland|portugal|mexico|méxico|chile|colombia|argentina|canada|australia)\b', re.I)


def get(url, limit=1_500_000):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html,application/xhtml+xml', 'Accept-Language': 'en,es;q=0.8,*;q=0.5'})
    with urllib.request.urlopen(req, timeout=20) as r:
        if 'html' not in (r.headers.get('Content-Type') or 'text/html'):
            return '', r.geturl()
        raw = r.read(limit)
        cs = r.headers.get_content_charset() or 'utf-8'
        return raw.decode(cs, 'replace'), r.geturl()


def text_of(h):
    h = re.sub(r'(?is)<(script|style|noscript|svg|template)\b.*?</\1>', ' ', h)
    h = re.sub(r'(?i)<br\s*/?>|</(p|div|li|address|span|td|h\d)>', '\n', h)
    t = html.unescape(re.sub(r'<[^>]+>', ' ', h))
    return re.sub(r'[ \t ]+', ' ', t)


def jsonld(h):
    out = []
    for m in re.finditer(r'(?is)<script[^>]+application/ld\+json[^>]*>(.*?)</script>', h):
        try:
            d = json.loads(m.group(1).strip())
        except ValueError:
            continue
        st = [d]
        while st:
            x = st.pop()
            if isinstance(x, list):
                st.extend(x)
            elif isinstance(x, dict):
                if x.get('addressLocality') and isinstance(x['addressLocality'], str):
                    c = x.get('addressCountry')
                    if isinstance(c, dict):
                        c = c.get('name') or c.get('@id') or ''
                    out.append((x['addressLocality'].strip(), str(c or '').strip()))
                st.extend(v for v in x.values() if isinstance(v, (dict, list)))
    return out


ISO = {'US': 'United States', 'USA': 'United States', 'GB': 'United Kingdom', 'UK': 'United Kingdom', 'IN': 'India', 'BR': 'Brazil', 'DE': 'Germany',
       'FR': 'France', 'ES': 'Spain', 'IT': 'Italy', 'NL': 'Netherlands', 'CH': 'Switzerland', 'AT': 'Austria', 'DK': 'Denmark', 'SE': 'Sweden',
       'NO': 'Norway', 'FI': 'Finland', 'BE': 'Belgium', 'IE': 'Ireland', 'PT': 'Portugal', 'PL': 'Poland', 'CL': 'Chile', 'CO': 'Colombia',
       'AR': 'Argentina', 'MX': 'Mexico', 'CA': 'Canada', 'AU': 'Australia', 'IL': 'Israel', 'SG': 'Singapore', 'AE': 'United Arab Emirates',
       'EE': 'Estonia', 'CZ': 'Czech Republic', 'LU': 'Luxembourg', 'NG': 'Nigeria', 'KE': 'Kenya', 'ZA': 'South Africa', 'EG': 'Egypt',
       'PE': 'Peru', 'UY': 'Uruguay', 'JP': 'Japan', 'KR': 'South Korea', 'CN': 'China', 'GR': 'Greece', 'LT': 'Lithuania', 'LV': 'Latvia'}


NATIVE = {'deutschland': 'germany', 'españa': 'spain', 'espana': 'spain', 'brasil': 'brazil', 'italia': 'italy', 'méxico': 'mexico', 'schweiz': 'switzerland',
          'suisse': 'switzerland', 'svizzera': 'switzerland', 'österreich': 'austria', 'nederland': 'netherlands', 'danmark': 'denmark', 'sverige': 'sweden',
          'norge': 'norway', 'suomi': 'finland', 'belgique': 'belgium', 'belgië': 'belgium', 'united states of america': 'united states', 'usa': 'united states',
          'great britain': 'united kingdom', 'england': 'united kingdom', 'scotland': 'united kingdom', 'wales': 'united kingdom'}


def same_country(c, co):
    c = (c or '').strip()
    if not c:
        return False
    name = ISO.get(c.upper(), c).lower()
    return NATIVE.get(name, name) == co.lower()


def clean_city(c):
    c = re.sub(r'\s+', ' ', c).strip(' ,.-–')
    c = re.sub(r'^(?:\d+\s+)', '', c)
    return c


_KRE = {}


def known_re(known):
    """One pattern for all the known cities of a country, longest first."""
    key = id(known)
    if key not in _KRE:
        alts = '|'.join(re.escape(k) for k in sorted(known, key=len, reverse=True)) or r'(?!x)x'
        _KRE[key] = re.compile(r'(?<![\w-])(' + alts + r')(?![\w-])')
    return _KRE[key]


def candidates(text, co, known):
    """(city, weight) found in a page's text for a company in country co."""
    found = []
    kre = known_re(known)
    for p in PAT.get(co, []):
        for m in p.finditer(text):
            # a city of the country anywhere in the address wins (the name before it may be a district or a street)
            inside = [x.group(1) for x in kre.finditer(m.group(0))]
            if inside:
                found.append((inside[-1], 3)); continue
            words = clean_city(m.group(1)).split()
            if any(w in CONNECT for w in words[1:-1]) and len(words) <= 4:
                c = ' '.join(words)
            else:
                c = ' '.join(words[-2:]) if len(words) > 1 and len(words) <= 3 else words[-1] if words else ''
            if c and len(c) > 2 and not NOTCITY.match(c) and not STREET.search(c) and not re.search(r'\d', c) and c.lower() not in REGIONS:
                found.append((c, 2))
    digits = 5 if co in FIVE else 4 if co in FOUR else 0
    if digits:
        for m in re.finditer(rf"(?<![\d-])\d{{{digits}}}\s?(?:[A-Z]{{2}}\s+)?({CITYW})", text):
            c = clean_city(m.group(1))
            if c in known:
                found.append((c, 3))
            elif not NOTCITY.match(c) and len(c) > 2 and re.search(r'(?i)\b(' + re.escape(co) + r'|gmbh|ag|s\.?a\.?s|sarl|s\.?l\.?|s\.?r\.?l|b\.?v|aps|a/s|ab|oy)\b', text[m.end():m.end() + 140]):
                found.append((c.split()[0] if c.split()[0] in known else c, 2))
    # a known city of the country next to a postal code or a street
    for m in kre.finditer(text):
        ctx = text[max(0, m.start() - 90): m.end() + 90]
        if re.search(r'\b\d{4,6}\b', ctx) and STREET.search(ctx):
            found.append((m.group(1), 1))
    return found


def decide(found):
    if not found:
        return None
    w = collections.Counter()
    for c, x in found:
        w[c] += x
    best = w.most_common(2)
    if best[0][1] >= 3 and (len(best) == 1 or best[0][1] >= 2 * best[1][1]):
        return best[0][0]
    return None


def allowed(rp_cache, url):
    host = urllib.parse.urlsplit(url).scheme + '://' + urllib.parse.urlsplit(url).netloc
    if host not in rp_cache:
        rp = urllib.robotparser.RobotFileParser()
        try:
            req = urllib.request.Request(host + '/robots.txt', headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=15) as r:
                rp.parse(r.read(200_000).decode('utf-8', 'replace').splitlines())
        except urllib.error.HTTPError as e:
            rp.parse([] if e.code in (404, 410) else ['User-agent: *', 'Disallow: /'])
        except Exception:
            rp.parse([])
        rp_cache[host] = rp
    return rp_cache[host].can_fetch(UA, url)


def site(dom, co, known, rp_cache):
    """The city of the company at dom (in country co), with how and where it was found; or a reason why not."""
    home = 'https://' + dom + '/'
    if not allowed(rp_cache, home):
        return {'none': 'robots'}
    try:
        h, final = get(home)
    except Exception as e:
        return {'none': 'unreachable'}
    time.sleep(PAUSE)
    pages = [(final, h)]
    links = []
    for m in re.finditer(r'(?is)<a\b[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', h):
        u = urllib.parse.urljoin(final, html.unescape(m.group(1)))
        lab = re.sub(r'<[^>]+>', ' ', m.group(2))
        if urllib.parse.urlsplit(u).netloc.replace('www.', '') != urllib.parse.urlsplit(final).netloc.replace('www.', ''):
            continue
        if ADDR_LINK.search(u) or ADDR_LINK.search(lab):
            pri = 0 if re.search(r'(?i)impressum|imprint|legal|mentions|aviso|note-legali', u + lab) else 1 if re.search(r'(?i)contact|kontakt|contacto|contatti|contato', u + lab) else 2
            if u not in [x[1] for x in links] and u.rstrip('/') != final.rstrip('/'):
                links.append((pri, u))
    for _, u in sorted(links)[:3]:
        if not allowed(rp_cache, u):
            continue
        try:
            pages.append(get(u)[::-1])
        except Exception:
            pass
        time.sleep(PAUSE)
    # 1. schema.org addresses
    for url, h in pages:
        for c, cc in jsonld(h):
            parts = [clean_city(x) for x in c.split(',') if x.strip()]
            c = next((x for x in reversed(parts) if x in known), parts[-1] if parts else '')
            if c and c.lower() not in REGIONS and (same_country(cc, co) or (not cc and c in known)):
                return {'ci': c, 'how': 'schema.org', 'url': url}
    # 2-3. addresses in the text: the imprint and contact pages count double
    found = []
    for i, (url, h) in enumerate(pages):
        t = text_of(h)
        f = candidates(t, co, known)
        found += f * (2 if i and re.search(r'(?i)impressum|imprint|legal|mentions|aviso|contact|kontakt|contacto', url) else 1)
    c = decide(found)
    if c:
        src = next((url for url, h in pages if c in text_of(h)), pages[0][0])
        return {'ci': c, 'how': 'address', 'url': src}
    return {'none': 'no address' if not found else 'unclear: ' + ', '.join(sorted({c for c, _ in found})[:4])}


def main():
    dry = '--dry' in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    only = {d for a in sys.argv[1:] if a.startswith('--only=') for d in a[7:].split(',') if d}
    cap = int(args[0]) if args else 80
    rounds = json.load(open(os.path.join(ROOT, 'docs', 'rounds.json')))['rounds']
    geo = json.load(open(os.path.join(ROOT, 'data', 'geo_cities.json')))
    known = collections.defaultdict(set)
    for k in geo:
        ci, co = k.split('|', 1)
        known[co].add(ci)
    for r in rounds:
        if r.get('ci') and r.get('co'):
            known[r['co']].add(r['ci'])
    try:
        out = json.load(open(OUT))
    except (OSError, ValueError):
        out = {}
    today = datetime.date.today()
    todo = {}
    for r in rounds:
        if r.get('k') != 'round' or r.get('ci') or not r.get('dm') or not r.get('co'):
            continue
        dm = r['dm'].lower().replace('www.', '')
        old = out.get(dm)
        if only and dm not in only:
            continue
        if old and not only and (today - datetime.date.fromisoformat(old['at'])).days < AGAIN:
            continue
        todo.setdefault(dm, r['co'])
    print(len(todo), 'sites to read', '(at most %d this run)' % cap)
    rp_cache = {}
    n = 0
    for dm, co in list(todo.items())[:cap]:
        n += 1
        try:
            res = site(dm, co, known[co], rp_cache)
        except Exception as e:
            res = {'none': 'error'}
        res.update(co=co, at=today.isoformat())
        out[dm] = res
        print(f'{n:3d} {dm:32s} {co:16s} ->', res.get('ci') or res.get('none'), res.get('how', ''), flush=True)
        if not dry and n % 10 == 0:
            json.dump(dict(sorted(out.items())), open(OUT, 'w'), ensure_ascii=False, indent=1)
    if not dry:
        json.dump(dict(sorted(out.items())), open(OUT, 'w'), ensure_ascii=False, indent=1)
    got = sum(1 for v in out.values() if v.get('ci'))
    print(f'{got} of {len(out)} sites give a city')
    print('new', sum(1 for dm in list(todo)[:cap] if out.get(dm, {}).get('ci')))


if __name__ == '__main__':
    main()
