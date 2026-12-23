"""Checks of the investor-name merge (pipeline/aliases.py and data/aliases.json), and of the published data after a build.

    python3 -I scripts/test_aliases.py          # needs docs/rounds.json from a build that used the current data/aliases.json
"""
import collections, importlib.util, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location('aliases', os.path.join(ROOT, 'pipeline', 'aliases.py'))
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)

fails = []
def chk(name, ok, info=''):
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else f'  {info}'))
    if not ok:
        fails.append(name)

# the build's automatic rule: the slug, without one generic suffix (build.py: base(slug(x)))
SUF = ('capital', 'ventures', 'venturecapital', 'partners', 'vc', 'investments', 'group', 'management', 'gmbh', 'ltd', 'ab', 'bv', 'sa', 'sgr', 'llc', 'inc')
def key(x):
    s = re.sub(r'[^a-z0-9]+', '', x.lower())
    for suf in SUF:
        if s.endswith(suf) and len(s) - len(suf) >= 4:
            return s[:-len(suf)]
    return s
D = lambda *pairs: {frozenset(p) for p in pairs}

print('aliases: the rules')
counts = {'Insight Partners': 16, 'Insight Venture Partners': 1, 'Lightspeed Venture Partners': 23, 'Lightspeed': 9, 'Founders Fund': 10,
          'Founders Capital': 1, 'Acme Ventures': 2, 'Acme': 3, 'Twenty Minute VC': 1, 'Kite': 1, 'Kite Capital': 4}
same = {'Insight Venture Partners': 'Insight Partners', 'Twenty Minute VC': '20VC'}
diff = D(('Lightspeed', 'Lightspeed Venture Partners'), ('Founders Fund', 'Founders Capital'), ('Acme', 'Acme Ventures'))
c, refused = A.canon(counts, key, same, diff)
chk('a spelling in same counts under its name', c['Insight Venture Partners'] == 'Insight Partners' and c['Insight Partners'] == 'Insight Partners')
chk('the name same sends to wins even when it is not in the data yet', c['Twenty Minute VC'] == '20VC')
chk('Lightspeed and Lightspeed Venture Partners stay two firms', c['Lightspeed'] == 'Lightspeed' and c['Lightspeed Venture Partners'] == 'Lightspeed Venture Partners')
chk('Founders Fund and Founders Capital stay two firms', c['Founders Fund'] == 'Founders Fund' and c['Founders Capital'] == 'Founders Capital')
chk('different stops the automatic suffix rule, and says so', c['Acme'] == 'Acme' and c['Acme Ventures'] == 'Acme Ventures' and
    set(map(frozenset, refused)) == D(('Acme', 'Acme Ventures')), refused)
chk('without an entry, the suffix rule still merges, under the most used spelling', c['Kite'] == 'Kite Capital' and c['Kite Capital'] == 'Kite Capital')
c2, _ = A.canon(counts, key, same, D(('Lightspeed', 'Lightspeed Venture Partners'), ('Founders Fund', 'Founders Capital')))
chk('the suffix rule merges Acme Ventures into Acme once the pair is not kept apart', c2['Acme Ventures'] == 'Acme' and c2['Acme'] == 'Acme')
c3, _ = A.canon({'A one': 1, 'A two': 1, 'A three': 5}, key, {'A one': 'A two', 'A two': 'A three'}, set())
chk('a chain of aliases ends at its last name', c3['A one'] == 'A three' and c3['A two'] == 'A three')
chk('a loop of aliases ends, and check() reports it', A.resolve('X', {'X': 'Y', 'Y': 'X'}) in ('X', 'Y') and
    any('loop' in e for e in A.check({'X': 'Y', 'Y': 'X'}, set())))
chk('check() reports a pair that is both merged and kept apart', any('same and in different' in e for e in A.check({'P': 'Q'}, D(('P', 'Q')))))
c4, _ = A.canon({'Big': 9, 'Big Capital': 1, 'Other': 2}, key, {'Other': 'Big Capital'}, D(('Big', 'Other')))
chk('different also holds when the link goes through a third name', c4['Other'] != c4['Big'], c4)
c5, _ = A.canon({'Acme Capital SGR': 3, 'Acme Capital Sgr': 1, 'Acme Capital': 2}, key, {'Acme Capital SGR': 'Acme Capital'}, set())
chk('a spelling the suffix rule tied to an aliased one follows it', set(c5.values()) == {'Acme Capital'}, c5)

print('aliases: the report')
cnt = {'Valor Equity Partners': 7, 'Valor Capital Group': 2, 'Valor': 1, 'Lux Capital': 11}
dub = A.doubtful(cnt, {}, D(('Valor Equity Partners', 'Valor Capital Group')))
chk('names with the same core words and no decision are doubtful', [x for _, x in dub] == [['Valor Equity Partners', 'Valor Capital Group', 'Valor']], dub)
dub = A.doubtful(cnt, {}, D(('Valor Equity Partners', 'Valor Capital Group'), ('Valor', 'Valor Capital Group'), ('Valor', 'Valor Equity Partners')))
chk('a group whose pairs are all kept apart leaves the list', dub == [], dub)
page = A.report(cnt, collections.defaultdict(collections.Counter, {'Valor': collections.Counter({'United States': 1})}),
                {'Lux Capital Management, LLC': 'Lux Capital'}, {}, set())
chk('the report lists the doubtful names with rounds and countries, and the merges done',
    'Valor (1 ronda; United States)' in page and 'Lux Capital ← Lux Capital Management, LLC' in page, page[:400])

print('aliases: data/aliases.json')
SAME, DIFF = A.load()
chk('the file has no loops, names sent to themselves or pairs both merged and kept apart', A.check(SAME, DIFF) == [], A.check(SAME, DIFF))
brief = ['Insight Partners', 'Insight Venture Partners', 'Lux Capital', 'Lux Capital Management, LLC', 'Madrona', 'Madrona Venture Group',
         'Crane Venture Partners', 'Crane Ventures', 'European Innovation Council (EIC) Fund', 'European Innovation Council Fund (EIC Fund)',
         'EIC Fund', 'Clearlake Capital', 'Clearlake Capital Group', 'Wellington Capital Management', 'Wellington Management',
         'Lightspeed', 'Lightspeed Venture Partners', 'Founders Fund', 'Founders Capital']
c, _ = A.canon({x: 1 for x in brief}, key, SAME, DIFF)
groups = [('Insight Partners', 'Insight Venture Partners'), ('Lux Capital', 'Lux Capital Management, LLC'), ('Madrona', 'Madrona Venture Group'),
          ('Crane Venture Partners', 'Crane Ventures'), ('EIC Fund', 'European Innovation Council (EIC) Fund', 'European Innovation Council Fund (EIC Fund)'),
          ('Clearlake Capital', 'Clearlake Capital Group'), ('Wellington Capital Management', 'Wellington Management')]
for g in groups:
    chk(f'one firm: {" / ".join(g)}', len({c[x] for x in g}) == 1, {x: c[x] for x in g})
for a, b in (('Lightspeed', 'Lightspeed Venture Partners'), ('Founders Fund', 'Founders Capital')):
    chk(f'two firms: {a} / {b}', c[a] != c[b])

print('aliases: the published data')
R = json.load(open(os.path.join(ROOT, 'docs', 'rounds.json')))
names = collections.Counter(x for r in R['rounds'] for x in dict.fromkeys((r.get('v') or []) + (r.get('l') or [])))
left = sorted(x for x in SAME if x in names and A.resolve(x, SAME) != x)
chk('no spelling that aliases.json merges is left in rounds.json', left == [], left[:8])
# build.py writes a plain "Lightspeed" in full: Lightspeed India Partners in an Indian company, Lightspeed Venture Partners in any other
both = [(a, b) for a, b in (('Lightspeed India Partners', 'Lightspeed Venture Partners'), ('Founders Fund', 'Founders Capital')) if a in names and b in names]
chk('the firms kept apart are both still there', len(both) == 2, both)
two = [r.get('c') for r in R['rounds'] for x in r.get('v') or [] if x in SAME]
chk('no round lists a merged spelling', two == [], two[:5])
chk('the report for the owner was written', os.path.exists(os.path.join(ROOT, 'data', 'duplicados.md')))

print(f'\n{len(fails)} failed' if fails else '\nall passed')
sys.exit(1 if fails else 0)
