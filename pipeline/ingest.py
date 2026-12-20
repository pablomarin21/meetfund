"""Checks work/extracted_new.json (written by the extraction step, see pipeline/EXTRACT.md) and merges it into
data/extracted.json and data/what_i18n.json. Refuses the whole file if any object breaks the schema, and says why.
Run: python3 -I pipeline/ingest.py
"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D, WORK = os.path.join(ROOT, 'data'), os.path.join(ROOT, 'work')
KINDS = ('round', 'fund', 'grant', 'other')
STAGES = ('Pre-seed', 'Seed', 'Series A', 'Series B', 'Series C', 'Series D+', 'Growth', 'Debt', 'Grant', 'Undisclosed')
SECTORS = ("AI & data", "B2B software", "Fintech", "Health & medtech", "Biotech & pharma", "Energy & climate", "Mobility & logistics",
           "Defence & security", "Cybersecurity", "Space", "Quantum & semiconductors", "Robotics & hardware", "Agrifood",
           "Proptech & construction", "Consumer & commerce", "Edtech & HR", "Legal & govtech", "Industrial & materials", "Other")
LANGS = ('es', 'fr', 'de', 'it', 'pt')
FIELDS = ('id', 'kind', 'company', 'city', 'country', 'founded', 'amount_eur', 'amount_text', 'stage', 'lead_investors', 'investors',
          'sector', 'what')


def problems(e, want):
    p = []
    if not isinstance(e, dict):
        return ['not an object']
    if e.get('id') not in want:
        p.append(f"id {e.get('id')!r} is not one of the new articles")
    for k in FIELDS:
        if k not in e:
            p.append(f'missing {k}')
    if e.get('kind') not in KINDS:
        p.append(f"kind {e.get('kind')!r}")
    if e.get('kind') == 'other':
        return p
    if not isinstance(e.get('company'), str) or not e['company'].strip():
        p.append('company empty')
    for k in ('city', 'country', 'amount_text'):
        if e.get(k) is not None and not isinstance(e[k], str):
            p.append(f'{k} must be a string or null')
    if e.get('founded') is not None and not (isinstance(e['founded'], int) and 1900 < e['founded'] < 2100):
        p.append('founded must be a year or null')
    a = e.get('amount_eur')
    if a is not None and not (isinstance(a, (int, float)) and a > 0):
        p.append('amount_eur must be a positive number or null')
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


def main():
    src = os.path.join(WORK, 'extracted_new.json')
    new_path = os.path.join(WORK, 'new.jsonl')
    want = {json.loads(l)['id'] for l in open(new_path) if l.strip()} if os.path.exists(new_path) else set()
    if not want:
        print('nothing to ingest'); return 0
    try:
        got = json.load(open(src))
    except (OSError, ValueError) as ex:
        print(f'cannot read {src}: {ex}'); return 1
    bad = {}
    for e in got:
        p = problems(e, want)
        if p:
            bad[str(e.get('id') if isinstance(e, dict) else '?')] = p
    missing = want - {e.get('id') for e in got if isinstance(e, dict)}
    if missing:
        bad['missing'] = [f'no object for article {i}' for i in sorted(missing)]
    if bad:
        print('REFUSED, fix these and run again:')
        for k, v in bad.items():
            print(f'  {k}: ' + '; '.join(v))
        return 1
    ext = {e['id']: e for e in json.load(open(os.path.join(D, 'extracted.json')))}
    wi = json.load(open(os.path.join(D, 'what_i18n.json')))
    for e in got:
        w = e.pop('what_i18n', None)
        ext[e['id']] = {k: e.get(k) for k in FIELDS}
        if e['kind'] != 'other' and w:
            wi[str(e['id'])] = {l: w[l].strip() for l in LANGS}
    json.dump(sorted(ext.values(), key=lambda e: e['id']), open(os.path.join(D, 'extracted.json'), 'w'), ensure_ascii=False, indent=0)
    json.dump(dict(sorted(wi.items(), key=lambda kv: int(kv[0]))), open(os.path.join(D, 'what_i18n.json'), 'w'), ensure_ascii=False, indent=0)
    os.remove(src); os.remove(new_path)
    kinds = {}
    for e in got:
        kinds[e['kind']] = kinds.get(e['kind'], 0) + 1
    print(f'ingested {len(got)}: {kinds}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
