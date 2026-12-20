"""Finds coordinates for (city, country) pairs with OpenStreetMap's Nominatim (free, 1 request a second) and keeps them in data/geo_cities.json.
Usage: python3 -I pipeline/geocode.py [max_lookups]   (also called from build.py for new cities)"""
import json, os, sys, time, urllib.parse, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, 'data', 'geo_cities.json')
UA = 'raised-europe-geocoder/1.0'

def load():
    try:
        return json.load(open(CACHE))
    except (OSError, ValueError):
        return {}

def key(city, country):
    return f'{city}|{country}'

def lookup(city, country):
    q = urllib.parse.urlencode({'city': city, 'country': country, 'format': 'json', 'limit': 1})
    req = urllib.request.Request('https://nominatim.openstreetmap.org/search?' + q, headers={'User-Agent': UA, 'Accept-Language': 'en'})
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.load(r)
    if not d:
        q = urllib.parse.urlencode({'q': f'{city}, {country}', 'format': 'json', 'limit': 1})
        req = urllib.request.Request('https://nominatim.openstreetmap.org/search?' + q, headers={'User-Agent': UA, 'Accept-Language': 'en'})
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.load(r)
    return [round(float(d[0]['lat']), 4), round(float(d[0]['lon']), 4)] if d else None

def fill(pairs, max_lookups=60):
    cache = load(); done = 0
    for city, country in pairs:
        k = key(city, country)
        if k in cache or done >= max_lookups:
            continue
        try:
            cache[k] = lookup(city, country)
        except Exception as e:  # network trouble: try again next run
            print('geocode failed', k, e, file=sys.stderr)
        done += 1
        time.sleep(1.1)
    json.dump(dict(sorted(cache.items())), open(CACHE, 'w'), ensure_ascii=False, indent=0)
    return cache

if __name__ == '__main__':
    d = json.load(open(os.path.join(ROOT, 'docs', 'rounds.json')))['rounds']
    pairs = sorted({(r['ci'], r['co']) for r in d if r.get('ci') and r.get('co')})
    c = fill(pairs, int(sys.argv[1]) if len(sys.argv) > 1 else 400)
    print('pairs', len(pairs), 'cached', len(c), 'missing', sum(1 for v in c.values() if not v))
