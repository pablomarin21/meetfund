"""Countries of the world (pipeline/world.json: English name, ISO alpha-2, ISO numeric map id, region) and the other ways articles name them."""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
WORLD = json.load(open(os.path.join(HERE, 'world.json')))
NAMES = {r[0] for r in WORLD}
ISO2 = {r[0]: r[1] for r in WORLD}
REGION = {r[0]: r[3] for r in WORLD}
ALIAS = {
    'usa': 'United States', 'us': 'United States', 'u.s.': 'United States', 'u.s.a.': 'United States', 'america': 'United States',
    'the united states': 'United States', 'united states of america': 'United States', 'the us': 'United States',
    'uk': 'United Kingdom', 'u.k.': 'United Kingdom', 'the uk': 'United Kingdom', 'england': 'United Kingdom', 'scotland': 'United Kingdom',
    'wales': 'United Kingdom', 'northern ireland': 'United Kingdom', 'great britain': 'United Kingdom', 'britain': 'United Kingdom',
    'uae': 'United Arab Emirates', 'the uae': 'United Arab Emirates', 'emirates': 'United Arab Emirates', 'u.a.e.': 'United Arab Emirates',
    'ksa': 'Saudi Arabia', 'saudi': 'Saudi Arabia', 'kingdom of saudi arabia': 'Saudi Arabia',
    'korea': 'South Korea', 'republic of korea': 'South Korea', 'korea, south': 'South Korea',
    'czech republic': 'Czechia', 'türkiye': 'Turkey', 'turkiye': 'Turkey', 'holland': 'Netherlands', 'the netherlands': 'Netherlands',
    'ivory coast': "Côte d'Ivoire", "cote d'ivoire": "Côte d'Ivoire", "côte d’ivoire": "Côte d'Ivoire",
    'drc': 'DR Congo', 'democratic republic of the congo': 'DR Congo', 'congo-kinshasa': 'DR Congo', 'congo': 'Republic of the Congo',
    'hong kong sar': 'Hong Kong', 'hong kong, china': 'Hong Kong', 'mainland china': 'China', 'prc': 'China', "people's republic of china": 'China',
    'viet nam': 'Vietnam', 'burma': 'Myanmar', 'swaziland': 'Eswatini', 'cabo verde': 'Cape Verde', 'macao': 'Macau',
    'bosnia': 'Bosnia and Herzegovina', 'macedonia': 'North Macedonia', 'palestinian territories': 'Palestine',
    'russian federation': 'Russia', 'republic of ireland': 'Ireland', 'the philippines': 'Philippines', 'the gambia': 'Gambia',
}
_lower = {n.lower(): n for n in NAMES}


def country(name):
    """The canonical English name, or None if the name is not a known country."""
    if not isinstance(name, str) or not name.strip():
        return None
    k = name.strip().lower()
    return _lower.get(k) or ALIAS.get(k)
