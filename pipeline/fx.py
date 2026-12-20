"""Euro reference rates of the European Central Bank, through the free Frankfurter API, kept in data/fx.json.

to_eur(amount, currency, date) converts at the rate published on that date, or the last one before it (weekends, holidays).
Currencies pegged to the US dollar go through the dollar. Anything else returns None, so the round shows "undisclosed in euros".
"""
import datetime, json, os, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, 'data', 'fx.json')
API = 'https://api.frankfurter.dev/v1/{}..{}?base=EUR'
PEG = {'AED': 3.6725, 'SAR': 3.75, 'QAR': 3.64, 'BHD': 0.376, 'OMR': 0.3845, 'JOD': 0.709}  # units per US dollar
_rates = None


def load():
    global _rates
    if _rates is None:
        try:
            _rates = json.load(open(CACHE))
        except (OSError, ValueError):
            _rates = {}
    return _rates


def update(start='2026-09-01'):
    """Fetches the days missing from the cache, up to today. Network trouble leaves the cache as it was."""
    r = load()
    since = (datetime.date.fromisoformat(max(r)) + datetime.timedelta(days=1)).isoformat() if r else start
    today = datetime.date.today().isoformat()
    if since > today:
        return r
    req = urllib.request.Request(API.format(since, today), headers={'User-Agent': 'raised-fx/1.0'})
    with urllib.request.urlopen(req, timeout=30) as f:
        d = json.load(f)
    r.update(d.get('rates') or {})
    json.dump(dict(sorted(r.items())), open(CACHE, 'w'), separators=(',', ':'))
    return r


def rate(cur, date):
    r = load()
    days = [d for d in r if d <= date]
    day = max(days) if days else (min(r) if r else None)
    if not day:
        return None
    if cur in r[day]:
        return r[day][cur]
    if cur in PEG and 'USD' in r[day]:
        return PEG[cur] * r[day]['USD']
    return None


def to_eur(amount, cur, date):
    if amount is None:
        return None
    if cur == 'EUR':
        return amount
    x = rate(cur, date)
    return amount / x if x else None


if __name__ == '__main__':
    update()
    print(len(load()), 'days;', '$10M on 2026-12-18 =', round(to_eur(10e6, 'USD', '2026-12-18')), 'EUR;', 'AED 10M =', round(to_eur(10e6, 'AED', '2026-12-19')))
