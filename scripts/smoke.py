"""The last look before the daily update goes online (scripts/daily.sh): the files that were built, and the site itself opened
in a headless browser. Exit code 0: publish it. 1: do not.

  python3 scripts/smoke.py [folder] [--against <git ref>]     # defaults: docs/ and HEAD. No -I: Playwright is a user package

The files: the data parses, no round went missing against what is online, the total did not jump, no page was left half written.
The browser: the home, the rounds, one round and the investors open in two languages with no script error. Without Playwright
only the files are checked. The directory API is answered here, so nothing is asked of the real one; the globe is not loaded
(it is drawn by the processor in a headless browser, and slow)."""
import functools, json, os, re, subprocess, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import serve  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
args = sys.argv[1:]
REF = args.pop(args.index('--against') + 1) if '--against' in args else 'HEAD'
args = [a for a in args if a != '--against']
DOCS = os.path.abspath(args[0]) if args else os.path.join(ROOT, 'docs')
bad = []


def no(why):
    bad.append(why)
    print('smoke: ' + why)


def files():
    read = lambda f: open(os.path.join(DOCS, f), encoding='utf-8').read()
    tot = lambda d: (sum(r['k'] == 'round' for r in d['rounds']), sum(r.get('a') or 0 for r in d['rounds'] if r['k'] == 'round'))
    n, a = tot(json.loads(read('rounds.json')))
    json.loads(read('home.json'))
    old = subprocess.run(['git', 'show', REF + ':docs/rounds.json'], cwd=ROOT, capture_output=True)
    if old.returncode == 0:
        n0, a0 = tot(json.loads(old.stdout))
        if n < n0 * .97:
            no(f'{n} rounds, and {n0} are online')
        if not .7 * a0 < a < 1.6 * a0:
            no(f'{a / 1e9:.1f} bn euros raised, and {a0 / 1e9:.1f} online')
    for lang in ('', 'es/', 'fr/', 'de/', 'it/', 'pt/'):
        s = read(lang + 'index.html')
        left = re.findall(r'%[A-Z][A-Z_]{2,}%', s)
        if left or len(s) < 100000 or not s.rstrip().endswith('</html>'):
            no(f'{lang or "en/"}index.html is not whole: {len(s)} characters {left[:3]}')
    return n


def look(base, n, wait):
    """Opens the site; -> what is wrong with it, or [], and whether it was only late (nothing broken was seen)."""
    from playwright.sync_api import sync_playwright
    out, late = [], []
    with sync_playwright() as p:
        b = p.chromium.launch()
        for lang, w, h in (('', 1280, 860), ('es/', 390, 844)):
            c = b.new_context(viewport={'width': w, 'height': h}, locale='en-GB', reduced_motion='reduce')
            c.add_init_script("localStorage.setItem('raised-role','look')")
            c.route(re.compile(r'^https?://(?!127\.0\.0\.1)'), lambda r: r.fulfill(status=200, content_type='application/json',
                    headers={'access-control-allow-origin': '*'}, body='{"startups":[],"investors":[],"mail":false,"gid":""}'))
            c.route('**/globe.js', lambda r: r.abort())
            pg = c.new_page()
            errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
            pg.on('console', lambda m: errs.append(m.text[:200]) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
            pg.set_default_timeout(wait)
            say = lambda what, slow=False: (out.append(f'{lang or "en/"} {what}'), late.append(slow))

            def until(js, what, loading=False):  # a script error ends the wait: the page will not get there
                end = time.time() + wait / 1000
                while not pg.evaluate(js):
                    if errs:
                        raise RuntimeError(what)
                    if time.time() > end:
                        raise (TimeoutError if loading else RuntimeError)(f'{what} ({wait // 1000} s)')  # once loaded, a list is there at once
                    pg.wait_for_timeout(100)
            try:
                pg.goto(base + lang)
                # the loading notice goes away, or stops on "could not load" (its animation is taken off)
                until("() => { const b = document.querySelector('#boot'); return !b || b.style.animationName === 'none' }", 'the page did not finish loading', loading=True)
                if pg.locator('#boot').count():
                    raise RuntimeError('the page says it could not load')
                shown = re.sub(r'\D', '', pg.inner_text('#hr'))
                if shown != str(n):
                    say(f'the home says {shown} rounds, and the data has {n}')
                if pg.locator('#ltlist .row').count() < 6:
                    say('the latest rounds are missing')
                pg.evaluate("() => { location.hash = 'rounds' }")
                until("() => document.querySelectorAll('[data-v=\"rounds\"] .row').length > 9", 'the list of rounds is empty')
                pg.click('[data-v="rounds"] .row >> nth=0')
                until("() => !!document.querySelector('#dlg[open] #dlg-h')", 'a round does not open')
                pg.keyboard.press('Escape')
                pg.evaluate("() => { location.hash = 'investors' }")
                until("() => document.querySelectorAll('[data-v=\"investors\"] a.nm').length > 9", 'the list of investors is empty')
            except Exception as e:  # noqa: BLE001 (whatever stops the look is a reason not to publish)
                say(str(e).split('\n')[0][:200], type(e).__name__ == 'TimeoutError')
            for e in errs[:2]:
                say(f'script error: {e}')
            c.close()
        b.close()
    return out, all(late)


def main():
    try:
        n = files()
    except Exception as e:  # noqa: BLE001
        no(f'the files do not read: {type(e).__name__} {str(e)[:200]}')
    if bad:
        return 1
    try:
        import playwright.sync_api  # noqa: F401
    except ImportError:
        print(f'smoke: {n} rounds; no browser here, only the files were checked')
        return 0
    srv = serve.Server(('127.0.0.1', 0), functools.partial(serve.Handler, directory=DOCS))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{srv.server_address[1]}/'
    # this Mac renders videos too, and at times a page takes minutes to open: when it is only late, look again after a while
    for wait, pause in ((60, 0), (120, 5), (120, 15), (120, 30)):
        if pause:
            print(f'smoke: only late, {wrong[0]}; again in {pause} min', flush=True)
            time.sleep(pause * 60)
        wrong, slow = look(base, n, wait * 1000)
        if not wrong or not slow:
            break
    for w in wrong:
        no(w)
    if not wrong:
        print(f'smoke: {n} rounds, the site opens and works')
    return 1 if wrong else 0


if __name__ == '__main__':
    sys.exit(main())
