"""Builds the public site in docs/ from the data in data/.

Inputs (all committed):
  data/articles.json   one row per funding article: source, title, link, date, tags, outbound links and the money amounts in its text
  data/extracted.json  the rounds read from each article (company, amount, currency, stage, investors...), see pipeline/EXTRACT.md
  data/what_i18n.json  the one-line company description in es, fr, de, it, pt
  data/geo_cities.json coordinates of each (city, country)
  data/hq.json        where a company is based, read from its own website (pipeline/hq.py), for rounds whose report gives no city
  data/fx.json         ECB euro reference rates, to convert amounts
  data/investor_kinds.json  which investor names are business angels or angel networks (pipeline/investor_kinds.py)
  data/aliases.json    spellings of one investor, counted as one, and look-alike names of different firms (pipeline/aliases.py)
Checks every extracted amount against the amounts in the article, converts it to euros, cleans investor names, merges spellings,
merges the same round reported by several sources, attaches the sources, and writes docs/rounds.json, docs/w/<lang>.json,
docs/geo.json, docs/home.json (the home's first screen, light) and one page per language, and data/duplicados.md: the investor names that may still be one firm, for a person.
Run: python3 -I build.py [--geo N]   (N = most new cities to look up, default 40)
"""
import json, re, collections, unicodedata, os, sys, datetime, shutil, html
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
D, OUT, SRC = os.path.join(ROOT, 'data'), os.path.join(ROOT, 'docs'), os.path.join(ROOT, 'src')
# The site's address. Empty DOMAIN: the GitHub Pages address. With a domain of its own (DOMAIN = 'meetfund.app': no https, no
# slash), every canonical, hreflang, sitemap, robots and Open Graph address, the data links and the pages' own links follow, and
# docs/CNAME tells GitHub Pages. The DNS, the Pages setting and the API's RAISED_SITE are changed by hand: README, 'A domain of its own'.
DOMAIN = ''
PAGES = 'https://pablomarin21.github.io/meetfund/'
SITE = f'https://{DOMAIN.strip().strip("/")}/' if DOMAIN.strip() else PAGES
LANGS = ['en', 'es', 'fr', 'de', 'it', 'pt']
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
from amounts import amounts  # noqa: E402
from money import money  # noqa: E402
from world import WORLD, country  # noqa: E402
from fetch_new import NAME, MULTI  # noqa: E402
import fx  # noqa: E402
import aliases  # noqa: E402
import recap  # noqa: E402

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
         'elreferente', 'maddyness', 'startupticker',
         'facebook', 'instagram', 'apple.com', 'wsj.com', 'cnbc', 'forbes', 'businessinsider', 'axios', 'pitchbook')

def clean_inv(n):
    n = re.sub(r'\s+', ' ', n).strip(' .,;')
    for _ in range(2):
        n = PREFIX.sub('', n).strip()
    n = re.sub(r'\s*\((?:lead|co-lead|existing|new)\)$', '', n, flags=re.I)
    n = re.sub(r'^(and|as well as|plus) ', '', n, flags=re.I)
    return n.strip(' .,;')

LOCAL_DOLLAR = ('AUD', 'CAD', 'NZD', 'SGD', 'HKD', 'MXN')
# one city, one English name in the data (the page shows it in each language: CIN in src/i18n.js); the globe and the rankings count it once
CITY_SAME = {'Montréal': 'Montreal', 'Québec City': 'Quebec City', 'Québec': 'Quebec City', 'Zürich': 'Zurich', 'Washington DC': 'Washington',
             'Washington, DC': 'Washington', 'Washington D.C.': 'Washington', 'Washington, D.C.': 'Washington', 'New York City': 'New York',
             'NYC': 'New York', 'Bangalore': 'Bengaluru', 'Gurgaon': 'Gurugram', 'Bombay': 'Mumbai', 'New Delhi': 'Delhi',
             'Frankfurt am Main': 'Frankfurt', 'München': 'Munich', 'Köln': 'Cologne', 'Wien': 'Vienna', 'Lisboa': 'Lisbon', 'Milano': 'Milan',
             'Roma': 'Rome', 'Torino': 'Turin', 'Firenze': 'Florence', 'Napoli': 'Naples', 'Padova': 'Padua', 'Bruxelles': 'Brussels',
             'Brussel': 'Brussels', 'Antwerpen': 'Antwerp', 'Gent': 'Ghent', 'Genève': 'Geneva', 'Kraków': 'Krakow', 'Warszawa': 'Warsaw',
             'Praha': 'Prague', 'København': 'Copenhagen', 'Göteborg': 'Gothenburg', 'Den Haag': 'The Hague', 'Sevilla': 'Seville',
             'Ciudad de México': 'Mexico City', 'CDMX': 'Mexico City', 'Bogota': 'Bogotá', 'Medellin': 'Medellín', 'Sao Paulo': 'São Paulo',
             'Reykjavik': 'Reykjavík'}


def rid(i, n):
    """The public id of a round: the article id, or for the 2nd, 3rd... round of a list article, a number of its own."""
    return i if not n else 1_000_000 + i * 100 + n

# Corrections checked by hand against the sources, keyed by the public id of the row (rid(): the article id, which is also how the
# older entries were keyed, or 1_000_000 + id * 100 + n for the n-th round of a list article). An entry can set any public field:
#   c company, k kind (round/fund/grant), co country, ci city, s stage, se sector, d date, f founded, w description,
#   v investors, l leads, a amount in euros, at amount as written, or amount=… with currency='USD' (converted at the row's date);
#   drop=True takes the row out; same_as=<id> says it is the same round as that row: it is merged into it and its link stays as a source.
# Fields set here are final: a merge with another report of the round never changes them. Every entry says why.
OVERRIDE = {
    217: dict(a=None, at=None, s='Undisclosed'),  # QuoIntelligence: undisclosed follow-on; the €7.3M Series A was in April 2026
    380: dict(a=None, at=None, s='Seed'),          # Aeon: Seed extension of undisclosed size; €12M is the Seed total since 2025
    368: dict(a=8600000, at='about €8.6M new money; Series A now €43M'),  # Isometric: EU-Startups' estimate of the new money
    # data audit of 21 Dec 2026, each row checked against its sources
    527: dict(same_as=465),          # Modal Labs: Crunchbase's weekly top 10 repeats Modal's $750M Series D (row 465) two days later
    1043524: dict(same_as=1052504),  # Pathos: AlleyWatch's October recap repeats the $237M Series E of Pathos AI (row 1052504)
    303: dict(amount=42_000_000, currency='USD', at='$42M'),  # Namespace: its own announcement says $42M Series B; €37M was a conversion
    1047016: dict(same_as=303),      # Namespace Labs: AlleyWatch's weekly list repeats Namespace's $42M round, same investors, a week later
    503: dict(amount=52_500_000, currency='USD', at='$52.5M', s='Series B', l=['Insight Partners'],
              v=['Insight Partners', 'Andreessen Horowitz', 'M12', 'Activant Capital']),  # Stuut: $67.6M was the SEC filing for the $52.5M Series B
    475: dict(same_as=503),          # Stuut: the 7 Oct announcement of the Series B whose SEC filing is row 503; its links stay as sources
    409: dict(amount=25_000_000, currency='USD', at='$25M', s='Series A', l=['Threshold Ventures'],
              v=['Threshold Ventures', 'Slow Ventures', 'Blank Ventures']),  # Narrative: $30M is funding to date; the round is a ~$25M Series A
    407: dict(same_as=409),          # Narrative: AlleyWatch's interview about the same Series A
    566: dict(s='Undisclosed', l=[]),  # Warhound: the article names no stage and no lead (Sequoia is one of several investors)
    1051407: dict(s='Undisclosed'),  # Noeri: the article calls it initial funding, never seed
    594: dict(amount=110_000_000, currency='USD', at='$110M in equity and debt'),  # Motai: the $110M mixes equity and credit lines
    567: dict(v=[]),                 # DeepSeek: a reported, unconfirmed round; CATL and Tencent are only named as potential investors
    1088305: dict(l=['Transition Venture Capital']),  # Two Point O Capital: Inc42's table names only Transition VC as lead
    362: dict(co='United States'),   # Expanse: San Francisco-based (AlleyWatch; the EU-Startups headline names the US first)
    1088901: dict(co='United States'),  # Ema: Mountain View-based (AlleyWatch); Inc42 gives no location
    1088602: dict(co='United States'),  # RapidCanvas: Austin-based (AlleyWatch); Inc42 gives no location
    1088608: dict(ci='San Francisco', co='United States'),  # Clueso: Dover is only its Delaware address; its team works from San Francisco
    649: dict(co='United States', l=[]),  # Rebill: Miami-based (AlleyWatch); neither article names a lead investor
    1088502: dict(co='United States'),  # AuxoAI: San Francisco-based (AlleyWatch); Inc42 gives no location
    1088401: dict(co='United States'),  # Simplismart: San Francisco-based (AlleyWatch); Inc42 gives no location
    881: dict(co='United States'),   # Dreamteam: San Francisco-based (AlleyWatch); Inc42 gives no location
    1088106: dict(co='United States'),  # August AI: San Francisco-based (AlleyWatch); Inc42 gives no location
    549: dict(co='Canada'),          # Mecka: Toronto- and New York-based (BetaKit), Toronto first
    1087809: dict(co='United States'),  # Curium: San Francisco-based (AlleyWatch); Inc42 gives no location
    49: dict(drop=True),             # Fractile, OLIX and Lumai: three companies in one row, and government purchase contracts, not funding
    # second audit, 23 Dec 2026: rounds counted twice, or announced before the register starts
    285: dict(same_as=692),          # NeoFleet Capital: EU-Startups and TechCabal report one $4M (€3.5M) pre-seed on the same day
    929: dict(same_as=200),          # Auriga Cyber Ventures II is the second fund of Auriga Partners, the same €80M interim close
    1041406: dict(same_as=1088102),  # Humyn Labs: AlleyWatch's $26M is the equity in the $47M Series A; the other $21M is venture debt
    1088102: dict(co='India'),       # Humyn Labs: an Indian company in every Indian source; AlleyWatch gives its US address
    1088906: dict(ci='San Francisco', co='United States'),  # Sol Foundry: its own release is datelined San Francisco
    676: dict(k='round', s='Debt', ci='Lagos', co='Nigeria', l=[]),  # Shekel Mobility: debt facilities for a company, not a fund
    136: dict(v=['Angelini Ventures', 'Invest-NL', 'European Investment Bank', 'Forbion', 'EQT Life Sciences', 'MRL Ventures', 'Insight Partners',
                 'BioGeneration Ventures', 'Eli Lilly', 'ALS Investment Fund']),  # VectorY: this BGV is BioGeneration Ventures, not Benhamou Global
    # AlleyWatch's September recaps list these without a day; all were announced before 14 September, when the register starts
    443: dict(drop=True),            # Crusoe: in Crunchbase's list of 29 Aug to 4 Sep
    1044305: dict(drop=True),        # Gimlet Labs: the same list
    1045103: dict(drop=True),        # David: the same list
    1044301: dict(drop=True),        # The Boring Company: in Crunchbase's list of 5 to 11 Sep
    1044302: dict(drop=True),        # Cognition's $2B Series E: the same list (its $3B round of December is another one)
    1044303: dict(drop=True),        # Stoke Space: the same list
    1044304: dict(drop=True),        # Positron: the same list
    1044306: dict(drop=True),        # Mach Industries: the same list
    1044307: dict(drop=True),        # Harvey: the same list
    1045107: dict(drop=True),        # Inspiren: 10 Sep
    1045109: dict(drop=True),        # Clay: 9 Sep
    1045110: dict(drop=True),        # Savvy Wealth: 9 Sep
    # only in AlleyWatch's October and November recaps, which give no day: the date, and what the recap leaves out, from the announcement
    1043514: dict(d='2026-10-08'),   # Atlas Atomics (reported by Bloomberg; the company has not confirmed the investors)
    1043518: dict(d='2026-10-19', ci='San Francisco', l=['B Capital', 'Kindred Ventures'],
                  v=['B Capital', 'Kindred Ventures', 'A.Capital', 'Unusual Ventures', 'SV Angel', 'Wing VC', 'Scribble Ventures']),  # Dream Labs
    1043519: dict(d='2026-10-20', s='Undisclosed', l=['Cohen Private Ventures'],
                  v=['Cohen Private Ventures', 'Certares', 'Knighthead Capital']),  # Oro Mobility: a strategic investment, not a seed
    1043520: dict(d='2026-10-13', a=None, at=None, ci='Los Altos', s='Undisclosed'),  # OptimizeGEO.ai: $80M is its valuation; the amount was not disclosed
    1043521: dict(d='2026-10-29', ci='Palo Alto'),  # &Truth
    1043522: dict(d='2026-10-08', ci='San Francisco', l=['Benchmark', 'Index Ventures'], v=['Benchmark', 'Index Ventures', 'Elad Gil']),  # Hone
    1043523: dict(d='2026-10-07', se='Legal & govtech'),  # Teddy AI: it calls itself a legal services platform
    1041004: dict(d='2026-11-10', l=['Goldman Sachs Alternatives'],
                  v=['Goldman Sachs Alternatives', 'Bain Capital Ventures', 'Craft Ventures', 'Vintage Investment Partners', 'Maple Capital']),  # Daylight
    1039709: dict(d='2026-11-16', ci='San Carlos', v=['venBio', 'TCG Crossover', 'Janus Henderson Investors']),  # Bravera Bio
    1039711: dict(d='2026-11-23', s='Seed', l=['Accel'], v=['Accel', 'Eclipse']),  # Marlowe: every report calls it a seed round
    1039714: dict(d='2026-11-23', s='Seed', ci='San Francisco', l=['Andreessen Horowitz'],
                  v=['Andreessen Horowitz', 'Khosla Ventures', 'DST Global', 'NVentures']),  # Embo
    1052001: dict(c='Zipline'),      # Crunchbase writes its legal name, Zipline International
    1039715: dict(d='2026-11-06'),   # OpenAI: the first close, wired on 6 November according to the recap
    1039716: dict(d='2026-11-23'),   # Sierra
    # articles that name no place: where another page says the company is based (23 Dec 2026); 'cf' marks it on the round's page
    742: dict(ci='Toronto', co='Canada', cf='pub'),               # Thri5: uwaterloo.ca
    573: dict(ci='San Francisco', co='United States', cf='pub'),  # Ambi: pulse2.com
    572: dict(co='Israel', cf='pub'),                             # Pluto Security: ynetnews.com
    571: dict(ci='Mountain View', co='United States', cf='pub'),  # Otter AI: its own blog
    930: dict(ci='San Francisco', co='United States', cf='pub'),  # Vera Health: ycombinator.com
    561: dict(ci='San Francisco', co='United States', cf='pub'),  # Trajectory: dealroom.co
    685: dict(ci='Dubai', co='United Arab Emirates', cf='pub'),   # Rise of Fearless: gamesbeat.com
    558: dict(ci='Paris', co='France', cf='pub'),                 # Physicl: thenextweb.com
    699: dict(ci='Toronto', co='Canada', cf='pub'),               # Oak Lab: dealroom.co
    851: dict(co='Saudi Arabia', cf='pub'),                       # CareVision: jawlah.co
    968: dict(ci='Awans', co='Belgium', cf='pub'),                # SamanTree Medical: its contact page
    907: dict(ci='Paris', co='France', cf='pub'),                 # Gojiberry: ycombinator.com
    545: dict(co='United States', cf='pub'),                      # ClickHouse: its own site says only the San Francisco Bay Area
    544: dict(ci='Janesville', co='United States', cf='pub'),     # SHINE: steil.house.gov
    959: dict(ci='Zurich', co='Switzerland', cf='pub'),           # Grip: dealroom.co
    596: dict(co='Argentina', cf='pub'),                          # Picante: iprofesional.com
    902: dict(ci='Geneva', co='Switzerland', cf='pub'),           # Save the Children Global Ventures: nortonrosefulbright.com
    891: dict(ci='Barcelona', co='Spain', cf='pub'),              # EIT Urban Mobility: eit.europa.eu
    971: dict(drop=True),                                 # Oculis: listed on Nasdaq (OCS), a share placement and not a startup round
    44: dict(drop=True),                                  # IQM: listed on Nasdaq since July 2026; this was a share offering on the Helsinki exchange
}
OV_NAMES = {'company': 'c', 'kind': 'k', 'country': 'co', 'city': 'ci', 'stage': 's', 'sector': 'se', 'date': 'd', 'founded': 'f',
            'description': 'w', 'investors': 'v', 'leads': 'l', 'amount_eur': 'a', 'amount_text': 'at', 'place_from': 'cf'}
OV_FIELDS = ('c', 'k', 'd', 'a', 'at', 's', 'se', 'ci', 'co', 'cf', 'f', 'l', 'v', 'w')


def fix_row(row, ov):
    """Applies one OVERRIDE entry to a row. Returns the fields it set; a field it cannot read is skipped with a warning, never a crash."""
    ov = {OV_NAMES.get(k, k): v for k, v in ov.items()}
    for k in sorted(set(ov) - set(OV_FIELDS) - {'amount', 'currency', 'drop', 'same_as'}):
        print(f"override {row['i']}: unknown field {k!r} ignored")
    if 'amount' in ov:
        amt, cur = ov['amount'], ov.get('currency') or 'EUR'
        if amt is None:
            ov['a'] = None
        else:
            eur = fx.to_eur(amt, cur, row['d']) if isinstance(amt, (int, float)) and amt > 0 and isinstance(cur, str) else None
            if eur is None:
                print(f"override {row['i']}: amount {amt!r} {cur!r} could not be converted to euros, amount left as it was")
                ov.pop('at', None)
            else:
                ov['a'] = eur
    good = {
        'c': lambda v: isinstance(v, str) and v.strip(), 'k': lambda v: v in ('round', 'fund', 'grant'),
        'd': lambda v: isinstance(v, str) and re.fullmatch(r'\d{4}-\d\d-\d\d', v), 'a': lambda v: v is None or isinstance(v, (int, float)) and v > 0,
        'at': lambda v: v is None or isinstance(v, str), 's': lambda v: v in STAGES, 'se': lambda v: v in SECTORS,
        'ci': lambda v: v is None or isinstance(v, str), 'co': lambda v: v is None or bool(country(v)), 'cf': lambda v: v == 'pub',
        'f': lambda v: v is None or isinstance(v, int), 'w': lambda v: isinstance(v, str),
        'l': lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v), 'v': lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v)}
    done = set()
    for k in OV_FIELDS:
        if k not in ov:
            continue
        v = ov[k]
        if not good[k](v):
            print(f"override {row['i']}: {k}={v!r} is not valid, ignored")
            continue
        row[k] = (country(v) if k == 'co' and v else round(float(v)) if k == 'a' and v is not None else
                  v.strip() if k == 'c' else list(v) if isinstance(v, list) else v)
        done.add(k)
    if 'k' in done and 's' not in done:  # funds carry no stage, grants are their own stage
        row['s'] = {'fund': 'Undisclosed', 'grant': 'Grant'}.get(row['k'], 'Undisclosed' if row['s'] == 'Grant' else row['s'])
    if 'l' in done:  # a lead is always one of the investors
        row['v'] = row['v'] + [x for x in row['l'] if x not in row['v']]
    elif 'v' in done:
        row['l'] = [x for x in row['l'] if x in row['v']]
    if 'w' in done:  # the translations were made from the old description
        row['_w'] = None
    return done

START = min(x['date'] for x in raw.values())  # the first day the sources were read: the register starts here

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
        said = [(c, v) for c, v in (r.get('money') or [])] + money(t)
        # a bare "$" is read as USD by money(); Australian or Canadian sources mean their own dollar by it
        in_article = lambda a, cur: any((c == cur or (c == 'USD' and cur in LOCAL_DOLLAR)) and abs(a - v) / v < 0.011 for c, v in said)
        if a is not None and not in_article(a, cur):
            log.append(f"amount dropped {e['company']}: {a} {cur} is not in the article ({said[:4]})")
            a = None
        if a is None and (e.get('amount_text') or '').strip():
            # the reader's own words for the amount ("NZ$500,000"), read again: kept only when the article states exactly that figure
            got = {(c, round(v)) for c, v in money(e['amount_text'])}
            if len(got) == 1:
                wc, wv = got.pop()  # not c or v: those names are the build's own further down
                if wc == 'USD' and cur in LOCAL_DOLLAR and not re.search(r'US\$|USD', e['amount_text']):
                    wc = cur  # a bare "$" in an Australian or Canadian article
                if in_article(wv, wc):
                    log.append(f"amount from its own words {e['company']}: {e['amount_text']} = {wv} {wc}")
                    a, cur = wv, wc
        as_given = (a, cur)
        if a is not None:
            eur = fx.to_eur(a, cur, r['date'])
            if eur is None:
                log.append(f"amount not converted {e['company']}: no euro rate for {cur}")
            a = eur
    given = (e['amount_eur'], 'EUR') if 'amount_eur' in e and a else (as_given if 'amount_eur' not in e and a else None)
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
    ci = CITY_SAME.get(ci, ci)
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
    rows[-1]['_mo'] = recap.month(t)  # the month a monthly recap covers
    rows[-1]['_am'] = given if not {'amount', 'a'} & set(OVERRIDE.get(rows[-1]['i'], {})) else None
    ov = OVERRIDE.get(rows[-1]['i'])
    if ov:
        rows[-1]['_lock'] = fix_row(rows[-1], ov)
        if ov.get('drop'):
            rows[-1]['_drop'] = True
        if ov.get('same_as') is not None:
            rows[-1]['_same'] = ov['same_as']

seen_ids = {r['i'] for r in rows}
for i in sorted(set(OVERRIDE) - seen_ids):
    print(f'override {i}: no row with this id (left over from an older build?)')
for r in [r for r in rows if r.get('_drop')]:
    log.append(f"dropped by hand: {r['i']} {r['c']}")
rows = [r for r in rows if not r.get('_drop')]

# merge investor spellings: same slug, or one slug is the other plus a generic suffix
SUF = ('capital', 'ventures', 'venturecapital', 'partners', 'vc', 'investments', 'group', 'management', 'gmbh', 'ltd', 'ab', 'bv', 'sa', 'sgr', 'llc', 'inc')
def base(s):
    for suf in SUF:
        if s.endswith(suf) and len(s) - len(suf) >= 4:
            return s[:-len(suf)]
    return s
# data/aliases.json: spellings of one firm (counted as one) and look-alike names of different firms (never merged); pipeline/aliases.py
SAME, DIFFERENT = aliases.load()
for e in aliases.check(SAME, DIFFERENT):
    print('aliases.json:', e)
spell = collections.Counter(x for r in rows for x in dict.fromkeys(r['v'] + r['l']))
canon, refused = aliases.canon(spell, lambda x: base(slug(x)), SAME, DIFFERENT)
canon = {x: y for x, y in canon.items() if x != y}
for x, y in sorted(canon.items()):
    log.append(f'investor merge: {x} -> {y}')
for a, b in refused:
    log.append(f'investor merge refused (different firms in aliases.json): {a} / {b}')
for r in rows:
    r['v'] = list(dict.fromkeys(canon.get(x, x) for x in r['v']))
    r['l'] = list(dict.fromkeys(canon.get(x, x) for x in r['l']))
# "Lightspeed" is the short name of two firms: Lightspeed India Partners, and Lightspeed Venture Partners in the US and Europe
for r in rows:
    firm = 'Lightspeed India Partners' if r.get('co') == 'India' else 'Lightspeed Venture Partners'
    for f in ('v', 'l'):
        r[f] = list(dict.fromkeys(firm if x == 'Lightspeed' else x for x in r[f]))

# One round reported by several sources (or twice by one) counts once, with every source. Two reports are the same round when
#   1. the company has the same name, they came out within 21 days and the amounts agree (12 %, or one report gives none);
#   2. the names differ only by a suffix (Modal / Modal Labs, Pathos / Pathos AI) and both amounts agree;
#   3. one name is part of the other (Adaptive / Adaptive Real Estate, Footprint / One Footprint), the amount is the same and they
#      share an investor: Marble, Marble Imaging and Marble Cognition stay three companies;
#   4. the company, the amount and an investor are the same, up to 60 days apart: an interview about a round weeks later.
# Monthly recaps come last: 'monthly recaps' below.
rows.sort(key=lambda r: (r['d'], r['i']))
out, by, byb, group = [], collections.defaultdict(list), collections.defaultdict(list), {}
CO_SUF = {'labs', 'lab', 'ai', 'inc', 'ltd', 'limited', 'llc', 'plc', 'gmbh', 'ag', 'sa', 'sas', 'bv', 'ab', 'oy', 'corp', 'co',
          'technologies', 'technology', 'tech', 'hq', 'app', 'io', 'group', 'holdings', 'global', 'systems'}
def cwords(name):
    return re.findall(r'[a-z0-9]+', unicodedata.normalize('NFD', name).encode('ascii', 'ignore').decode().lower())
def cbase(name):
    w = cwords(name)
    while len(w) > 1 and w[-1] in CO_SUF:
        w.pop()
    return ''.join(w)
def agree(a, b):
    return a is None or b is None or abs(a - b) / max(a, b) < 0.12
def equal(o, r):  # the same figure: as written if both give it in one currency (the euro rate of two days can differ by 4 %), else in euros
    if o.get('_am') and r.get('_am') and o['_am'][1] == r['_am'][1]:
        a, b = o['_am'][0], r['_am'][0]
        return abs(a - b) / max(a, b) < 0.01
    return bool(o['a'] and r['a']) and abs(o['a'] - r['a']) / max(o['a'], r['a']) < 0.05
def day(x):
    return datetime.date.fromisoformat(x)
def gap(o, r):
    return min(abs((day(r['d']) - day(x)).days) for x in o['_ds'])
def inside(a, b):  # every word of one name is in the other
    a, b = set(cwords(a)), set(cwords(b))
    return bool(a and b) and (a <= b or b <= a) and max(len(x) for x in a & b) >= 3
def share(o, r):
    return bool({slug(x) for x in o['v']} & {slug(x) for x in r['v']})
def fold(hit, r):
    """r is another report of hit's round: hit keeps its own values, fills its gaps from r and lists r's link as a source."""
    lock = hit.get('_lock') or set()
    for s in [{'t': r['src'], 'u': r['u']}] + r.get('m', []):
        if s['u'] != hit['u'] and not any(m['u'] == s['u'] for m in hit.get('m', [])):
            hit.setdefault('m', []).append(s)
    if hit['src'] == 'Inc42' and not hit.get('ci') and r.get('ci') and r.get('co') and hit['co'] != r['co'] and not lock & {'ci', 'co'}:
        hit['ci'], hit['co'] = r['ci'], r['co']  # Inc42's weekly table names no place: "India" is only its default
    for f in ('a', 'at', 'ci', 'co', 'f', 'w'):
        if f == 'ci' and hit.get('co') and r.get('co') and hit['co'] != r['co']:
            continue  # a city goes with its own country: never Atlanta from one report on Brazil from another
        if f not in lock and not hit.get(f) and r.get(f):
            hit[f] = r[f]
            if f == 'a' and 'at' not in lock:
                hit['at'] = r['at']
    if 's' not in lock and hit['s'] == 'Undisclosed' and r['s'] != 'Undisclosed':
        hit['s'] = r['s']
    if 'v' not in lock:
        hit['v'] = list(dict.fromkeys(hit['v'] + r['v']))
    if 'l' not in lock:
        hit['l'] = list(dict.fromkeys(hit['l'] + [x for x in r['l'] if x in hit['v']]))
    hit['x'] = (hit['x'] + [x for x in r['x'] if x not in hit['x']])[:2]
    if not r.get('_mo'):  # a recap's own date says nothing about the round
        hit['_ds'] = hit['_ds'] + r.get('_ds', [r['d']])
    hit['_ids'] = hit['_ids'] + r.get('_ids', [r['i']])
    hit['_cn'] = hit['_cn'] + [n for n in r.get('_cn', [r['c']]) if n not in hit['_cn']]  # every name the round was reported under
def join(hit, r, why=''):
    log.append(f"same round{why}: {r['c']} {r['d']} ({r['src']}) merged into {hit['c']} {hit['d']} ({hit['src']})")
    fold(hit, r)
    group[r['i']] = hit
    for index, k in ((by, slug(r['c'])), (byb, cbase(r['c']))):
        if not any(o is hit for o in index[k]):
            index[k].append(hit)
def add(r):
    r['_ds'], r['_ids'], r['_cn'] = [r['d']], [r['i']], [r['c']]
    group[r['i']] = r
    by[slug(r['c'])].append(r); byb[cbase(r['c'])].append(r); out.append(r)
for r in rows:
    if r.get('_mo'):
        continue
    k, b = slug(r['c']), cbase(r['c'])
    same = [o for o in by[k] if o['k'] == r['k']] if len(k) >= 3 else []
    alike = [o for o in byb[b] if o['k'] == r['k']] if len(b) >= 3 else []
    hit = (next((o for o in same if gap(o, r) <= 21 and agree(o['a'], r['a'])), None)
           or next((o for o in alike if gap(o, r) <= 21 and o['a'] and r['a'] and agree(o['a'], r['a'])), None))
    if hit:
        join(hit, r)
        continue
    hit = next((o for o in out if o['k'] == r['k'] and equal(o, r) and gap(o, r) <= 21 and inside(o['c'], r['c']) and share(o, r)), None)
    if hit:
        join(hit, r, ' (longer name)')
        continue
    hit = next((o for o in same + alike if equal(o, r) and gap(o, r) <= 60 and share(o, r)), None)
    if hit:
        join(hit, r, f' ({gap(hit, r)} days later)')
        continue
    add(r)

# monthly recaps: a round in the recap of a month is one the company announced in that month, whenever the recap came out. It joins the
# company's round reported from a week before the month to three weeks after the recap; if the amounts differ (a recap leaves out the
# debt in a mixed round) it joins only a round reported in the month itself. A month over before the register starts is out.
for r in [r for r in rows if r.get('_mo')]:
    first, last = r['_mo']
    if last < day(START):
        log.append(f"left out, announced before the register starts: {r['c']} ({r['t']})")
        continue
    k, b = slug(r['c']), cbase(r['c'])
    during = lambda o, a, z: any(a <= day(x) <= z for x in o['_ds'])
    week = datetime.timedelta(days=7)
    named = [o for o in dict((id(o), o) for o in by[k] + (byb[b] if len(b) >= 3 else [])).values() if o['k'] == r['k']]
    wide = [o for o in named if during(o, first - week, day(r['d']) + 3 * week)]
    month = [o for o in named if during(o, first, last + week)]
    hit = (next((o for o in wide if equal(o, r)), None) or next((o for o in wide if agree(o['a'], r['a'])), None)
           or next((o for o in out if o['k'] == r['k'] and equal(o, r) and during(o, first - week, last + 2 * week) and inside(o['c'], r['c'])), None))
    if hit:
        join(hit, r, ' (monthly recap)')
    elif len(month) == 1:
        log.append(f"monthly recap, amounts differ: {r['c']} {r['at']} in the recap, {month[0]['at']} on {month[0]['d']}")
        join(month[0], r, ' (monthly recap)')
    else:
        if 'd' not in (r.get('_lock') or ()):
            r['d'] = min(r['d'], last.isoformat())
        log.append(f"only in a monthly recap: {r['c']} {r['at']}, dated {r['d']}")
        add(r)
# merges a person asked for (same_as in OVERRIDE): the whole group of the row goes into the group of the row it names
for i in sorted(OVERRIDE):
    to = OVERRIDE[i].get('same_as')
    if to is None or i not in group:
        continue
    src, dst = group[i], group.get(to)
    if dst is None:
        print(f'override {i}: same_as {to}, but there is no row {to}')
        continue
    if src is dst:
        continue
    log.append(f"same round (by hand): {src['c']} {src['d']} ({src['src']}) merged into {dst['c']} {dst['d']} ({dst['src']})")
    fold(dst, src)
    for j in src['_ids']:
        group[j] = dst
    out = [o for o in out if o is not src]

out.sort(key=lambda r: (r['d'], r['i']))  # the recaps' rounds came last

# within one row, two spellings of the same firm (K8 / K8 Capital, TrueBridge / TrueBridge Capital Partners) become the longer one
def root(s):
    while True:
        b = next((s[:-len(x)] for x in SUF + ('venture',) if s.endswith(x) and len(s) - len(x) >= 2), s)
        if b == s:
            return s
        s = b
for r in out:
    longest = {}
    for x in r['v']:
        k = root(slug(x))
        if k and len(x) > len(longest.get(k, '')):
            longest[k] = x
    # as before aliases.json: one round that names two spellings of one root names one firm (Lightspeed and Lightspeed Venture
    # Partners in a US round); different keeps names apart when rounds are counted, above
    same = {x: longest.get(root(slug(x)), x) for x in r['v'] + r['l']}
    for x, y in same.items():
        if x != y:
            log.append(f"investor merge in {r['c']}: {x} -> {y}")
    r['v'] = list(dict.fromkeys(same[x] for x in r['v']))
    r['l'] = list(dict.fromkeys(same[x] for x in r['l']))
for r in out:
    for f in ('_lock', '_same', '_ds', '_ids', '_mo'):
        r.pop(f, None)

# names that may still be one firm, for a person to decide: data/duplicados.md (in Spanish, for the owner)
nrounds, ncountry = collections.Counter(), collections.defaultdict(collections.Counter)
for r in out:
    for x in dict.fromkeys(r['v'] + r['l']):
        nrounds[x] += 1
        if r.get('co'):
            ncountry[x][r['co']] += 1
def maybe_same(o, r):
    days = abs((day(r['d']) - day(o['d'])).days)
    if o['k'] != r['k'] or days > 45:
        return False
    if inside(o['c'], r['c']):
        return agree(o['a'], r['a'])
    both = {slug(x) for x in o['v']} & {slug(x) for x in r['v']}
    return days <= 21 and equal(o, r) and len(both) >= 3
APART = [{328, 159}]  # looked at, two companies: Marble (France, compliance software) and Marble Imaging (Germany, satellites)
pairs = [(o, r) for i, o in enumerate(out) for r in out[i + 1:] if maybe_same(o, r) and {o['i'], r['i']} not in APART]
with open(os.path.join(ROOT, 'data', 'duplicados.md'), 'w') as f:
    f.write(aliases.report(nrounds, ncountry, canon, SAME, DIFFERENT))
    f.write('\n## Rondas que podrían ser la misma\n\nEl mismo nombre (o uno dentro del otro) con un importe parecido, o el mismo importe y tres inversores en común, '
            'a menos de 45 días. Si son la misma, se anota en `OVERRIDE` de build.py: `<id>: dict(same_as=<id>)`.\n\n')
    f.write('\n'.join(f"- {o['c']} ({o['at'] or 'sin importe'}, {o['d']}, id {o['i']}) y {r['c']} ({r['at'] or 'sin importe'}, {r['d']}, id {r['i']})"
                      for o, r in pairs) + '\n' if pairs else 'Ninguna.\n')
if pairs:
    print('rounds that may be the same (data/duplicados.md):', '; '.join(f"{o['c']} {o['i']} / {r['c']} {r['i']}" for o, r in pairs))

for r in out:
    r.pop('_am', None)
wi = json.load(open(os.path.join(D, 'what_i18n.json')))
wkeys = {}
for r in out:
    k = r.pop('_w', None)
    if k is not None:  # None: the description was rewritten by hand, its translations no longer apply
        wkeys[str(r['i'])] = k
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
# how 'checked': a person opened the company's site and confirmed it; it wins over the link in the article, and the article's links
# to any other host (another company with the same name, an old domain) are not shown as the company's
_chk = {k: v['dom'] for k, v in _dom.items() if v.get('how') == 'checked' and v.get('dom')}
_host = lambda u: (lambda h: h[4:] if h.startswith('www.') else h)(urlparse(u).netloc.lower())
for r in out:
    names = r.pop('_cn', None) or [r['c']]  # its own name first, then the names of the reports merged into it
    cd = next((_chk[n] for n in names if n in _chk), '')
    if cd:
        r['x'] = [x for x in r.get('x') or [] if _host(x['u']) == cd or _host(x['u']).endswith('.' + cd)]
    d = (cd or next((urlparse(x['u']).netloc.lower() for x in r.get('x') or [] if x['n'] == 'Company website'), '')
         or next((_dom[n]['dom'] for n in names if (_dom.get(n) or {}).get('dom')), ''))
    d = d[4:] if d.startswith('www.') else d
    if d:
        r['dm'] = d
        if _has(d):
            r['lg'] = 1
il = {n: v['dom'] for n, v in _idom.items() if isinstance(v, dict) and _has(v.get('dom'))}
print('with site', sum(1 for r in out if r.get('dm')), 'with logo', sum(1 for r in out if r.get('lg')), 'investor logos', len(il))
# a city the report does not give: the one every other round of the same company gives (same country, same website when both
# have one), else where the company's own website says it is based (data/hq.json, read by pipeline/hq.py). Either way the round
# says so ('cf': 'co' or 'web'), and the page marks the city as inferred. A place a person looked up elsewhere is marked 'pub' in OVERRIDE.
_hq = _json('hq.json')
_cities = collections.defaultdict(set)
for r in out:
    if r['ci'] and r['co']:
        _cities[(slug(r['c']), r['co'])].add((r['ci'], r.get('dm') or ''))
_inf = collections.Counter()
for r in out:
    if r['ci']:
        continue
    got = {c for c, d in _cities.get((slug(r['c']), r['co']), ()) if not (d and r.get('dm') and d != r['dm'])} if r['co'] else set()
    if len(got) == 1:
        r['ci'], r['cf'] = got.pop(), 'co'
        _inf['another round of the company'] += 1
        continue
    h = _hq.get(r.get('dm') or '') or {}
    if h.get('ci') and (h.get('co') == r['co'] or not r['co']):
        r['ci'], r['co'], r['cf'] = CITY_SAME.get(h['ci'], h['ci']), r['co'] or h.get('co'), 'web'
        _inf["the company's website"] += 1
print('cities inferred:', dict(_inf), '| still without a city:', sum(1 for r in out if not r['ci']), 'of', len(out))

# different companies that share a name (Marble in France, Marble in New York): 'h' numbers the 2nd, 3rd... so the page keeps their rounds
# apart. Two rounds are of one company when the website is the same, or, if one has none, the country and either the sector or an investor
_name = collections.defaultdict(list)
for r in out:
    if r['k'] != 'fund':
        _name[slug(r['c'])].append(r)
def one_company(a, b):
    if a.get('dm') and b.get('dm'):
        return a['dm'] == b['dm']
    if a['co'] and b['co'] and a['co'] != b['co']:
        return False
    return a['se'] == b['se'] or share(a, b)
_homonyms = []
for name, rr in _name.items():
    firms = []
    for r in rr:
        hit = next((f for f in firms if any(one_company(x, r) for x in f)), None)
        if hit is None:
            firms.append([r])
        else:
            hit.append(r)
    for n, f in enumerate(firms[1:], 2):
        for r in f:
            r['h'] = n
    for f in firms:  # a round whose article links no website takes the one of the company's other rounds, and its logo
        site = {r['dm'] for r in f if r.get('dm')}
        for r in f:
            if len(site) == 1 and not r.get('dm'):
                r['dm'] = next(iter(site))
                if _has(r['dm']):
                    r['lg'] = 1
    if len(firms) > 1:
        _homonyms.append(f"{rr[0]['c']} ({len(firms)})")
print('names shared by different companies:', ', '.join(_homonyms) or 'none')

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

# business angels: who is one person (ia) or a network of angels (in), as pipeline/investor_kinds.py classified the names
try:
    _kinds = json.load(open(os.path.join(ROOT, 'data', 'investor_kinds.json')))
except Exception:
    _kinds = {}
_named = {n for r in out for n in (r.get('v') or []) + (r.get('l') or [])}
ia = sorted(n for n in _named if _kinds.get(n) == 'a')
inet = sorted(n for n in _named if _kinds.get(n) == 'n')
print('business angels', len(ia), 'angel networks', len(inet), 'not classified yet', len([n for n in _named if n not in _kinds]))
res = dict(since=min(dates), updated=max(dates), built=built, rounds=out, il=il, ia=ia, sources=dict(srcs.most_common()),
           notes='Amounts in other currencies are converted to euros at the ECB reference rate of the day the round was reported.')
res['in'] = inet
os.makedirs(os.path.join(OUT, 'w'), exist_ok=True)
json.dump(res, open(os.path.join(OUT, 'rounds.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
keys = {f'{a}|{b}' for a, b in pairs}
json.dump({k: v for k, v in geo.items() if v and k in keys}, open(os.path.join(OUT, 'geo.json'), 'w'), ensure_ascii=False, separators=(',', ':'))

# docs/home.json: the home's first screen in a few KB, painted while rounds.json (~200 KB over the wire) is still on its way.
# The figures are the ones home() in src/index.html works out from the whole base, in its order; scripts/site_checks.py checks they agree.
_R = sorted((r for r in out if r['k'] in ('round', 'grant')), key=lambda r: (r['d'], r['a'] or 0), reverse=True)
_rr = [r for r in _R if r['k'] == 'round']
_s7 = (datetime.date.fromisoformat(res['updated']) - datetime.timedelta(days=7)).isoformat()
_wk = [r for r in _rr if r['d'] > _s7]
_big = max(_wk, key=lambda r: r['a'] or 0) if _wk else None
_gco, _gci = {}, {}
for r in _rr:  # the globe's places, as globeData() counts them: a city only where geo.json places it
    _a = r['a'] or 0
    for _k, _m, _o in ((r['co'], _gco, {'name': r['co']}), (f"{r['ci']}|{r['co']}" if r['ci'] and r['co'] and geo.get(f"{r['ci']}|{r['co']}") else None, _gci, {'name': r['ci'], 'co': r['co']})):
        if _k:
            o = _m.setdefault(_k, dict(_o, n=0, a=0, top=0, tc=''))
            o['n'] += 1; o['a'] += _a
            if _a > o['top']:
                o['top'], o['tc'] = _a, r['c']


def _tops(m):  # the top 8 by capital and by rounds: enough for the ranking in either order
    v = list(m.values())
    keep = {id(x) for x in sorted(v, key=lambda x: (-x['a'], -x['n']))[:8] + sorted(v, key=lambda x: (-x['n'], -x['a']))[:8]}
    return [x for x in v if id(x) in keep]


json.dump(dict(u=res['updated'], n=len(_rr), a=sum(r['a'] or 0 for r in _rr), k=len({r['co'] for r in _rr if r['co']}),
               wn=len(_wk), wa=sum(r['a'] or 0 for r in _wk), wb=_big and {x: _big[x] for x in ('i', 'c', 'a', 's')},
               t=[{x: r[x] for x in ('i', 'c', 'a', 'lg', 'dm') if r.get(x) is not None} for r in _rr if r['a']][:40],
               gi=_tops(_gci), gc=_tops(_gco)),
          open(os.path.join(OUT, 'home.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
for lg in LANGS[1:]:
    json.dump({i: wi[k][lg] for i, k in wkeys.items() if k in wi and wi[k].get(lg)}, open(os.path.join(OUT, 'w', lg + '.json'), 'w'),
              ensure_ascii=False, separators=(',', ':'))

# pages: one per language, same app; the language comes from the folder
# title at most 60 characters and description at most 155, so that search results show them whole
TITLE = {'en': 'MeetFund · Startups meet investors. Global rounds, sourced', 'es': 'MeetFund · Startups e inversores conectan. Rondas con fuente',
         'fr': 'MeetFund · Rencontre startups-investisseurs. Levées sourcées', 'de': 'MeetFund · Startups treffen Investoren. Runden mit Quellen',
         'it': 'MeetFund · Startup e investitori si trovano. Round con fonti', 'pt': 'MeetFund · Startups conhecem investidores. Rondas com fonte'}
DESC = {'en': 'Investors and startups find each other by sector, stage, region and ticket, on top of funding rounds from around the world, each with its source.',
        'es': 'Encuentra startups o inversores que encajan contigo por sector, fase, región y ticket, sobre rondas de todo el mundo, cada una con su fuente.',
        'fr': 'Trouvez les startups ou les investisseurs qui vous correspondent par secteur, stade, région et ticket, sur des levées du monde entier, avec leur source.',
        'de': 'Finden Sie passende Startups oder Investoren nach Sektor, Phase, Region und Ticket – auf Basis von Finanzierungsrunden aus aller Welt, jede mit Quelle.',
        'it': 'Trova startup o investitori in linea con te per settore, fase, regione e ticket, sui round di tutto il mondo, ognuno con la sua fonte.',
        'pt': 'Encontre startups ou investidores à sua medida por setor, fase, região e ticket, com base em rondas de todo o mundo, cada uma com a sua fonte.'}
for lg in LANGS:
    if len(TITLE[lg]) > 60 or len(DESC[lg]) > 155:
        print(f'warning: the {lg} title ({len(TITLE[lg])}) or description ({len(DESC[lg])}) is longer than search results show')
# link previews: docs/og/og-<lang>.jpg, 1200x630, made once by scripts/render_og.py; this line is the text on the image
OG_LINE = {'en': 'Startups meet investors, on top of funding rounds from around the world, each with its source.',
           'es': 'Startups e inversores se encuentran, sobre rondas de todo el mundo, cada una con su fuente.',
           'fr': 'Startups et investisseurs se rencontrent, sur des levées du monde entier, chacune avec sa source.',
           'de': 'Startups treffen Investoren, auf Basis von Finanzierungsrunden aus aller Welt, jede mit Quelle.',
           'it': 'Startup e investitori si incontrano, sui round di tutto il mondo, ognuno con la sua fonte.',
           'pt': 'Startups e investidores encontram-se, sobre rondas de todo o mundo, cada uma com a sua fonte.'}
LOCALE = {'en': 'en_GB', 'es': 'es_ES', 'fr': 'fr_FR', 'de': 'de_DE', 'it': 'it_IT', 'pt': 'pt_PT'}
# what search engines read about the data (schema.org Dataset): only what is true of it, no licence is claimed
DATASET = {
    'en': ('Startup funding rounds worldwide',
           'Startup funding rounds from around the world, read automatically from public news articles: company, amount (converted to euros), stage, '
           'sector, country, investors and the article that reported each round. Figures are as reported by the press and are not independently verified.',
           ['startup funding', 'funding rounds', 'venture capital', 'startups', 'investors']),
    'es': ('Rondas de financiación de startups de todo el mundo',
           'Rondas de financiación de startups de todo el mundo, leídas automáticamente de artículos de prensa públicos: empresa, importe (convertido a euros), '
           'fase, sector, país, inversores y el artículo que publicó cada ronda. Las cifras son las que publica la prensa y no se verifican de forma independiente.',
           ['financiación de startups', 'rondas de financiación', 'capital riesgo', 'startups', 'inversores']),
    'fr': ('Levées de fonds des startups du monde entier',
           'Levées de fonds des startups du monde entier, lues automatiquement dans des articles de presse publics : entreprise, montant (converti en euros), '
           'stade, secteur, pays, investisseurs et l’article qui a annoncé chaque levée. Les chiffres sont ceux de la presse et ne sont pas vérifiés de façon indépendante.',
           ['levées de fonds', 'financement des startups', 'capital-risque', 'startups', 'investisseurs']),
    'de': ('Finanzierungsrunden von Startups weltweit',
           'Finanzierungsrunden von Startups aus aller Welt, automatisch aus öffentlichen Presseartikeln gelesen: Unternehmen, Betrag (in Euro umgerechnet), '
           'Phase, Sektor, Land, Investoren und der Artikel, der über jede Runde berichtet hat. Die Zahlen stammen aus der Presse und werden nicht unabhängig geprüft.',
           ['Startup-Finanzierung', 'Finanzierungsrunden', 'Risikokapital', 'Startups', 'Investoren']),
    'it': ('Round di finanziamento delle startup in tutto il mondo',
           'Round di finanziamento delle startup di tutto il mondo, letti automaticamente da articoli di stampa pubblici: azienda, importo (convertito in euro), '
           'fase, settore, paese, investitori e l’articolo che ha riportato ogni round. Le cifre sono quelle della stampa e non sono verificate in modo indipendente.',
           ['finanziamento delle startup', 'round di finanziamento', 'venture capital', 'startup', 'investitori']),
    'pt': ('Rondas de financiamento de startups de todo o mundo',
           'Rondas de financiamento de startups de todo o mundo, lidas automaticamente de artigos de imprensa públicos: empresa, montante (convertido em euros), '
           'fase, setor, país, investidores e o artigo que noticiou cada ronda. Os valores são os publicados pela imprensa e não são verificados de forma independente.',
           ['financiamento de startups', 'rondas de financiamento', 'capital de risco', 'startups', 'investidores']),
}
# for readers and crawlers without JavaScript: what MeetFund is, and where the data is
NOSCRIPT = {
    'en': ('MeetFund · Where startups and investors meet',
           'Investors and startups find each other by sector, stage, region and ticket, on top of a database of startup funding rounds from around the world, '
           'each linked to the article that reported it.',
           'The directory and its filters need JavaScript. Without it, the rounds are available as data:'),
    'es': ('MeetFund · Donde startups e inversores se encuentran',
           'Inversores y startups se encuentran por sector, fase, región y ticket, sobre una base de datos de rondas de startups de todo el mundo, '
           'cada una enlazada al artículo que la publicó.',
           'El directorio y sus filtros necesitan JavaScript. Sin él, tienes las rondas en formato de datos:'),
    'fr': ('MeetFund · Là où startups et investisseurs se rencontrent',
           'Investisseurs et startups se trouvent par secteur, stade, région et ticket, à partir d’une base de levées de fonds du monde entier, '
           'chacune reliée à l’article qui l’a annoncée.',
           'L’annuaire et ses filtres nécessitent JavaScript. Sans JavaScript, vous trouverez les levées sous forme de données :'),
    'de': ('MeetFund · Wo Startups und Investoren zusammenfinden',
           'Investoren und Startups finden einander nach Sektor, Phase, Region und Ticket – auf Basis einer Datenbank mit Finanzierungsrunden aus aller Welt, '
           'jede mit dem Artikel verlinkt, der darüber berichtet hat.',
           'Das Verzeichnis und seine Filter benötigen JavaScript. Ohne JavaScript finden Sie die Runden hier als Daten:'),
    'it': ('MeetFund · Dove startup e investitori si incontrano',
           'Investitori e startup si trovano per settore, fase, regione e ticket, a partire da un database di round di startup di tutto il mondo, '
           'ognuno collegato all’articolo che lo ha riportato.',
           'La directory e i suoi filtri richiedono JavaScript. Senza, trovi i round come dati:'),
    'pt': ('MeetFund · Onde startups e investidores se encontram',
           'Investidores e startups encontram-se por setor, fase, região e ticket, a partir de uma base de dados de rondas de startups de todo o mundo, '
           'cada uma ligada ao artigo que a noticiou.',
           'O diretório e os seus filtros precisam de JavaScript. Sem JavaScript, as rondas estão disponíveis como dados:'),
}
esc = lambda s: html.escape(s, quote=True)


# Google Search Console: the content of the meta tag it gives for the URL-prefix property of SITE (empty: no tag)
GSC_TOKEN = ''


def seo_head(lg, url):
    """og and twitter cards, and one JSON-LD script (WebSite and Dataset), for the page of language lg"""
    tags = [f'<meta property="og:site_name" content="MeetFund">', f'<meta property="og:locale" content="{LOCALE[lg]}">']
    tags += [f'<meta property="og:locale:alternate" content="{LOCALE[x]}">' for x in LANGS if x != lg]
    img = next((f'og/og-{x}.jpg' for x in (lg, 'en') if os.path.exists(os.path.join(OUT, 'og', f'og-{x}.jpg'))), None)
    if img:
        alt_txt = esc('MeetFund: ' + OG_LINE[lg if img.endswith(f'-{lg}.jpg') else 'en'])
        tags += [f'<meta property="og:image" content="{SITE}{img}">', '<meta property="og:image:type" content="image/jpeg">',
                 '<meta property="og:image:width" content="1200">', '<meta property="og:image:height" content="630">',
                 f'<meta property="og:image:alt" content="{alt_txt}">']
    else:
        print('warning: no docs/og image (run scripts/render_og.py): pages go out without a preview picture')
    tags += ['<meta name="twitter:card" content="summary_large_image">', f'<meta name="twitter:title" content="{esc(TITLE[lg])}">',
             f'<meta name="twitter:description" content="{esc(DESC[lg])}">']
    if img:
        tags += [f'<meta name="twitter:image" content="{SITE}{img}">', f'<meta name="twitter:image:alt" content="{alt_txt}">']
    name, about, kw = DATASET[lg]
    ld = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'WebSite', '@id': url + '#website', 'name': 'MeetFund', 'url': url, 'inLanguage': lg, 'description': DESC[lg]},
        {'@type': 'Dataset', '@id': url + '#rounds', 'name': name, 'description': about, 'url': url, 'inLanguage': lg, 'keywords': kw,
         'isAccessibleForFree': True, 'creator': {'@type': 'Organization', 'name': 'MeetFund', 'url': SITE},
         'spatialCoverage': 'Worldwide', 'temporalCoverage': f"{res['since']}/{res['updated']}", 'dateModified': built[:10],
         'distribution': [{'@type': 'DataDownload', 'encodingFormat': 'application/json', 'contentUrl': SITE + 'rounds.json'}]}]}
    js = json.dumps(ld, ensure_ascii=False, separators=(',', ':'))
    js = js.replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')
    tags.append(f'<script type="application/ld+json">{js}</script>')
    return '\n'.join(tags)


def noscript(lg):
    h, p1, p2 = NOSCRIPT[lg]
    return (f'<noscript><div style="max-width:760px;margin:0 auto;padding:24px 20px"><h2>{esc(h)}</h2><p>{esc(p1)}</p>'
            f'<p>{esc(p2)} <a href="{SITE}rounds.json">rounds.json</a></p></div></noscript>')


tpl = open(os.path.join(SRC, 'index.html')).read()
from cssfallback import ld_fallback  # noqa: E402  (colours for browsers without light-dark(): iOS before 17.5)
try:
    tpl, css_warn = ld_fallback(tpl)
except Exception as ex:  # never block the build on it
    css_warn = [f'css fallback skipped: {ex}']
for w in css_warn:
    print('warning:', w)
for ph in ('%SEO%', '%NOSCRIPT%'):
    if ph not in tpl:
        print(f'warning: src/index.html has no {ph} placeholder; that part of the page is left out')
alt = ''.join(f'<link rel="alternate" hreflang="{lg}" href="{SITE}{"" if lg == "en" else lg + "/"}">' for lg in LANGS) + \
      f'<link rel="alternate" hreflang="x-default" href="{SITE}">'
from prerender import read_i18n, prerender  # noqa: E402
try:
    I18N, pre_warn = read_i18n(open(os.path.join(SRC, 'i18n.js')).read())
except Exception as ex:  # never block the build on the prerender
    I18N, pre_warn = None, [f'prerender skipped: {ex}']
from legal import build_legal, build_404  # noqa: E402
try:  # the privacy policy and legal notice: a draft with [RELLENAR] gaps until data/legal.json names the owner
    LEGAL_ON = build_legal(OUT, LANGS, SITE, os.path.join(ROOT, 'data', 'legal.json'), os.path.join(ROOT, 'legal'))
except Exception as ex:
    LEGAL_ON = False
    print('warning: legal pages skipped:', ex)
LEGAL_LINKS = '<a href="privacy.html" data-t="ft.priv"></a><a href="legal.html" data-t="ft.legal"></a>' if LEGAL_ON else ''
print('legal pages', {'final': 'on', 'draft': 'DRAFT: [RELLENAR] gaps until data/legal.json names the owner (owner, id, address, email) and the mailer'}.get(LEGAL_ON, 'off (a text in legal/ is missing)'))
try:
    build_404(OUT, LANGS, SITE)
except Exception as ex:
    print('warning: 404 page skipped:', ex)
for lg in LANGS:
    url = SITE + ('' if lg == 'en' else lg + '/')
    page = (tpl.replace('%LANG%', lg).replace('%PATHLANG%', '' if lg == 'en' else lg).replace('%ROOT%', '' if lg == 'en' else '../')
            .replace('%TITLE%', esc(TITLE[lg])).replace('%DESC%', esc(DESC[lg])).replace('%ALT%', alt)
            .replace('%URL%', url).replace('%SITE%', SITE).replace('%LEGAL%', LEGAL_LINKS).replace('%LEGALON%', '1' if LEGAL_ON else '').replace('%BASESIZE%', str(os.path.getsize(os.path.join(OUT, 'rounds.json'))))
            .replace('%SEO%', seo_head(lg, url) + (f'<meta name="google-site-verification" content="{esc(GSC_TOKEN)}">' if GSC_TOKEN else '')).replace('%NOSCRIPT%', noscript(lg)))
    assert '%' + 'SEO%' not in page and '%' + 'NOSCRIPT%' not in page
    if I18N is not None:  # the translated strings in the static page, for crawlers and readers without JavaScript
        try:
            page, w = prerender(page, lg, I18N, SITE)
            pre_warn += w
        except Exception as ex:
            pre_warn.append(f'prerender {lg} skipped: {ex}')
    d = OUT if lg == 'en' else os.path.join(OUT, lg)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, 'index.html'), 'w').write(page)
for w in dict.fromkeys(pre_warn):
    print('warning:', w)
i18n = open(os.path.join(SRC, 'i18n.js')).read()
assert '/*WORLD*/[]' in i18n, 'src/i18n.js lost its /*WORLD*/[] placeholder'
open(os.path.join(OUT, 'i18n.js'), 'w').write(i18n.replace('/*WORLD*/[]', json.dumps(WORLD, ensure_ascii=False, separators=(',', ':'))))
shutil.copy(os.path.join(SRC, 'globe.js'), os.path.join(OUT, 'globe.js'))
open(os.path.join(OUT, '.nojekyll'), 'w').write('')
open(os.path.join(OUT, 'robots.txt'), 'w').write(f'User-agent: *\nAllow: /\nSitemap: {SITE}sitemap.xml\n')
# GitHub Pages serves a domain of its own when docs/CNAME names it; without one the file must not be there
_cname = os.path.join(OUT, 'CNAME')
if SITE != PAGES:
    open(_cname, 'w').write(SITE.split('/')[2] + '\n')
elif os.path.exists(_cname):
    os.remove(_cname)
# IndexNow (Bing, Yandex, Seznam, Naver): the key file that proves the site is ours; scripts/indexnow.py tells them what changed
INDEXNOW = 'bb477106f1d4fb565d56d2e7d81ab90e'
open(os.path.join(OUT, INDEXNOW + '.txt'), 'w').write(INDEXNOW)
today = datetime.date.today().isoformat()
hl = ''.join(f'<xhtml:link rel="alternate" hreflang="{lg}" href="{SITE}{"" if lg == "en" else lg + "/"}"/>' for lg in LANGS) + \
     f'<xhtml:link rel="alternate" hreflang="x-default" href="{SITE}"/>'
open(os.path.join(OUT, 'sitemap.xml'), 'w').write('<?xml version="1.0" encoding="UTF-8"?>\n'
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' +
    ''.join(f'<url><loc>{SITE}{"" if lg == "en" else lg + "/"}</loc><lastmod>{today}</lastmod><changefreq>daily</changefreq>{hl}</url>\n' for lg in LANGS) +
    '</urlset>\n')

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
