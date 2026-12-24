"""The server function and the page must know the same sectors, stages and countries, and say them with the same words:
the request email names them in the investor's language (WORDS and CISO in the function, SE and ST in src/i18n.js, the
countries in pipeline/world.json). And the site has one name everywhere a reader can see it: pages, sharing cards and emails.

  python3 -I scripts/test_words.py
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
read = lambda *p: open(os.path.join(ROOT, *p), encoding='utf-8').read()
fn, i18n = read('supabase', 'functions', 'raised-startups', 'index.ts'), read('src', 'i18n.js')
world = {x[0]: x for x in json.loads(read('pipeline', 'world.json'))}
bad = 0


def chk(name, ok, info=''):
    global bad
    print(('ok   ' if ok else 'FAIL ') + name + ('' if ok else ' :: ' + str(info)[:400]))
    bad += 0 if ok else 1


STR = r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\""
strings = lambda s: [re.sub(r'\\(.)', r'\1', a or b) for a, b in re.findall(STR, s)]
block = lambda src, start, end: src[src.index(start) + len(start):src.index(end, src.index(start))]


def table(src, name):  # {'key': ['es', 'fr', 'de', 'it', 'pt'], ...}
    out = {}
    for ln in block(src, 'const %s = {' % name, '\n};').split('\n'):
        s = strings(ln.split('//')[0] if "'" not in ln else ln)
        if len(s) == 6:
            out[s[0]] = s[1:]
    return out


sectors, stages, countries = (strings(block(fn, 'const %s = [' % k, '];')) for k in ('SECTORS', 'STAGES', 'COUNTRIES'))
words, se, st = table(fn, 'WORDS'), table(i18n, 'SE'), table(i18n, 'ST')
chk('the lists were read', len(sectors) == 19 and len(stages) == 6 and len(countries) > 200 and len(se) >= 19, [len(sectors), len(stages), len(countries), len(se), len(st)])
chk('every sector and stage of a profile has its words, the same as on the page', all(words.get(k) == (se.get(k) or st.get(k)) for k in sectors + stages),
    [(k, words.get(k), se.get(k) or st.get(k)) for k in sectors + stages if words.get(k) != (se.get(k) or st.get(k))])
ciso = {}
for m in re.finditer(r"(?:([A-Za-z]+)|" + STR + r"): '([A-Z]{2})'", block(fn, 'const CISO = {', '\n};')):
    ciso[re.sub(r'\\(.)', r'\1', m.group(1) or m.group(2) or m.group(3))] = m.group(4)
chk('every country of a profile has its code, the same as on the page', all(ciso.get(c) == (world.get(c) or [0, None])[1] and ciso.get(c) for c in countries),
    [(c, ciso.get(c), (world.get(c) or [0, None])[1]) for c in countries if ciso.get(c) != (world.get(c) or [0, None])[1]])
chk('the function and the page list the same countries', sorted(countries) == sorted(world), sorted(set(countries) ^ set(world)))
langs = re.search(r"const LANGS = (\[[^\]]*\]);", fn).group(1), re.search(r"const LANGS = (\[[^\]]*\]);", i18n).group(1)
chk('the languages come in the same order', strings(langs[0]) == strings(langs[1]) == ['en', 'es', 'fr', 'de', 'it', 'pt'], langs)
# the site's name. Until 24 December 2026 it was Raised, and the code still says so where nobody reads it (the API's address, the
# database schema, the keys kept in the browser: changing those would sign people out). Here: nowhere a reader can see
NAME, OLD = 'MeetFund', re.compile(r'\bRaised\b(?! in total, on record)')   # that one is the ordinary English word
pages = [os.path.join(d, f) for d, _, fs in os.walk(os.path.join(ROOT, 'docs')) if 'logos' not in d and 'vendor' not in d
         for f in fs if f.endswith(('.html', '.js'))]
texts = {os.path.relpath(p, ROOT): read(os.path.relpath(p, ROOT)) for p in pages}
texts.update({'the emails': fn, 'the Gmail sender': read('scripts', 'mail-hook.gs'), 'the sharing cards': read('scripts', 'render_og.py')})
left = [(k, m.group(0), v[max(0, m.start() - 30):m.end() + 30]) for k, v in sorted(texts.items()) for m in OLD.finditer(v)]
chk('no page, card or email still carries the first name', len(pages) >= 21 and not left, [len(pages), left[:4]])
chk('every page says the name in its title and in its header', all(re.search(r'<title>[^<]*' + NAME, v) and '<i></i>' + NAME + '</a>' in v
    for k, v in texts.items() if k.endswith('.html')), [k for k, v in texts.items() if k.endswith('.html') and not (re.search(r'<title>[^<]*' + NAME, v) and '<i></i>' + NAME + '</a>' in v)])
print('all passed' if not bad else f'{bad} failed')
sys.exit(1 if bad else 0)
