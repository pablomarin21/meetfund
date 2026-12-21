"""Tell the search engines that take IndexNow (Bing, Yandex, Seznam, Naver) that the pages changed.
The key is in build.py (INDEXNOW), which writes it to docs/<key>.txt; that file has to be live before this runs.
Google does not read IndexNow: it finds the site through the sitemap in Search Console and through links.

  python3 -I scripts/indexnow.py            # every page of the site
  python3 -I scripts/indexnow.py --check    # only check that the key file is live
"""
import json, os, re, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from siteurl import site  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = open(os.path.join(ROOT, 'build.py')).read()
SITE = site()
KEY = re.search(r"^INDEXNOW = '([0-9a-f]+)'", src, re.M).group(1)
LANGS = ['en', 'es', 'fr', 'de', 'it', 'pt']
UA = {'User-Agent': 'site-check'}


def live_key():
    try:
        with urllib.request.urlopen(urllib.request.Request(SITE + KEY + '.txt', headers=UA), timeout=20) as r:
            return r.status == 200 and r.read().decode().strip() == KEY
    except Exception:
        return False


if not live_key():
    sys.exit('the key file is not live yet: ' + SITE + KEY + '.txt')
if '--check' in sys.argv:
    sys.exit(print('key file live'))
urls = [SITE + ('' if lg == 'en' else lg + '/') for lg in LANGS]
urls += [SITE + ('' if lg == 'en' else lg + '/') + p for lg in LANGS for p in ('privacy.html', 'legal.html')
         if os.path.exists(os.path.join(ROOT, 'docs', '' if lg == 'en' else lg, p))]
body = json.dumps({'host': SITE.split('/')[2], 'key': KEY, 'keyLocation': SITE + KEY + '.txt', 'urlList': urls}).encode()
req = urllib.request.Request('https://api.indexnow.org/indexnow', data=body, method='POST',
                             headers={**UA, 'Content-Type': 'application/json; charset=utf-8'})
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        print('indexnow', r.status, len(urls), 'urls')
except urllib.error.HTTPError as e:
    sys.exit('indexnow %s %s' % (e.code, e.read()[:200]))
