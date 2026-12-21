"""Second look at the company sites that pipeline/logos.py guessed.

A guessed domain is only shown on the site (logo and link) when the evidence is strong; everything else is
marked ok:false in data/domains.json and build.py skips it. A wrong logo is worse than no logo.

    python3 pipeline/logos_review.py            # dry run: counts
    python3 pipeline/logos_review.py --list     # what stays, to read by eye
    python3 pipeline/logos_review.py --write    # save the verdicts

Rules for a guess (how == 'guess'); a link taken from the article itself is always kept:
  - the company name must appear in the page title;
  - a coined name on its own domain (label == name) is its own evidence, if long enough or backed by the text;
  - a dictionary-word name needs a word of the round's description in the title and two specific keyword hits;
  - a dictionary-word name on some other label (ember -> emberlabs.com) is never accepted;
  - DENY / DENY_INV hold the matches a person read and found wrong or unproven.
An entry with how == 'checked' is a site a person opened and confirmed (its note says when and why): it is always kept, and build.py
prefers it to the article's own link, whose other hosts are then not shown as the company's.
"""
import html
import json
import os
import re
import sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + '/'
DENY = {'Agent.Shop', 'Alta', 'Clutch Industries', 'Forward Deployed', 'IMIO', 'Kalshi', 'Re-Leased', 'Reckless Brewing',
        'Reflexivity', 'Scuba', 'Sentra', 'Volantis', 'Plato', 'Kaon', 'Ember', 'CareVision', 'The Stack', 'Hardshell',
        'Launchpoint', 'Probus'}  # 21 Dec 2026: launchpoint.dev is a software agency, probus.co a consultancy, not these companies
DENY_INV = {'Lightspeed', 'Blackbird', 'Benchmark', 'Lux Capital', 'Plug and Play'}
GEN = set('''platform software company solutions solution technology technologies services service powered based using
provides develops helps tools tool business businesses digital online global advanced direct consumer consumers brand brands
system systems operations operating management organizations organization products product customers customer teams team users
enterprise enterprises companies startup startups data intelligence infrastructure sales providers provider indicators building
builds enabling enables offering offers making makes through their that with from into across first next generation leading
world other more automation automating automated automates'''.split())
SUF = set('labs lab tech health cloud space ai io app hq group systems technologies studio studios bio energy robotics security capital'.split())
try:
    WORDS = set(w.strip().lower() for w in open('/usr/share/dict/words'))
except OSError:
    WORDS = set()


def toks(s):
    return re.findall(r'[a-z0-9]+', s.lower())


def camel(name):
    out = []
    for part in re.findall(r'[A-Za-z0-9]+', name):
        out += [t.lower() for t in re.findall(r'[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+', part)]
    return out


def isword(t):
    return t in WORDS or (t.endswith('s') and t[:-1] in WORDS) or (t.endswith('ly') and t[:-2] in WORDS)


def stem(d):
    return d[:6] if len(d) >= 7 else d


def verdict(name, v, w):
    nt = camel(name)
    nn = ''.join(nt)
    d = v['dom']
    label = d.split('.')[0].replace('-', '')
    exact = label == nn or d.replace('.', '').replace('-', '') == nn
    tt = toks(html.unescape(v.get('title') or ''))
    tnorm = ''.join(tt)
    hits = v.get('hits') or []
    coined = bool(WORDS) and any(len(t) >= 4 and t not in SUF and not isword(t) for t in nt)
    dw = {t for t in toks(w) if len(t) >= 5 and t not in GEN and t not in nt}
    tover = [x for x in dw if any(k.startswith(stem(x)) for k in tt) or (len(x) >= 6 and x in tnorm)]
    dh = [h for h in hits if h not in GEN and h not in nt and len(h) >= 4]
    if name in DENY:
        return False
    if not (len(nn) >= 3 and nn in tnorm):
        return False
    if exact and coined:
        return len(hits) >= 1 and (len(nn) >= 6 or bool(tover) or len(dh) >= 2)
    if exact or coined:
        return bool(tover) and len(dh) >= 2
    return False


def main():
    dom = json.load(open(R + 'data/domains.json'))
    desc = {}
    for r in json.load(open(R + 'docs/rounds.json'))['rounds']:
        if r.get('w') and r['c'] not in desc:
            desc[r['c']] = r['w']
    keep, drop = [], []
    for name, v in dom.items():
        v['ok'] = True if v.get('how') != 'guess' else bool(verdict(name, v, desc.get(name, '')))
        if v.get('how') == 'guess':
            (keep if v['ok'] else drop).append((name, desc.get(name, ''), v['dom'], html.unescape(v.get('title') or '')))
    inv = {}
    try:
        inv = json.load(open(R + 'data/investor_domains.json'))
        for name, v in inv.items():
            v['ok'] = name not in DENY_INV
    except OSError:
        pass
    if '--write' in sys.argv:
        json.dump(dom, open(R + 'data/domains.json', 'w'), ensure_ascii=False, indent=0)
        if inv:
            json.dump(inv, open(R + 'data/investor_domains.json', 'w'), ensure_ascii=False, indent=0)
    print('guesses', len(keep) + len(drop), 'kept', len(keep), 'dropped', len(drop),
          '| investors kept', sum(1 for v in inv.values() if v['ok']), 'of', len(inv))
    for flag, rows in (('--list', keep), ('--dropped', drop)):
        if flag in sys.argv:
            for n, w, d, t in sorted(rows):
                print('%s | %s | %s | %s' % (n[:22], w[:58], d, t[:62]))


if __name__ == '__main__':
    main()
