"""Investor names: one firm written several ways is counted as one (data/aliases.json, applied by build.py before anything is counted).

data/aliases.json
  same       {spelling: the name it counts under}
  different  [[a, b], ...]: names that look alike but are other firms. They are never merged across rounds, not even by the
             automatic rule (one slug is the other plus Capital, Partners...). One round that names both spellings of one root
             still lists one firm (build.py, as before).

report() lists the names that may still be one firm (the same words once Capital, Fund, LLC... are left out), for a person to decide.
"""
import collections, json, pathlib, re, unicodedata

FILE = pathlib.Path(__file__).resolve().parent.parent / 'data' / 'aliases.json'


def load(path=FILE):
    """(same, different): the spellings to merge, and the pairs never to merge, as a set of frozensets."""
    j = json.loads(pathlib.Path(path).read_text())
    return dict(j.get('same', {})), {frozenset(p) for p in j.get('different', []) if len(set(p)) == 2}


def resolve(x, same):
    """The name x counts under, following a chain (a -> b -> c). A loop stops instead of running forever (check() reports it)."""
    seen = {x}
    while x in same and same[x] not in seen:
        x = same[x]
        seen.add(x)
    return x


def check(same, different):
    """Mistakes in the file: a loop, a name sent to itself, or a pair both merged and kept apart."""
    out = []
    for a, b in same.items():
        if a == b:
            out.append(f'{a!r} is sent to itself')
        t = resolve(a, same)
        if t in same:
            out.append(f'{a!r} is in a loop of aliases')
        if frozenset((a, t)) in different:
            out.append(f'{a!r} -> {t!r} is in same and in different')
    return out


class _Sets:
    """Names joined into firms (union-find) that never puts two names declared different in one firm."""

    def __init__(self, different):
        self.up, self.members, self.different = {}, {}, different

    def find(self, x):
        if x not in self.up:
            self.up[x], self.members[x] = x, {x}
        while self.up[x] != x:
            self.up[x] = self.up[self.up[x]]
            x = self.up[x]
        return x

    def join(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return True
        A, B = self.members[ra], self.members[rb]
        if any((p in A and q in B) or (q in A and p in B) for p, q in map(tuple, self.different)):
            return False
        if len(A) < len(B):
            ra, rb, A, B = rb, ra, B, A
        self.up[rb] = ra
        A |= B
        del self.members[rb]
        return True


def canon(counts, key, same, different):
    """counts {name: rounds}; key(name): the automatic merge key (the build's slug without one generic suffix).

    Returns ({name: the name it counts under} for every name in counts, [(a, b) merges the key asked for and different refused]).
    A firm counts under the name the aliases send it to; with none, under its most used spelling (on a tie, the longer, then the
    one seen first: counts keeps the order of the rounds)."""
    S = _Sets(different)
    for x in counts:
        S.find(x)
        t = resolve(x, same)
        if t != x:
            S.join(x, t)
    refused, by = [], collections.defaultdict(list)
    for x in counts:  # its own key and the key of the name it is sent to: CDP Venture Capital Sgr stays with CDP Venture Capital SGR
        for k in dict.fromkeys((key(x), key(resolve(x, same)))):
            by[k].append(x)
    for xs in by.values():
        for i, y in enumerate(xs[1:], 1):
            if not any(S.join(x, y) for x in xs[:i]):
                refused.append((xs[0], y))
    targets = {resolve(x, same) for x in same}
    first = {x: i for i, x in enumerate(counts)}  # on a tie, the spelling seen first, as the build always did
    out = {}
    for xs in S.members.values():
        pick = [x for x in xs if x in targets] or list(xs)
        best = max(pick, key=lambda x: (counts.get(x, 0), len(x), -first.get(x, len(first))))
        for x in xs:
            if x in counts:
                out[x] = best
    return out, refused


LEGAL = {'llc', 'inc', 'ltd', 'limited', 'gmbh', 'ag', 'sa', 'sas', 'sarl', 'bv', 'nv', 'ab', 'as', 'oy', 'plc', 'lp', 'llp', 'pte', 'pty',
         'co', 'corp', 'corporation', 'company', 'sgr', 'spa', 'srl', 'kg', 'se'}
GENERIC = {'capital', 'ventures', 'venture', 'partners', 'partner', 'management', 'group', 'fund', 'funds', 'investments', 'investment',
           'invest', 'investors', 'vc', 'holdings', 'holding', 'advisors', 'advisers', 'equity', 'growth', 'asset', 'assets', 'the', 'and',
           'of', 'global', 'fonds'}


def core(name):
    """The words of a name that tell firms apart: no accents, no (acronym), no Capital, Fund, LLC..."""
    s = unicodedata.normalize('NFD', name).encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'\([^)]*\)', ' ', s).replace('&', ' and ')
    return ' '.join(t for t in re.split(r'[^a-z0-9]+', s) if t and t not in LEGAL and t not in GENERIC)


def doubtful(counts, same, different):
    """Groups of names (after the merge) that share their core words and are not all declared different: [(core, [names])]."""
    g = collections.defaultdict(set)
    for x in counts:
        c = core(x)
        if c:
            g[c].add(x)
    out = []
    for c, xs in g.items():
        xs = sorted(xs, key=lambda x: (-counts[x], x))
        if len(xs) > 1 and any(frozenset((a, b)) not in different for i, a in enumerate(xs) for b in xs[i + 1:]):
            out.append((c, xs))
    return sorted(out, key=lambda cx: (-sum(counts[x] for x in cx[1]), cx[0]))


def report(counts, countries, merged, same, different):
    """A page in Spanish for the person who decides: the names that may still be one firm, and what was already merged.

    counts {name: rounds} after the merge; countries {name: Counter of the countries of its rounds}; merged {spelling: name} applied."""
    dub = doubtful(counts, same, different)
    L = ['# Inversores: posibles duplicados', '',
         'Lo genera `build.py` en cada compilación. Los nombres de abajo comparten las mismas palabras una vez quitadas «Capital», '
         '«Ventures», «Fund», «LLC»… y todavía cuentan como firmas distintas. Para decidir, escribe en `data/aliases.json`:', '',
         '- si son la misma firma: en `same`, `"Nombre que sobra": "Nombre que se queda"`;',
         '- si son firmas distintas: en `different`, `["Nombre A", "Nombre B"]`, y desaparecen de esta lista.', '',
         f'Dudosos: {len(dub)} grupos. Ya unidos: {len(merged)} grafías. Separados a propósito: {len(different)} pares.', '']
    for c, xs in dub:
        L.append(f'- **{c}**: ' + ' · '.join(
            f'{x} ({counts[x]} {"ronda" if counts[x] == 1 else "rondas"}; {", ".join(k for k, _ in countries[x].most_common(2)) or "?"})'
            for x in xs))
    L += ['', '## Ya unidos', '']
    by = collections.defaultdict(list)
    for x, y in merged.items():
        by[y].append(x)
    for y in sorted(by, key=str.lower):
        L.append(f'- {y} ← ' + ' · '.join(sorted(by[y])))
    L += ['', '## Separados a propósito', '']
    for p in sorted(sorted(p) for p in different):
        L.append(f'- {p[0]} ≠ {p[1]}')
    return '\n'.join(L) + '\n'
