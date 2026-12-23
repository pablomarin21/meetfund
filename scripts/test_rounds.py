"""Checks of how reports become rounds: monthly recaps (pipeline/recap.py), the guards of the daily reading (pipeline/ingest.py)
and the rounds of the last build (docs/rounds.json).

    python3 -I scripts/test_rounds.py           # after a build
"""
import collections, datetime, importlib.util, json, os, re, sys, unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, 'pipeline', name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
recap, ingest = load('recap'), load('ingest')

fails = []
def chk(name, ok, info=''):
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else f'  {info}'))
    if not ok:
        fails.append(name)

print('rounds: monthly recaps')
d = datetime.date
for title, want in {
        'The October 2026 US Venture Capital Funding Report': (d(2026, 10, 1), d(2026, 10, 31)),
        'The December 2026 New York Tech Funding Report': (d(2026, 12, 1), d(2026, 12, 31)),
        'The 15 Largest US Funding Rounds of August 2026': (d(2026, 8, 1), d(2026, 8, 31)),
        'The Largest NYC Tech Startup Funding Rounds of February 2028': (d(2028, 2, 1), d(2028, 2, 29)),
        'The AlleyWatch Startup Daily Funding Report: 10/14/2026': None,
        'From Cyera To GIVA: Indian Startups Raised $300 Mn This Week': None,
        'European tech weekly recap: more than 60 tech funding deals worth over €1.2 billion': None,
        'Marble raises $11M in November 2026 to sell more tables': None}.items():
    chk(f'{title!r} covers {want and want[0].strftime("%B %Y") or "no month"}', recap.month(title) == want, recap.month(title))

print('rounds: the guards of the daily reading')
table = 'Rank | Company | Amount\n1 | OpenAI | $11B | Late\n2 | Zipline | $1.5B | Late\n3 | Torus | $500.0M | Late\n14 | Tiny | $12M | Seed'
chk('a big row of a table that no object has is asked about', ingest.missing_rows(table, [1.5e9, 5e8]) == ['OpenAI (11B)'], ingest.missing_rows(table, [1.5e9, 5e8]))
chk('nothing is asked when every big row is there, whatever the small ones', ingest.missing_rows(table, [1.1e10, 1.5e9, 5e8]) == [])
known = {str(i): {'es': 'Tecnología de visión para fábricas.', 'fr': 'Un modèle.', 'de': 'Software für Ärzte.', 'it': 'Qualità.', 'pt': 'Saúde.'} for i in range(6)}
dic = ingest.accents(known)
chk('a word that lost its accent is asked about', ingest.bare_words({'es': 'Tecnologia para robots.', 'de': 'Software fur Kliniken.'}, dic) ==
    ['es: Tecnologia -> tecnología', 'de: fur -> für'], ingest.bare_words({'es': 'Tecnologia para robots.', 'de': 'Software fur Kliniken.'}, dic))
chk('a well written text passes', ingest.bare_words({'es': 'Tecnología para robots.', 'fr': 'Des modèles.'}, dic) == [])

print('rounds: the published data')
D = json.load(open(os.path.join(ROOT, 'docs', 'rounds.json')))
R = D['rounds']
slug = lambda s: re.sub(r'[^a-z0-9]+', '', unicodedata.normalize('NFD', s).encode('ascii', 'ignore').decode().lower())
of = lambda name: sorted((r for r in R if slug(r['c']) == slug(name) and r['k'] != 'fund'), key=lambda r: r['d'])
day = datetime.date.fromisoformat
START = '2026-09-14'  # the first day the register reads
early = [(r['c'], r['d']) for r in R if r['d'] < START]
chk('nothing is from before the register starts', D['since'] == START and not early, (D['since'], early[:5]))
late = [(r['c'], r['d']) for r in R if r['d'] > D['updated']]
chk('nothing is dated after the last update', not late, late[:5])
ids = collections.Counter(r['i'] for r in R)
chk('every id is there once', max(ids.values()) == 1, [i for i, n in ids.items() if n > 1][:5])

groups = collections.defaultdict(list)
for r in R:
    groups[(slug(r['c']), r.get('h', 1), r['k'])].append(r)
twice = [(a['c'], a['at'], a['d'], b['d']) for g in groups.values() for i, a in enumerate(g) for b in g[i + 1:]
         if a['a'] and b['a'] and abs(a['a'] - b['a']) / max(a['a'], b['a']) < 0.05 and abs((day(a['d']) - day(b['d'])).days) <= 45]
chk('no company has the same amount twice within 45 days', not twice, twice[:5])

# rounds the first audits found reported several times under two names, by a recap or weeks later
for name, n in (('Ramp', 2), ('Cognition', 1), ('Zipline', 1), ('OpenAI', 1), ('Sierra', 1), ('Shield AI', 1), ('Humyn Labs', 1)):
    chk(f'{name}: {n} round{"s" if n > 1 else ""}', len(of(name)) == n, [(r['i'], r['d'], r['at']) for r in of(name)])
for name in ('Crusoe', 'Fluidstack'):
    chk(f'{name} (announced before the register starts) is not here', of(name) == [], [(r['i'], r['d']) for r in of(name)])

print('rounds: companies that share a name')
m = {r['i']: r.get('h', 1) for r in of('Marble')}
chk('the three Marble are three companies', len(m) == 3 and len(set(m.values())) == 3, m)
chk('the two rounds of Ramp are of one company', len({r.get('h', 1) for r in of('Ramp')}) == 1)
bad = [(a['c'], a.get('dm'), b.get('dm')) for g in groups.values() for a in g for b in g if a.get('dm') and b.get('dm') and a['dm'] != b['dm']]
chk('no company has two websites', not bad, bad[:5])

print('rounds: names')
names = {x for r in R for x in (r.get('v') or []) + (r.get('l') or [])}
short = sorted(names & {'GV', 'IQT', 'EIB', 'a16z', 'HV', 'Lightspeed', 'Coatue Management'})
chk('no investor is left under its short name', not short, short)
named = {1050022}  # Nuance Labs (Seattle): its report names Lightspeed India Partners in full
who = [(r['c'], r['co']) for r in R if 'Lightspeed India Partners' in (r.get('v') or []) and r['co'] != 'India' and r['i'] not in named]
chk('a plain "Lightspeed" is Lightspeed India Partners only in an Indian company', not who, who)
lone = [r['c'] for r in R for x in r.get('l') or [] if x not in (r.get('v') or [])]
chk('whoever leads a round is also in its list of investors', not lone, lone[:5])

print(f'\n{len(fails)} failed' if fails else '\nall passed')
sys.exit(1 if fails else 0)
