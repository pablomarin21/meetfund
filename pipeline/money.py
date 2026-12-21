"""Money amounts written in a headline or article body, in any common currency.

money("Acme raises $12M led by X; INR 50 Cr round; €3.5 million") -> [('USD', 12000000.0), ('INR', 500000000.0), ('EUR', 3500000.0)]
money("capta 1,5 millones de euros; sammelt 2 Mio. Euro ein; CHF 900'000") -> [('EUR', 1500000.0), ('EUR', 2000000.0), ('CHF', 900000.0)]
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

# Amounts written the Spanish, French, German, Italian or Portuguese way: "1,5 millones de euros", "2 Mio. Euro", "3 millions d'euros",
# "1,2 M€", "CHF 5 Mio.", "2,5 milioni di euro", "500.000 €", "CHF 900'000", "2'6 millones". They are read before PRE and POST, and
# kept only where PRE and POST would read the same words differently or not at all, so English text gives exactly what it gave before.
EUNIT = dict(UNIT, **{'mil millones': 1e9, 'mil millón': 1e9, 'mil milhões': 1e9, 'mil milhoes': 1e9, 'millon': 1e6, 'milhoes': 1e6, 'milhao': 1e6,
                      'bilhões': 1e9, 'bilhoes': 1e9, 'bilhão': 1e9, 'bilhao': 1e9, 'millionen': 1e6, 'milliard': 1e9, 'milliards': 1e9,
                      'milliarde': 1e9, 'milliarden': 1e9, 'milione': 1e6, 'milioni': 1e6, 'miliardo': 1e9, 'miliardi': 1e9, 'mio': 1e6,
                      'mrd': 1e9, 'md': 1e9, 'mds': 1e9, 'mil': 1e3, 'mila': 1e3, 'tsd': 1e3, 'tausend': 1e3})
ENGLISH_UNIT = {'million', 'millions', 'mn', 'mln', 'm', 'billion', 'bn', 'b', 'thousand', 'k', 'crore', 'crores', 'cr', 'lakh', 'lakhs', 'lac'}
# currencies written after the number; lower-case "dollar" is left out, so "a 20 million dollar round" reads as before
AFTER = [('€', 'EUR'), ('US$', 'USD'), ('$', 'USD'), ('£', 'GBP'), ('Euro', 'EUR'), ('Dollar', 'USD'), ('US-Dollar', 'USD'), ('Franken', 'CHF'),
         ('Pfund', 'GBP')] + [(s, c) for s, c in SYM if s.isalpha() and s.isupper()]
AFTER_WORD = [('euros', 'EUR'), ('euro', 'EUR'), ('dólares', 'USD'), ('dolares', 'USD'), ('dollars', 'USD'), ('dollari', 'USD'),
              ('francs suisses', 'CHF'), ('francos suizos', 'CHF'), ('franchi svizzeri', 'CHF'), ('francs', 'CHF'), ('francos', 'CHF'),
              ('franchi', 'CHF'), ('libras esterlinas', 'GBP'), ('libras', 'GBP'), ('livres sterling', 'GBP'), ('livres', 'GBP'),
              ('sterline', 'GBP'), ('reais', 'BRL'), ('reales', 'BRL')]
_euu = (r'(?i:mil\s+mill(?:ones|ón)|mil\s+milh(?:ões|oes)|mill(?:ones|ón|on)|milh(?:ões|oes|ão|ao)|bilh(?:ões|oes|ão|ao)|milliard(?:s|en|e)?|'
        r'millionen|millions?|milion[ei]|miliard[io]|billion|thousand|tausend|crores?|lakhs?|lac|mio|mrd|mds?|mln|mn|bn|cr|tsd|{}m|b|k)(?![^\W\d_])\.?')
_eunum = r"(\d{{1,3}}(?:[.'’\u00a0\u202f{}]\d{{3}})+(?:,\d+)?|\d+['’]\d{{1,2}}(?!\d)|\d+(?:,\d+)*(?:\.\d+)?)"
EU_AFTER = re.compile(r"(?<![\w.,'’])" + _eunum.format(' ') + r'(?:\s?(' + _euu.format('mila|mil|') + r'))?\s*((?i:de\s+|d[\'’]\s*|di\s+))?('
                      + '|'.join(re.escape(s) for s, _ in AFTER) + r'|(?i:' + '|'.join(w for w, _ in AFTER_WORD) + r'))(?![^\W\d_])(?!\s+CFA)')
_AFTER, _AFTER_WORD = dict(AFTER), dict(AFTER_WORD)
EU_BEFORE = re.compile(r'(?<![A-Za-z])(' + _sym + r')\s?' + _eunum.format('') + r'(?:\s?-?\s?(' + _euu.format('') + r'))?', re.I)


def _num(s):
    s = s.replace(',', '')
    if s.count('.') > 1:
        s = s.replace('.', '')
    return float(s)


def _english(t, skip=()):
    """PRE and POST, leaving out matches that overlap a span in skip (one read by the European patterns)."""
    out, taken = [], []
    for m in PRE.finditer(t or ''):
        if any(a < m.end() and m.start() < b for a, b in skip):
            continue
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
        if any(a <= m.start() < b for a, b in taken) or any(a < m.end() and m.start() < b for a, b in skip):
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


def _eu_value(raw, unit, english):
    """The number raw, written the European way, times its unit. english: the words around it are English ones (a dot then means
    a decimal point: "$1.500 million")."""
    s = re.sub(r'\s', '', raw)
    if re.fullmatch(r"\d+['’]\d{1,2}", s):  # 2'6 millones
        n = float(re.sub(r"['’]", '.', s))
    elif re.fullmatch(r"\d{1,3}(?:['’]\d{3})+", s):  # CHF 900'000
        n = float(re.sub(r"['’]", '', s))
    elif re.fullmatch(r'\d{1,3}(?:\.\d{3})+(?:,\d+)?', s) and not (english and ',' not in s):  # 500.000 / 1.234,5
        n = float(s.replace('.', '').replace(',', '.'))
    elif re.fullmatch(r'\d+,(?:\d{1,2}|\d{4,})', s):  # 1,5 / 2,25: a decimal comma
        n = float(s.replace(',', '.'))
    else:  # 1,500 / 12,345,678 / 1.5 / 31: as in English
        n = _num(s)
    return n * EUNIT[unit] if unit else n


def _european(t):
    """The amounts written the European way, and their spans."""
    out, spans = [], []
    for after, pat in ((True, EU_AFTER), (False, EU_BEFORE)):
        for m in pat.finditer(t or ''):
            if any(a < m.end() and m.start() < b for a, b in spans):
                continue
            unit = re.sub(r'\s+', ' ', (m.group(2 if after else 3) or '').lower().rstrip('.')) or None
            if after:
                w = m.group(4)
                cur = _AFTER.get(w) or _AFTER_WORD.get(w.lower())
                if unit == 'mil' and w.lower() == 'dollars':  # "50 mil dollars" is English slang for millions
                    continue
                # English words around it, as POST reads them: "1.500 million euros" is 1.5 million, "1.500 M€" 1,500 million
                english = unit in ENGLISH_UNIT and not m.group(3) and (w in WORD or (w.isalpha() and w.isupper() and w in CODE))
            else:
                cur = CODE.get(m.group(1)) or CODE.get(m.group(1).upper())
                english = unit in ENGLISH_UNIT
            if not cur:
                continue
            try:
                v = _eu_value(m.group(1 if after else 2), unit, english)
            except (ValueError, KeyError):
                continue
            if v < 1e4 or _english(m.group(0)) == [(cur, v)]:  # not an amount, or one PRE and POST read the same way
                continue
            out.append((cur, v)); spans.append(m.span())
    return out, spans


def money(t):
    eu, spans = _european(t)
    return _english(t, spans) + eu


if __name__ == '__main__':
    tests = ['Acme raises $12M led by X', 'raised INR 50 Cr (about $6 Mn)', '€3.5 million seed', 'CA$4.2-million round', 'A$15 million',
             'R$ 20 milhões', 'a R50 million deal', '£1.2bn fund', 'Rs 1,200 Cr', '5 million euros', 'USD 7.5 million', 'KSh 300 million', '₦2 billion',
             'raised $500K', 'a $1.25 billion valuation', '20 million dollars', 'Series B of US$ 30 million',
             '1,5 millones de euros', '2 Mio. Euro', "3 millions d'euros", '1,2 M€', 'CHF 5 Mio.', '2,5 milioni di euro', '500.000 €',
             "CHF 900'000", '1.200 millones de euros', '1,5 milhões de euros', '€1,5 millones', '$1.500 million', 'a 20 million dollar round']
    for x in tests:
        print(f'{x!r:40} {money(x)}')
