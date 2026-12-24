"""The home on a phone over 4G, as Lighthouse's mobile run sets it: 150 ms round trip, 1.6 Mbit/s down, 750 kbit/s up and a
CPU four times slower. For a first visit and a returning one it prints, in ms, the first paint, the first screen's figures
(painted from home.json), the largest paint and the moment the whole base is in, then the KB downloaded by then and how much
the page jumps while it loads (0: nothing moves). A first visit also gives the moment the first choice is open.
The directory API is answered here, so nothing is written anywhere. Goal: first paint, first choice, first screen and largest
paint (what Google measures) under 2.5 s, and jumps under 0.1.

  python3 scripts/serve.py &                                  # docs/ on 8772, compressed like GitHub Pages
  python3 scripts/perf_home.py                                # 3 runs of es/ on the local build
  python3 scripts/perf_home.py https://pablomarin21.github.io/meetfund/ 5"""
import json, statistics, sys
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8772/'
RUNS = int(sys.argv[2]) if len(sys.argv) > 2 else 3
WATCH = """
window.__m = {jump: 0};
new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__m.jump += e.value }).observe({type: 'layout-shift', buffered: true});
new PerformanceObserver(l => { for (const e of l.getEntries()) window.__m.lcp = e.startTime }).observe({type: 'largest-contentful-paint', buffered: true});
new MutationObserver(() => {
  const w = document.getElementById('week'), g = document.getElementById('gate');
  if (g && g.open && !window.__m.gate) window.__m.gate = performance.now();
  if (w && w.textContent && !window.__m.first) window.__m.first = performance.now();
  if (document.readyState !== 'loading' && !document.getElementById('boot') && !window.__m.data) window.__m.data = performance.now();
}).observe(document, {childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['open']});
"""
worst = jump = 0
with sync_playwright() as p:
    b = p.chromium.launch()
    for visit in ('first', 'back'):
        res = []
        for i in range(RUNS):
            c = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=3, is_mobile=True, has_touch=True)
            pg = c.new_page()
            pg.route('**/functions/v1/**', lambda r: r.fulfill(status=200, content_type='application/json',
                                                               body=json.dumps({'startups': [], 'investors': [], 'mail': False})))
            if visit == 'back':
                pg.add_init_script("localStorage.setItem('raised-role', 'look'); localStorage.setItem('raised-gate', '1')")
            pg.add_init_script(WATCH)
            cdp = c.new_cdp_session(pg)
            cdp.send('Network.enable')
            cdp.send('Network.emulateNetworkConditions', {'offline': False, 'latency': 150, 'downloadThroughput': 204800, 'uploadThroughput': 96000})
            cdp.send('Emulation.setCPUThrottlingRate', {'rate': 4})
            got = {}
            cdp.on('Network.loadingFinished', lambda e: got.__setitem__(e['requestId'], e['encodedDataLength']))
            pg.goto(BASE + 'es/', wait_until='load', timeout=120000)
            pg.wait_for_function('window.__m.data', timeout=120000)
            pg.wait_for_timeout(500)
            m = pg.evaluate("({fcp: (performance.getEntriesByName('first-contentful-paint')[0] || {}).startTime, first: window.__m.first, lcp: window.__m.lcp, data: window.__m.data, gate: window.__m.gate, jump: window.__m.jump})")
            m['kb'] = sum(got.values()) / 1024
            res.append(m)
            c.close()
        med = {k: statistics.median([r[k] or 0 for r in res]) for k in ('fcp', 'first', 'lcp', 'data', 'kb', 'gate', 'jump')}
        print(f"{visit:5s} visit, median of {RUNS}: first paint {med['fcp']:.0f} ms, {'first choice %.0f ms, ' % med['gate'] if med['gate'] else ''}first screen {med['first']:.0f} ms, "
              f"largest paint {med['lcp']:.0f} ms, whole base {med['data']:.0f} ms, {med['kb']:.0f} KB by then, jumps {med['jump']:.3f}")
        worst = max(worst, med['fcp'], med['first'], med['lcp'], med['gate']); jump = max(jump, med['jump'])
    b.close()
print('goal met: everything above under 2.5 s, and jumps under 0.1' if worst < 2500 and jump < .1 else 'goal missed: %.0f ms, jumps %.3f' % (worst, jump))
sys.exit(0 if worst < 2500 and jump < .1 else 1)
