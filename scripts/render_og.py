"""Renders the link-preview images once, by hand (not part of the daily build; build.py only links the files):
  docs/og/og-<lang>.jpg      1200x630, one per language, for og:image / twitter:image
  docs/apple-touch-icon.png  180x180, docs/favicon.svg on the site's cream
Needs Playwright with Chromium (here: the system python3): /usr/bin/python3 scripts/render_og.py
Headless only. The fonts are the site's own files in docs/vendor/fonts, the photo is the landing's (NASA, public domain).
"""
import html
import os
import pathlib
import shutil
import sys
import tempfile

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCS = ROOT / 'docs'
FONTS = DOCS / 'vendor' / 'fonts'
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from siteurl import site  # noqa: E402
ADDRESS = site().split('//', 1)[1].rstrip('/')
# the line under the name: what Raised is, in the page's language (first part stronger); keep in step with OG_ALT in build.py
LINE = {
    'en': ('Startups meet investors,', 'on top of funding rounds from around the world, each with its source.'),
    'es': ('Startups e inversores se encuentran,', 'sobre rondas de todo el mundo, cada una con su fuente.'),
    'fr': ('Startups et investisseurs se rencontrent,', 'sur des levées du monde entier, chacune avec sa source.'),
    'de': ('Startups treffen Investoren,', 'auf Basis von Finanzierungsrunden aus aller Welt, jede mit Quelle.'),
    'it': ('Startup e investitori si incontrano,', 'sui round di tutto il mondo, ognuno con la sua fonte.'),
    'pt': ('Startups e investidores encontram-se,', 'sobre rondas de todo o mundo, cada uma com a sua fonte.'),
}
ARGS = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']
LATIN = 'U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD'


def faces():
    out = []
    for fam, f, w in (('Fraunces', 'fraunces-normal', '400 700'), ('Schibsted Grotesk', 'schibsted-grotesk-normal', '400 800')):
        out.append("@font-face{font-family:'%s';font-style:normal;font-weight:%s;src:url(%s) format('woff2');unicode-range:%s}"
                   % (fam, w, (FONTS / (f + '-latin.woff2')).as_uri(), LATIN))
        out.append("@font-face{font-family:'%s';font-style:normal;font-weight:%s;src:url(%s) format('woff2')}"
                   % (fam, w, (FONTS / (f + '-latin-ext.woff2')).as_uri()))
    return '\n'.join(out)


def card(lang):
    strong, rest = LINE[lang]
    photo = (DOCS / 'vendor' / 'horizon.webp').as_uri()
    return f"""<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8"><style>
{faces()}
*{{box-sizing:border-box;margin:0}}
html,body{{width:1200px;height:630px;overflow:hidden;background:#15303d}}
.c{{position:relative;width:1200px;height:630px;color:#f6f2e9;font-family:'Schibsted Grotesk',sans-serif;
  background:linear-gradient(180deg,rgba(21,48,61,0) 0%,rgba(21,48,61,.25) 30%,rgba(21,48,61,.88) 62%,#15303d 100%),
             linear-gradient(90deg,rgba(21,48,61,.55),rgba(21,48,61,0) 70%),
             url({photo}) center 0/1500px auto no-repeat,#15303d}}
.in{{position:absolute;left:84px;right:84px;bottom:66px;display:flex;flex-direction:column;gap:26px}}
.name{{display:flex;align-items:center;gap:26px;font-family:'Fraunces',serif;font-weight:650;font-variation-settings:"SOFT" 80,"opsz" 144;
  font-size:150px;line-height:.9;letter-spacing:-.03em}}
.ball{{position:relative;width:92px;height:92px;border-radius:50%;flex:none;margin-top:16px;
  background:radial-gradient(circle at 32% 28%,#bfe0ee,#3f86a8 46%,#17465d);box-shadow:inset -10px -14px 24px rgba(8,30,42,.45)}}
.ball::after{{content:"";position:absolute;right:3px;top:7px;width:32px;height:32px;border-radius:50%;background:#b84a2e;box-shadow:0 0 0 7px #15303d}}
.line{{font-size:40px;line-height:1.24;max-width:1010px;text-wrap:pretty;color:rgba(246,242,233,.82);font-weight:400;letter-spacing:-.005em}}
.line b{{color:#f6f2e9;font-weight:700}}
.foot{{display:flex;align-items:center;gap:16px;font-size:27px;font-weight:600;letter-spacing:.01em;color:rgba(246,242,233,.9)}}
.foot i{{width:44px;height:6px;border-radius:3px;background:#b84a2e;flex:none}}
</style></head><body><div class="c"><div class="in">
<div class="name"><span class="ball"></span>Raised</div>
<p class="line"><b>{html.escape(strong)}</b> {html.escape(rest)}</p>
<div class="foot"><i></i>{ADDRESS}</div>
</div></div></body></html>"""


def icon():
    svg = (DOCS / 'favicon.svg').as_uri()
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>*{{margin:0}}html,body{{width:180px;height:180px;overflow:hidden;background:#f6f2e9}}
img{{position:absolute;left:24px;top:24px;width:132px;height:132px}}</style></head><body><img src="{svg}" alt=""></body></html>"""


def main():
    out = DOCS / 'og'
    out.mkdir(exist_ok=True)
    tmp = pathlib.Path(tempfile.mkdtemp(prefix='raised-og-'))
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True, args=ARGS)
            pg = b.new_page(viewport={'width': 1200, 'height': 630}, device_scale_factor=1)
            for lang in (sys.argv[1:] or list(LINE)):
                f = tmp / f'og-{lang}.html'
                f.write_text(card(lang), encoding='utf-8')
                pg.goto(f.as_uri())
                pg.evaluate('document.fonts.ready')
                ok = pg.evaluate("[...document.fonts].filter(f => f.status === 'loaded').map(f => f.family)")
                if 'Fraunces' not in ok or 'Schibsted Grotesk' not in ok:
                    raise SystemExit(f'{lang}: fonts did not load ({ok})')
                over = pg.evaluate("[...document.querySelectorAll('.in, .in *')].some(e => { const r = e.getBoundingClientRect(); "
                                   "return r.left < 0 || r.top < 0 || r.right > 1200 || r.bottom > 630 })")
                if over:
                    raise SystemExit(f'{lang}: text runs off the card')
                dst = out / f'og-{lang}.jpg'
                pg.screenshot(path=str(dst), type='jpeg', quality=84)
                print(dst.relative_to(ROOT), dst.stat().st_size // 1024, 'KB')
            pg.close()
            pg = b.new_page(viewport={'width': 180, 'height': 180}, device_scale_factor=1)
            f = tmp / 'icon.html'
            f.write_text(icon(), encoding='utf-8')
            pg.goto(f.as_uri())
            pg.wait_for_function("document.images[0].complete && document.images[0].naturalWidth > 0")
            dst = DOCS / 'apple-touch-icon.png'
            pg.screenshot(path=str(dst), type='png')
            print(dst.relative_to(ROOT), dst.stat().st_size // 1024, 'KB')
            b.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
