"""Finds funding articles from every source in SOURCES that are not in data/articles.json yet.

For each new article it
  - appends its metadata to data/articles.json (source, title, link, date, tags, outbound links, the money amounts in it; never the text), and
  - appends the first paragraphs to work/queue.jsonl, which is git-ignored, for the extraction step (see pipeline/EXTRACT.md).
EU-Startups' paywalled "Weekly funding round-up" is skipped.
Run: python3 -I pipeline/fetch_new.py [--since 2026-09-14] [--only eus,tc] [--dry]
     python3 -I pipeline/fetch_new.py --refetch 812,813   reads round-up articles again from their pages and queues them
     A source seen before is read back to 10 days before its newest article; a new source back to --since (default 2026-09-14).
     Exit 3 and "NETWORK:" when no source can be reached.
"""
import datetime, html, json, os, re, subprocess, sys, time
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
from amounts import amounts  # noqa: E402
from money import money  # noqa: E402

ART = os.path.join(ROOT, 'data', 'articles.json')
WORK = os.path.join(ROOT, 'work')
UA = 'Mozilla/5.0 (compatible; raised/1.0; RSS reader)'

# a headline about money coming in
FUND = re.compile(r'\b(?:rais(?:es|ed|ing)|secur(?:es|ed)|bags?|lands?|clos(?:es|ed)|nabs?|snags?|picks? up|banks?|scores?|gets?|receives?|attracts?|'
                  r'nets?|grabs?|draws?|collects?|complet(?:es|ed)|wraps? up|finali[sz]es|announces?)\b.{0,90}?(?:\$|€|£|₹|\brs\.?\s?\d|\binr\b|\busd\b|\d+(?:\.\d+)?\s?(?:m|mn|million|bn|billion|cr|crore|k)\b|'
                  r'funding|round|seed|series|investment|financing|capital)|\bfunding (?:report|round|galore)|\bseries [a-h]\b|\bpre-?seed\b|'
                  r'\bseed (?:round|funding)|biggest funding rounds|\b(?:launches|closes|unveils) .{0,40}\bfund\b', re.I)
# the same for headlines in Spanish, French, German, Italian and Portuguese, plus a few phrasings of the European sources
# ("obtains funding", "invests in", "CHF 7 million to fuel ..."). Only sources with filt='intl' use it, and they try FUND too.
_EU_AMT = (r"\d[\d.,'’]*\s?(?:mill(?:ones|ón|on)|millions?|milliards?|mio\b|millionen|million|mrd|milliarden?|milion[ei]|miliard[io]|mila\b|"
           r"milh(?:ões|oes|ão|ao)|mil\s+millones|m€|k€|euros?\b|€)")
FUND_INTL = re.compile(
    r"\b(?:capta|captan|levanta|levantan|recauda|recaudan|obtiene|obtienen|consigue|consiguen|logra|logran|recibe|reciben|cierra|cierran|"
    r"suma|asegura|nace|ha (?:cerrado|captado|levantado|conseguido|obtenido|logrado|recibido)|apuestan? por|invertir[áa]n?|prev[ée]n? invertir|"
    r"l[èe]ve|l[èe]vent|boucle|bouclent|r[ée]colte|obtient|obtiennent|s[ée]curise|empoche|d[ée]croche|finalise|annonce|cl[ôo]ture|se dote|"
    r"sammelt|sammeln|erh[äa]lt|erhalten|sichert sich|holt sich|bekommt|kassiert|schlie(?:ß|ss)t|"
    r"raccoglie|raccolgono|ottiene|incassa|chiude|angaria|recebe|"
    r"rais(?:es|ed)|secur(?:es|ed)|obtains?|receives?|gets?|closes?|lands?|awards?|commits?)\b"
    r".{0,90}?(?:" + _EU_AMT + r"|\$|£|\b(?:chf|eur|usd)(?:\b|(?=\d))|ronda|financiaci[oó]n|inversi[oó]n|capital|kapital|serie [a-h]\b|series|"
    r"semilla|seed|lev[ée]e de fonds|tour de table|financement|s[ée]rie [a-h]\b|amor[çc]age|finanzierung|runde|investment|investimento|"
    r"round|finanziamento|rodada|funding|financing|inversor)"
    r"|\bronda (?:de (?:inversi[oó]n|financiaci[oó]n)|semilla|pre-?semilla|serie)|\b(?:primera|nueva|segunda) ronda\b|\bampliaci[oó]n de capital|"
    r"(?<!sans )\blev[ée]es? de fonds|\bl[èe]ve(?:nt)? des fonds|\btour de table|\bs[ée]rie [a-h]\b|\bse financ(?:e|ent)\b|"
    r"\bouvre(?:nt)? (?:son|leur) capital|\bau capital d(?:e|u|es)\b|\bau capital d['’]|"
    r"\bfinanzierungsrunde|\bkapitalspritze|\bmillionen-(?:investment|finanzierung|runde)|\b(?:seed|series-[a-h])-(?:runde|finanzierung)|"
    r"\bround (?:di|da) |\b(?:ronda|rodada) de investimento|"
    r"\b(?:invests? in|backs|investiert in|invierten? en|investit dans|investissent dans|investe in|investe em)\b|"
    r"\b(?:investment|finanzierung|kapital) f[üu]r\b|"
    r"\b(?:lanza|lanzan|nace|presenta|prepara|cierra|lance|lancent|pr[ée]pare|boucle|cl[ôo]ture|legt|lanciert|lancia|lan[çc]a)\b.{0,50}\b(?:fondo|fonds|fund|fundo)\b|"
    r"^(?:chf|eur|usd|€|\$)\s?\d", re.I)
# an article that lists many rounds: read more of it
MULTI = re.compile(r'funding report|biggest funding rounds|funding galore|weekly funding|funding round-?up|funding roundup|this week in (?:startup )?funding|'
                   r'startups? (?:that )?raised this week|raised .{0,40}this week|funding tracker', re.I)
SKIP = re.compile(r'weekly funding round-up! all of the european', re.I)

SOURCES = [
    # key, name, feed (page number in {}), whether the feed carries the text, headline filter: False (all), True (FUND), 'intl' (FUND or
    # FUND_INTL) or 'multi' (round-up lists only); optional: delay (seconds between two requests to the site, as its robots.txt asks),
    # page=True (the feed's content:encoded is only a teaser: read the article page)
    dict(key='eus', name='EU-Startups', feed='https://www.eu-startups.com/category/fundin/feed/?paged={}', content=True, filt=False),
    dict(key='aw', name='AlleyWatch', feed='https://www.alleywatch.com/category/funding/feed/?paged={}', content=True, filt=False),
    dict(key='cb', name='Crunchbase News', feed='https://news.crunchbase.com/sections/venture/feed/?paged={}', content=True, filt=True),
    dict(key='tc', name='TechCrunch', feed='https://techcrunch.com/category/fundraising/feed/?paged={}', content=False, filt=True),
    dict(key='ll', name='LatamList', feed='https://latamlist.com/feed/?paged={}', content=True, filt=True),
    dict(key='tcb', name='TechCabal', feed='https://techcabal.com/feed/?paged={}', content=True, filt=True),
    dict(key='inc42', name='Inc42', feed='https://inc42.com/tag/funding-galore/feed/', content=True, filt=False),
    dict(key='bk', name='BetaKit', feed='https://betakit.com/feed/?paged={}', content=True, filt=True),
    dict(key='sd', name='Startup Daily', feed='https://www.startupdaily.net/topic/funding/feed/?paged={}', content=False, filt=False),
    dict(key='wamda', name='Wamda', feed='https://www.wamda.com/feed', content=False, filt=True),
    dict(key='entrackr', name='Entrackr', feed='https://entrackr.com/rss', content=False, filt=True),
    # robots.txt allows only /feed/ itself ("Allow: /feed/$", "Disallow: /*/feed/$"): no page numbers, no category feeds
    dict(key='elref', name='El Referente', feed='https://elreferente.es/feed/', content=False, filt='intl', delay=1.5),
    # the category feed carries only "L'article … est apparu en premier sur Maddyness"; the weekly MaddyMoney lists are for subscribers
    dict(key='mad', name='Maddyness', feed='https://www.maddyness.com/category/actus/feed/?paged={}', content=False, page=True, filt='intl',
         delay=1.5),
    # an Atom feed of the last 50 news, in English and German; robots.txt asks for "Crawl-Delay: 5"
    dict(key='stt', name='Startupticker', feed='https://www.startupticker.ch/en/rss/news', content=False, filt='intl', delay=5),
]
NAME = {s['key']: s['name'] for s in SOURCES}


def get(u, timeout=40):
    r = subprocess.run(['curl', '-sL', '-A', UA, '--max-time', str(timeout), u], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f'curl failed ({r.returncode}) for {u}')
    return r.stdout.decode('utf-8', 'replace')


def clean(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()


BOILER = re.compile(r'subscribe|newsletter|sign up|cookie|advertis|all rights reserved|follow us|read more:|also read|the post .* appeared first|'
                    r'click here|your brand\.|join our|download the app|whatsapp channel', re.I)


def paragraphs(h, own):
    """The readable paragraphs of a piece of HTML, and the links they contain (not to the source's own site)."""
    paras, links = [], []
    for m in re.finditer(r'<(p|li|h2|h3|h4|tr)\b[^>]*>(.*?)</\1>', h, re.S):
        p = m.group(2)
        t = ' | '.join(clean(c) for c in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', p, re.S)) if m.group(1) == 'tr' else clean(p)
        if len(t) < (4 if m.group(1) in ('h2', 'h3', 'h4') else 25) or BOILER.search(t):  # short headings carry "Company – $35M"
            continue
        paras.append(t)
        links += [l for l in re.findall(r'href="(https?://[^"]+)"', p) if own not in urlparse(l).netloc]
    return paras, links


def page_text(u, own):
    try:
        h = get(u, 30)
    except RuntimeError:
        return [], []
    h = re.sub(r'<(script|style|nav|header|footer|aside|form)[^>]*>.*?</\1>', ' ', h, flags=re.S | re.I)
    m = re.search(r'<article[^>]*>(.*?)</article>', h, re.S)
    return paragraphs(m.group(1) if m else h, own)


def items(src, page):
    if '{}' not in src['feed'] and page > 1:
        return []
    u = src['feed'].format(page) if '{}' in src['feed'] else src['feed']
    x = get(u)
    if '<rss' not in x[:3000] and '<feed' not in x[:3000]:
        raise RuntimeError(f"{src['name']}: not an RSS feed on page {page}: {x[:100]!r}")
    own = urlparse(u).netloc.replace('www.', '')
    out = []
    for it in re.findall(r'<item>(.*?)</item>', x, re.S):
        t = re.search(r'<title>(.*?)</title>', it, re.S)
        lk = re.search(r'<link>(.*?)</link>', it, re.S)
        pd = re.search(r'<pubDate>(.*?)</pubDate>', it)
        if not (t and lk and pd):
            continue
        title = clean(re.sub(r'<!\[CDATA\[(.*?)\]\]>', r'\1', t.group(1), flags=re.S))
        link = clean(re.sub(r'<!\[CDATA\[(.*?)\]\]>', r'\1', lk.group(1), flags=re.S))
        try:
            d = parsedate_to_datetime(pd.group(1).strip()).strftime('%Y-%m-%d')
        except (TypeError, ValueError):
            continue
        cats = [clean(c) for c in re.findall(r'<category>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</category>', it, re.S)]
        c = re.search(r'<content:encoded><!\[CDATA\[(.*?)\]\]>', it, re.S)
        desc = re.search(r'<description>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</description>', it, re.S)
        out.append(dict(title=title, link=link, date=d, cats=cats[:12], html=c.group(1) if c else '', desc=clean(desc.group(1)) if desc else '', own=own))
    for it in ([] if out else re.findall(r'<entry>(.*?)</entry>', x, re.S)):  # an Atom feed (Startupticker)
        t = re.search(r'<title[^>]*>(.*?)</title>', it, re.S)
        lk = re.search(r'<link\b(?![^>]*\brel="(?!alternate")[^"]*")[^>]*\bhref="([^"]+)"', it)
        pd = re.search(r'<published>(\d{4}-\d{2}-\d{2})', it) or re.search(r'<updated>(\d{4}-\d{2}-\d{2})', it)
        if not (t and lk and pd):
            continue
        desc = re.search(r'<summary[^>]*>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</summary>', it, re.S)
        out.append(dict(title=clean(re.sub(r'<!\[CDATA\[(.*?)\]\]>', r'\1', t.group(1), flags=re.S)), link=html.unescape(lk.group(1)),
                        date=pd.group(1), cats=[clean(c) for c in re.findall(r'<category\b[^>]*\bterm="([^"]*)"', it)][:12], html='',
                        desc=clean(desc.group(1)) if desc else '', own=own))
    return out


def refetch(ids):
    """Reads these articles again from their pages (for round-up lists first read too short) and queues them under the same ids."""
    arts = json.load(open(ART))
    by = {x['id']: x for x in arts}
    os.makedirs(WORK, exist_ok=True)
    with open(os.path.join(WORK, 'queue.jsonl'), 'a') as f:
        for i in ids:
            x = by[i]
            paras, links = page_text(x['link'], urlparse(x['link']).netloc.replace('www.', ''))
            text = '\n'.join(paras)[:24000]
            x['money'] = [[c, round(v)] for c, v in dict.fromkeys(money(x['title'] + '\n' + text))]
            f.write(json.dumps(dict(id=i, src=NAME[x.get('src', 'eus')], date=x['date'], title=x['title'], tags=x['cats'], links=x.get('links', []),
                                    multi=True, text=text), ensure_ascii=False) + '\n')
            print(i, x['title'][:70], len(text), 'chars')
            time.sleep(0.5)
    json.dump(arts, open(ART, 'w'), ensure_ascii=False, indent=0)


def main():
    a = sys.argv
    if '--refetch' in a:
        return refetch([int(i) for i in a[a.index('--refetch') + 1].split(',')])
    since = a[a.index('--since') + 1] if '--since' in a else '2026-09-14'
    only = set(a[a.index('--only') + 1].split(',')) if '--only' in a else None
    dry = '--dry' in a
    arts = json.load(open(ART))
    known = {x['link'] for x in arts}
    nid = max(x['id'] for x in arts) + 1
    newest = {}
    for x in arts:
        k = x.get('src', 'eus')
        newest[k] = max(newest.get(k, ''), x['date'])
    new, report, reached = [], [], 0
    for src in SOURCES:
        if only and src['key'] not in only:
            continue
        floor = (datetime.date.fromisoformat(newest[src['key']]) - datetime.timedelta(days=10)).isoformat() if src['key'] in newest else since
        got_n, kept = 0, 0
        for page in range(1, 80):
            try:
                got = items(src, page)
            except RuntimeError as ex:
                report.append(f"{src['name']}: " + ('unreachable' if page == 1 else f'stopped at page {page}') + f' ({str(ex)[:90]})')
                break
            if page == 1:
                reached += 1
            if not got:
                break
            got_n += len(got)
            for g in got:
                if g['link'] in known or g['date'] < floor or SKIP.search(g['title']):
                    continue
                if (src['filt'] == 'multi' and not MULTI.search(g['title'])) or (src['filt'] is True and not FUND.search(g['title'])) or \
                        (src['filt'] == 'intl' and not (FUND.search(g['title']) or FUND_INTL.search(g['title']))):
                    continue
                known.add(g['link'])
                multi = bool(MULTI.search(g['title']))
                if g['html'] and not src.get('page'):
                    paras, links = paragraphs(g['html'], g['own'])
                elif dry:
                    paras, links = [g['desc']], []
                else:
                    time.sleep(src.get('delay', 0))  # a site with a delay gets it between its feed and its first article too
                    paras, links = page_text(g['link'], g['own'])
                    time.sleep(src.get('delay', 0.5))
                    if not paras and g['desc']:
                        paras = [g['desc']]
                text = '\n'.join(paras)[: 24000 if multi else 2600]
                new.append(dict(id=nid, src=src['key'], title=g['title'], link=g['link'], date=g['date'], cats=g['cats'], links=links[:8],
                                text=text, multi=multi))
                nid += 1; kept += 1
            if min(g['date'] for g in got) < floor:
                break
            time.sleep(src.get('delay', 0.7))
        report.append(f"{src['name']}: {kept} new (read {got_n} items back to {floor})")
    if reached == 0:
        print('NETWORK: no source could be reached'); print('\n'.join(report)); sys.exit(3)
    new.sort(key=lambda g: (g['date'], g['id']))
    if not dry:
        os.makedirs(WORK, exist_ok=True)
        with open(os.path.join(WORK, 'queue.jsonl'), 'a') as f:
            for g in new:
                f.write(json.dumps(dict(id=g['id'], src=NAME[g['src']], date=g['date'], title=g['title'], tags=g['cats'], links=g['links'],
                                        multi=g['multi'], text=g['text']), ensure_ascii=False) + '\n')
        for g in new:
            body = g['title'] + '\n' + g['text']
            row = dict(id=g['id'], src=g['src'], title=g['title'], link=g['link'], date=g['date'], cats=g['cats'], links=g['links'],
                       money=[[c, round(v)] for c, v in dict.fromkeys(money(body))])
            if g['src'] == 'eus':
                row['amts'] = amounts(body, skip_valuation=False)
            arts.append(row)
        json.dump(arts, open(ART, 'w'), ensure_ascii=False, indent=0)
    print('\n'.join(report))
    print(f'{len(new)} new articles' + (f": ids {new[0]['id']}-{new[-1]['id']}" if new else '') + (' (dry run, nothing saved)' if dry else ''))


if __name__ == '__main__':
    main()
