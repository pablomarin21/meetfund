"""Euro amounts written in a headline or article body ("€38.22 million", "€455k", "over €1.2 billion")."""
import re

AMT = re.compile(r'(?:over |more than |up to |almost |nearly )?€\s?([\d.,]+)\s*(million|billion|bn|m\b|k\b|thousand)?(\s+(?:pre-money |post-money )?valuation)?', re.I)


def amounts(t, skip_valuation=True):
    """Amounts in euros found in t, in order. Valuations are skipped unless skip_valuation is False."""
    out = []
    for m in AMT.finditer(t or ''):
        if skip_valuation and m.group(3):
            continue
        if re.search(r'valuation of\s*$|valued at\s*$|at an?\s*$|at over\s*$', t[:m.start()][-20:], re.I):
            continue
        try:
            n = float(m.group(1).replace(',', ''))
        except ValueError:
            continue
        u = (m.group(2) or '').lower()
        v = n * (1e9 if u in ('billion', 'bn') else 1e3 if u in ('k', 'thousand') else 1e6 if u in ('million', 'm') else 1)
        if v >= 1e4:
            out.append(v)
    return out
