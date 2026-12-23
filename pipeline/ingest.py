"""Checks work/extracted_<slot>.json (written by the extraction step, see pipeline/EXTRACT.md) against the batch work/new_<slot>.jsonl and merges it
into data/extracted.json and data/what_i18n.json. Refuses the whole file if any object breaks the schema, and says why.
Two doubts are asked only once, because they can be right as they are: a big row of a ranking table with no object, and a translation that
seems to have lost its accents. Run it again with nothing changed and they are accepted.
Run: python3 -I pipeline/ingest.py --slot 1
"""
import collections, json, os, re, sys, time, unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D, WORK = os.path.join(ROOT, 'data'), os.path.join(ROOT, 'work')
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
from world import country  # noqa: E402

KINDS = ('round', 'fund', 'grant', 'other')
STAGES = ('Pre-seed', 'Seed', 'Series A', 'Series B', 'Series C', 'Series D+', 'Growth', 'Debt', 'Grant', 'Undisclosed')
SECTORS = ("AI & data", "B2B software", "Fintech", "Health & medtech", "Biotech & pharma", "Energy & climate", "Mobility & logistics",
           "Defence & security", "Cybersecurity", "Space", "Quantum & semiconductors", "Robotics & hardware", "Agrifood",
           "Proptech & construction", "Consumer & commerce", "Edtech & HR", "Legal & govtech", "Industrial & materials", "Other")
LANGS = ('es', 'fr', 'de', 'it', 'pt')
FIELDS = ('id', 'n', 'kind', 'company', 'city', 'country', 'founded', 'amount', 'currency', 'amount_text', 'stage', 'lead_investors', 'investors',
          'sector', 'what')


def wkey(i, n):
    return str(i) if not n else f'{i}.{n}'


def problems(e, want):
    p = []
    if not isinstance(e, dict):
        return ['not an object']
    if e.get('id') not in want:
        p.append(f"id {e.get('id')!r} is not in the batch")
    for k in FIELDS:
        if k not in e:
            p.append(f'missing {k}')
    if not (isinstance(e.get('n'), int) and 0 <= e['n'] < 100):
        p.append('n must be 0, 1, 2…')
    if e.get('kind') not in KINDS:
        p.append(f"kind {e.get('kind')!r}")
    if e.get('kind') == 'other':
        return p
    if not isinstance(e.get('company'), str) or not e['company'].strip():
        p.append('company empty')
    for k in ('city', 'country', 'amount_text'):
        if e.get(k) is not None and not isinstance(e[k], str):
            p.append(f'{k} must be a string or null')
    if isinstance(e.get('country'), str) and e['country'].strip() and not country(e['country']):
        p.append(f"country {e['country']!r} is not an English country name from pipeline/world.json")
    if e.get('founded') is not None and not (isinstance(e['founded'], int) and 1900 < e['founded'] < 2100):
        p.append('founded must be a year or null')
    a = e.get('amount')
    if a is not None and not (isinstance(a, (int, float)) and a > 0):
        p.append('amount must be a positive number or null')
    if a is not None and not (isinstance(e.get('currency'), str) and re.fullmatch(r'[A-Z]{3}', e['currency'])):
        p.append('currency must be an ISO code such as USD when amount is set')
    if e.get('stage') not in STAGES:
        p.append(f"stage {e.get('stage')!r}")
    for k in ('lead_investors', 'investors'):
        if not isinstance(e.get(k), list) or not all(isinstance(x, str) for x in e[k]):
            p.append(f'{k} must be a list of names')
    if e.get('sector') not in SECTORS:
        p.append(f"sector {e.get('sector')!r}")
    if not isinstance(e.get('what'), str) or not 8 <= len(e['what']) <= 200:
        p.append('what must be one sentence (8-200 characters)')
    w = e.get('what_i18n')
    if not isinstance(w, dict) or any(not isinstance(w.get(l), str) or len(w[l]) < 8 for l in LANGS):
        p.append('what_i18n needs es, fr, de, it and pt')
    return p


# "1 | OpenAI | $11B | Late-Stage | SoftBank, MGX": a row of a list article's ranking table
RANK = re.compile(r'^\s*\d{1,2} \| (.{2,80}?) \| [^|\d]{0,4}([\d.,]+)\s?(B|M|bn|billion|m|mn|million)\b')


def missing_rows(text, amounts):
    """The rows of a ranking table worth 100 million or more whose amount no object has: a list was read too fast (OpenAI, Nov 2026)."""
    out = []
    for line in text.split('\n'):
        m = RANK.match(line)
        if not m:
            continue
        try:
            v = float(m.group(2).replace(',', '')) * (1e9 if m.group(3)[0] in 'Bb' else 1e6)
        except ValueError:
            continue
        if v >= 1e8 and not any(abs(a - v) / v < 0.02 for a in amounts):
            out.append(f'{m.group(1).strip()} ({m.group(2)}{m.group(3)})')
    return out


_plain = lambda s: ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


def accents(known):
    """{language: {word without accents: how it is written}}, for the words our own texts almost always write with an accent."""
    out = {}
    for l in LANGS:
        acc, bare = collections.defaultdict(collections.Counter), collections.Counter()
        for w in known.values():
            for x in re.findall(r'[^\W\d_]+', (w.get(l) or '').lower()):
                p = _plain(x)
                (bare.update([x]) if p == x else acc[p].update([x]))
        out[l] = {p: c.most_common(1)[0][0] for p, c in acc.items() if len(p) > 2 and sum(c.values()) >= 5 and bare[p] * 10 <= sum(c.values())}
    return out


def bare_words(w, dic):
    """The words of one translation set that lost their accent: "fundacion" -> "fundación"."""
    return [f'{l}: {x} -> {dic[l][x.lower()]}' for l in LANGS for x in re.findall(r'[^\W\d_]+', w.get(l) or '') if x.lower() in dic[l]]


def lock():
    path = os.path.join(WORK, '.ingest.lock')
    for _ in range(240):
        try:
            os.mkdir(path)
            return path
        except FileExistsError:
            time.sleep(0.5)
    raise SystemExit('another ingest holds work/.ingest.lock; try again')


def main():
    slot = sys.argv[sys.argv.index('--slot') + 1] if '--slot' in sys.argv else 'new'
    src = os.path.join(WORK, f'extracted_{slot}.json')
    batch = os.path.join(WORK, f'new_{slot}.jsonl')
    arts = {a['id']: a for a in (json.loads(l) for l in open(batch) if l.strip())} if os.path.exists(batch) else {}
    want = set(arts)
    if not want:
        print('nothing to ingest'); return 0
    try:
        got = json.load(open(src))
        if not isinstance(got, list):
            raise ValueError('the file must hold a JSON array')
    except (OSError, ValueError) as ex:
        print(f'cannot read {src}: {ex}'); return 1
    bad = {}
    for e in got:
        p = problems(e, want)
        if p:
            k = f"{e.get('id')}.{e.get('n')}" if isinstance(e, dict) else '?'
            bad[k] = bad.get(k, []) + p
    seen, ns = set(), {}
    for e in got:
        if isinstance(e, dict):
            k = (e.get('id'), e.get('n'))
            if k in seen:
                bad.setdefault(f'{k[0]}.{k[1]}', []).append('this id and n appear twice')
            seen.add(k)
            ns.setdefault(e.get('id'), []).append(e)
    for i, es in ns.items():
        if any(x.get('kind') == 'other' for x in es) and len(es) > 1:
            bad.setdefault(str(i), []).append("an article marked 'other' has only one object")
    missing = want - set(ns)
    if missing:
        bad['missing'] = [f'no object for article {i}' for i in sorted(missing)]
    # the two doubts, asked once
    asked = os.path.join(WORK, f'asked_{slot}.json')
    if not bad:
        doubt, dic = [], accents(json.load(open(os.path.join(D, 'what_i18n.json'))))
        for i, a in arts.items():
            for x in missing_rows(a.get('text') or '', [e['amount'] for e in ns[i] if e.get('amount')]) if a.get('multi') else []:
                doubt.append(f'{i}: no object for {x}, a row of its table')
        for e in got:
            words = bare_words(e.get('what_i18n') or {}, dic)
            if words:
                doubt.append(f"{e['id']}.{e['n']}: accents missing in " + '; '.join(words[:6]))
        try:
            before = json.load(open(asked))
        except (OSError, ValueError):
            before = None
        if doubt and before != doubt:
            json.dump(doubt, open(asked, 'w'), ensure_ascii=False)
            print('REFUSED, fix these and run again (if one is right as it is, run again without changing it):')
            for x in doubt:
                print('  ' + x)
            return 1
    if bad:
        print('REFUSED, fix these and run again:')
        for k, v in bad.items():
            print(f'  {k}: ' + '; '.join(v))
        return 1
    os.makedirs(WORK, exist_ok=True)
    lk = lock()
    try:
        ext = [x for x in json.load(open(os.path.join(D, 'extracted.json'))) if x['id'] not in want]
        wi = json.load(open(os.path.join(D, 'what_i18n.json')))
        for e in got:
            w = e.pop('what_i18n', None)
            row = {k: e.get(k) for k in FIELDS}
            if row['country']:
                row['country'] = country(row['country'])
            ext.append(row)
            if e['kind'] != 'other' and w:
                wi[wkey(e['id'], e['n'])] = {l: w[l].strip() for l in LANGS}
        ext.sort(key=lambda x: (x['id'], x.get('n') or 0))
        json.dump(ext, open(os.path.join(D, 'extracted.json'), 'w'), ensure_ascii=False, indent=0)
        json.dump(dict(sorted(wi.items(), key=lambda kv: tuple(int(p) for p in kv[0].split('.')))), open(os.path.join(D, 'what_i18n.json'), 'w'),
                  ensure_ascii=False, indent=0)
    finally:
        os.rmdir(lk)
    os.remove(src); os.remove(batch)
    if os.path.exists(asked):
        os.remove(asked)
    kinds = {}
    for e in got:
        kinds[e['kind']] = kinds.get(e['kind'], 0) + 1
    print(f'ingested {len(got)} from {len(want)} articles: {kinds}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
