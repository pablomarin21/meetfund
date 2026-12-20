"""Money amounts written in a headline or article body, in any common currency.

money("Acme raises $12M led by X; INR 50 Cr round; €3.5 million") -> [('USD', 12000000.0), ('INR', 500000000.0), ('EUR', 3500000.0)]
Used to check that an extracted amount really appears in the article.
"""
import re

# longest symbols first, so "CA$" is not read as "$"
SYM = [('US$', 'USD'), ('USD', 'USD'), ('CA$', 'CAD'), ('C$', 'CAD'), ('CAD', 'CAD'), ('AU$', 'AUD'), ('A$', 'AUD'), ('AUD', 'AUD'),
       ('NZ$', 'NZD'), ('NZD', 'NZD'), ('S$', 'SGD'), ('SGD', 'SGD'), ('HK$', 'HKD'), ('HKD', 'HKD'), ('R$', 'BRL'), ('BRL', 'BRL'),
       ('MX$', 'MXN'), ('MXN', 'MXN'), ('$', 'USD'), ('€', 'EUR'), ('EUR', 'EUR'), ('£', 'GBP'), ('GBP', 'GBP'), ('₹', 'INR'), ('INR', 'INR'),
       ('Rs.', 'INR'), ('Rs', 'INR'), ('¥', 'JPY'), ('JPY', 'JPY'), ('CNY', 'CNY'), ('RMB', 'CNY'), ('₩', 'KRW'), ('KRW', 'KRW'),
       ('₦', 'NGN'), ('NGN', 'NGN'), ('KSh', 'KES'), ('KES', 'KES'), ('ZAR', 'ZAR'), ('CHF', 'CHF'), ('SEK', 'SEK'), ('NOK', 'NOK'),
       ('DKK', 'DKK'), ('PLN', 'PLN'), ('AED', 'AED'), ('SAR', 'SAR'), ('QAR', 'QAR'), ('EGP', 'EGP'), ('₪', 'ILS'), ('ILS', 'ILS'),
       ('₺', 'TRY'), ('TRY', 'TRY'), ('IDR', 'IDR'), ('Rp', 'IDR'), ('MYR', 'MYR'), ('RM', 'MYR'), ('PHP', 'PHP'), ('₱', 'PHP'),
       ('THB', 'THB'), ('VND', 'VND'), ('PKR', 'PKR'), ('BDT', 'BDT'), ('COP', 'COP'), ('CLP', 'CLP'), ('ARS', 'ARS'), ('PEN', 'PEN')]
WORD = {'dollars': 'USD', 'euros': 'EUR', 'euro': 'EUR', 'pounds': 'GBP', 'rupees': 'INR', 'yuan': 'CNY', 'renminbi': 'CNY', 'yen': 'JPY',
        'won': 'KRW', 'naira': 'NGN', 'rand': 'ZAR', 'shillings': 'KES', 'dirhams': 'AED', 'riyals': 'SAR', 'reais': 'BRL', 'pesos': None}
UNIT = {'million': 1e6, 'millions': 1e6, 'mn': 1e6, 'mln': 1e6, 'm': 1e6, 'billion': 1e9, 'bn': 1e9, 'b': 1e9, 'thousand': 1e3, 'k': 1e3,
        'milhões': 1e6, 'milhão': 1e6, 'millones': 1e6, 'millón': 1e6, 'crore': 1e7, 'crores': 1e7, 'cr': 1e7, 'lakh': 1e5, 'lakhs': 1e5, 'lac': 1e5}
_sym = '|'.join(re.escape(s) for s, _ in SYM)
_unit = r'(million|millions|milhões|milhão|millones|millón|billion|thousand|crores?|lakhs?|lac|mn|mln|bn|cr|m|b|k)\b'
NUM = r'(\d[\d,]*(?:\.\d+)?)'
PRE = re.compile(r'(?<![A-Za-z])(' + _sym + r'|R(?=\s?\d))\s?' + NUM + r'(?:\s?-?\s?' + _unit + r')?', re.I)
POST = re.compile(NUM + r'(?:\s?(?i:' + _unit + r'))?\s*(' + '|'.join(s for s, _ in SYM if s.isalpha() and s.isupper()) + r'|' + '|'.join(WORD) + r')\b')
CODE = dict(SYM)


def _num(s):
    s = s.replace(',', '')
    if s.count('.') > 1:
        s = s.replace('.', '')
    return float(s)


def money(t):
    out, taken = [], []
    for m in PRE.finditer(t or ''):
        sym = m.group(1)
        cur = 'ZAR' if sym.upper() == 'R' else CODE.get(sym) or CODE.get(sym.upper())
        if not cur:
            continue
        try:
            v = _num(m.group(2)) * UNIT.get((m.group(3) or '').lower(), 1)
        except ValueError:
            continue
        if v >= 1e4:
            out.append((cur, v)); taken.append(m.span())
    for m in POST.finditer(t or ''):
        if any(a <= m.start() < b for a, b in taken):
            continue
        w = m.group(3)
        cur = WORD.get(w.lower()) if w.lower() in WORD else CODE.get(w)
        if not cur:
            continue
        try:
            v = _num(m.group(1)) * UNIT.get((m.group(2) or '').lower(), 1)
        except ValueError:
            continue
        if v >= 1e4:
            out.append((cur, v))
    return out


if __name__ == '__main__':
    tests = ['Acme raises $12M led by X', 'raised INR 50 Cr (about $6 Mn)', '€3.5 million seed', 'CA$4.2-million round', 'A$15 million',
             'R$ 20 milhões', 'a R50 million deal', '£1.2bn fund', 'Rs 1,200 Cr', '5 million euros', 'USD 7.5 million', 'KSh 300 million', '₦2 billion',
             'raised $500K', 'a $1.25 billion valuation', '20 million dollars', 'Series B of US$ 30 million']
    for x in tests:
        print(f'{x!r:40} {money(x)}')
