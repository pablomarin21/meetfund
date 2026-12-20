"""Finds EU-Startups funding articles that are not in data/articles.json yet.

For each new article it
  - appends its metadata to data/articles.json (title, link, date, tags, outbound links, euro amounts in the body; never the text), and
  - writes the first paragraphs to work/new.jsonl, which is git-ignored, so the extraction step can read them (see pipeline/EXTRACT.md).
The paywalled "Weekly funding round-up" is skipped.
Run: python3 -I pipeline/fetch_new.py        prints how many articles are new
"""
import html, json, os, re, subprocess, sys, time, datetime
from email.utils import parsedate_to_datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
from amounts import amounts  # noqa: E402

ART = os.path.join(ROOT, 'data', 'articles.json')
WORK = os.path.join(ROOT, 'work')
FEED = 'https://www.eu-startups.com/category/fundin/feed/?paged={}'
UA = 'Mozilla/5.0 (compatible; raised-europe/1.0; RSS reader)'


def get(u):
    r = subprocess.run(['curl', '-sL', '-A', UA, '--max-time', '40', u], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f'curl failed ({r.returncode}) for {u}')
    return r.stdout.decode('utf-8', 'replace')


def clean(s):
    return html.unescape(re.sub(r'<[^>]+>', '', s)).strip()


def items(page):
    x = get(FEED.format(page))
    if '<rss' not in x[:2000]:
        raise RuntimeError(f'not an RSS feed on page {page}: {x[:120]!r}')
    for it in re.findall(r'<item>(.*?)</item>', x, re.S):
        title = clean(re.search(r'<title>(.*?)</title>', it, re.S).group(1))
        link = re.search(r'<link>(.*?)</link>', it).group(1).strip()
        d = parsedate_to_datetime(re.search(r'<pubDate>(.*?)</pubDate>', it).group(1)).strftime('%Y-%m-%d')
        cats = [clean(c) for c in re.findall(r'<category><!\[CDATA\[(.*?)\]\]>', it)]
        c = re.search(r'<content:encoded><!\[CDATA\[(.*?)\]\]>', it, re.S)
        c = c.group(1) if c else ''
        paras = [clean(p) for p in re.findall(r'<p[^>]*>(.*?)</p>', c, re.S)]
        paras = [p for p in paras if p and not p.startswith('The post ')]
        links = [l for l in re.findall(r'href="([^"]+)"', c) if 'eu-startups.com' not in l]
        yield dict(title=title, link=link, date=d, cats=cats, text='\n'.join(paras[:6]), links=links[:6])


def main():
    arts = json.load(open(ART))
    known = {a['link'] for a in arts}
    newest = max(a['date'] for a in arts)
    floor = (datetime.date.fromisoformat(newest) - datetime.timedelta(days=10)).isoformat()
    nid = max(a['id'] for a in arts) + 1
    new = []
    for page in range(1, 15):
        got = list(items(page))
        if not got:
            break
        fresh = [g for g in got if g['link'] not in known and g['date'] >= floor]
        for g in fresh:
            if re.search(r'weekly funding round-up', g['title'], re.I):
                continue
            known.add(g['link'])
            g['id'] = nid; nid += 1
            new.append(g)
        if not fresh or min(g['date'] for g in got) < floor:
            break
        time.sleep(1)
    new.sort(key=lambda g: (g['date'], g['id']))
    os.makedirs(WORK, exist_ok=True)
    with open(os.path.join(WORK, 'new.jsonl'), 'w') as f:
        for g in new:
            f.write(json.dumps(dict(id=g['id'], date=g['date'], title=g['title'], tags=g['cats'], links=g['links'], text=g['text']),
                               ensure_ascii=False) + '\n')
    for g in new:
        arts.append(dict(id=g['id'], title=g['title'], link=g['link'], date=g['date'], cats=g['cats'], links=g['links'],
                         amts=amounts(g['title'] + '\n' + g['text'], skip_valuation=False)))
    json.dump(arts, open(ART, 'w'), ensure_ascii=False, indent=0)
    print(f'{len(new)} new articles' + (f": ids {new[0]['id']}-{new[-1]['id']}" if new else ''))


if __name__ == '__main__':
    main()
