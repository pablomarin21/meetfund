"""A domain of its own is one setting: builds a copy of the site with DOMAIN set (in a temporary folder; the real docs/ is not
touched) and checks that every address follows it and that docs/CNAME names it; then the same copy with DOMAIN empty
gives the GitHub Pages address and no CNAME.

  python3 -I scripts/test_domain.py
"""
import os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLD = 'pablomarin21.github.io/meetfund'
NEW = 'raised.example'
bad = 0


def chk(name, cond, extra=''):
    global bad
    print(('ok   ' if cond else 'FAIL ') + name + ('' if cond or extra == '' else ' :: ' + str(extra)[:300]))
    bad += 0 if cond else 1


def build(tmp, domain):
    p = os.path.join(tmp, 'build.py')
    s = open(p).read()
    s = re.sub(r"^DOMAIN = '[^']*'", f"DOMAIN = '{domain}'", s, count=1, flags=re.M)
    open(p, 'w').write(s)
    r = subprocess.run([sys.executable, '-I', 'build.py', '--geo', '0'], cwd=tmp, capture_output=True, text=True, timeout=600)
    chk(f'build with DOMAIN={domain!r} runs', r.returncode == 0, r.stderr[-600:])
    out = {}
    for d, _, fs in os.walk(os.path.join(tmp, 'docs')):
        for f in fs:
            if f.endswith(('.html', '.xml', '.txt', '.json')) and 'logos' not in d and 'vendor' not in d:
                out[os.path.relpath(os.path.join(d, f), os.path.join(tmp, 'docs'))] = open(os.path.join(d, f), errors='replace').read()
    return out


with tempfile.TemporaryDirectory() as tmp:
    for x in ['build.py', 'src', 'data', 'pipeline', 'legal', 'docs', 'scripts']:
        a = os.path.join(ROOT, x)
        (shutil.copytree if os.path.isdir(a) else shutil.copy)(a, os.path.join(tmp, x))
    site = build(tmp, NEW)
    left = sorted(k for k, v in site.items() if OLD in v)
    chk('no page or file still names the GitHub Pages address', not left, left[:6])
    idx = site.get('es/index.html', '')
    chk('canonical and hreflang follow the domain', f'<link rel="canonical" href="https://{NEW}/es/">' in idx and
        f'hreflang="x-default" href="https://{NEW}/"' in idx, re.findall(r'<link rel="canonical"[^>]*>', idx))
    chk("the page's own address follows the domain", f"const SITE='https://{NEW}/'" in idx)
    # the page knows its own host: it is the site, not a preview of it (which loads the globe from elsewhere and links to the live one)
    m = re.search(r'^const PREVIEW=!\((.*)\);$', idx, flags=re.M)
    chk('on its domain the page is not a preview, and it goes to the reader\'s language', m is not None and "location.hostname===SITE.split('/')[2]" in m.group(1) and
        re.search(r'OWN=[^;]*' + re.escape(NEW), idx) is not None, [m and m.group(0)[:200], re.findall(r'.{0,20}OWN=[^;]*', idx)[:2]])
    chk('Open Graph follows the domain', re.search(rf'<meta property="og:url" content="https://{re.escape(NEW)}/es/"', idx) is not None)
    chk('sitemap and robots follow the domain', f'<loc>https://{NEW}/</loc>' in site.get('sitemap.xml', '') and
        f'Sitemap: https://{NEW}/sitemap.xml' in site.get('robots.txt', ''))
    chk('docs/CNAME names the domain', open(os.path.join(tmp, 'docs', 'CNAME')).read().strip() == NEW if os.path.exists(os.path.join(tmp, 'docs', 'CNAME')) else False)
    r = subprocess.run([sys.executable, '-I', '-c', 'import sys; sys.path.insert(0, "scripts"); from siteurl import site; print(site())'], cwd=tmp, capture_output=True, text=True)
    chk('the helper scripts read the same setting', r.stdout.strip() == f'https://{NEW}/', r.stdout + r.stderr)
    site = build(tmp, '')
    chk('back to empty: the GitHub Pages address, and no CNAME', not os.path.exists(os.path.join(tmp, 'docs', 'CNAME')) and
        f'<link rel="canonical" href="https://{OLD}/es/">' in site.get('es/index.html', '') and NEW not in site.get('sitemap.xml', ''))
print('all passed' if not bad else f'{bad} failed')
sys.exit(1 if bad else 0)
