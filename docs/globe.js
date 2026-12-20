/* Raised · the 3D globe of the landing hero.
   RaisedGlobe.mount(el, opts) -> { set(mode, metric), relabel(fn), fly(item, ms), mark(item | null), pause(), resume() }
   opts: base (site root), cdn (bool), countries [{name, iso, n, a}], cities [{name, co, lat, lng, n, a}], recent [{lat, lng}],
         mode 'co' | 'ci', metric 'a' | 'n', label(kind, item) -> html, onPick(kind, item), onMark(item), onGrab(), reduced (bool)
   fly/mark take {lat, lng, html}: the camera travels there, a marker with that html is pinned on the city and an arc is
   drawn from the previous marked place, so a tour of rounds leaves a short trail. */
window.RaisedGlobe = (() => {
  const load = src => new Promise((ok, ko) => { const s = document.createElement('script'); s.src = src; s.onload = ok; s.onerror = ko; document.head.appendChild(s); });
  let libs = null;
  // vendor/ on the public site; the same pinned files from jsDelivr where the page is a preview without them
  const CDN = { globe: 'https://cdn.jsdelivr.net/npm/globe.gl@2.46.2/dist/globe.gl.min.js', topo: 'https://cdn.jsdelivr.net/npm/topojson-client@3.1.0/dist/topojson-client.min.js',
    map: 'https://cdn.jsdelivr.net/npm/world-atlas@2.0.2/countries-110m.json' };
  const libsOnce = (base, cdn) => libs || (libs = Promise.all([
    window.Globe ? 0 : load(cdn ? CDN.globe : base + 'vendor/globe.gl.min.js'),
    window.topojson ? 0 : load(cdn ? CDN.topo : base + 'vendor/topojson-client.min.js'),
  ]).then(() => fetch(cdn ? CDN.map : base + 'vendor/countries-110m.json')).then(r => { if (!r.ok) throw new Error('map ' + r.status); return r.json(); })
    .then(topo => topojson.feature(topo, topo.objects.countries).features.map(clean).filter(Boolean))
    .catch(e => { libs = null; throw e; }));
  // drop degenerate rings (the 110m map has a one-point polygon that breaks the hex layer)
  const ok = ring => new Set(ring.map(c => c[0].toFixed(5) + ',' + c[1].toFixed(5))).size >= 3;
  function clean(f) {
    const g = f.geometry; if (!g) return null;
    const polys = (g.type === 'Polygon' ? [g.coordinates] : g.coordinates).filter(p => p[0] && ok(p[0])).map(p => p.filter(ok));
    if (!polys.length) return null;
    return { ...f, geometry: { type: 'MultiPolygon', coordinates: polys } };
  }
  const webgl = () => { try { const c = document.createElement('canvas'); return !!(window.WebGLRenderingContext && (c.getContext('webgl2') || c.getContext('webgl'))); } catch (e) { return false; } };
  const ALT = { 'United States': 'United States of America', 'North Macedonia': 'Macedonia', 'Bosnia and Herzegovina': 'Bosnia and Herz.' };
  // emerald -> pink, by share of the top value
  const ramp = (s, al = 0.92) => { const a = [25, 201, 138], b = [255, 214, 224]; const k = Math.min(1, Math.max(0, s)); return `rgba(${a.map((x, i) => Math.round(x + (b[i] - x) * k)).join(',')},${al})`; };

  async function mount(el, o) {
    if (!webgl()) throw new Error('nowebgl');
    const feats = await libsOnce(o.base, o.cdn);
    const byId = new Map(), byName = new Map();
    feats.forEach(f => { byId.set(String(f.id), f); byName.set(f.properties.name, f); });
    const small = () => el.clientWidth < 560;
    el.textContent = '';
    const g = new Globe(el, { animateIn: !o.reduced })
      .width(el.clientWidth).height(el.clientHeight)
      .backgroundColor('rgba(0,0,0,0)')
      .showAtmosphere(true).atmosphereColor('#19c98a').atmosphereAltitude(0.22);
    const mat = g.globeMaterial();
    if (mat.color) mat.color.set('#04170f');
    if (mat.emissive) { mat.emissive.set('#03120b'); mat.emissiveIntensity = 0.7; }
    if ('shininess' in mat) mat.shininess = 6;
    // land drawn as a field of dots
    const land = feats.filter(f => String(f.id) !== '010');
    g.hexPolygonsData(land).hexPolygonResolution(small() ? 2 : 3).hexPolygonMargin(0.45)
      .hexPolygonColor(() => 'rgba(25,201,138,0.40)').hexPolygonAltitude(0.003);
    if (g.hexPolygonUseDots) g.hexPolygonUseDots(true);

    const countries = o.countries.map(c => ({ ...c, feat: byId.get(c.iso) || byName.get(ALT[c.name] || c.name) })).filter(c => c.feat);
    let mode = o.mode, metric = o.metric, hover = null;
    const val = x => metric === 'a' ? x.a : x.n;
    function apply() {
      if (mode === 'co') {
        const mx = Math.max(1, ...countries.map(val));
        g.pointsData([]);
        g.polygonsData(countries.map(c => ({ type: 'Feature', geometry: c.feat.geometry, properties: {}, c })))
          .polygonAltitude(p => 0.01 + 0.13 * Math.sqrt(val(p.c) / mx) + (hover === p ? 0.02 : 0))
          .polygonCapColor(p => hover === p ? '#ffffff' : ramp(Math.sqrt(val(p.c) / mx)))
          .polygonSideColor(() => 'rgba(25,201,138,0.28)')
          .polygonStrokeColor(() => '#04140d')
          .polygonLabel(p => o.label('co', p.c))
          .onPolygonHover(p => { hover = p; el.style.cursor = p ? 'pointer' : 'grab'; g.polygonAltitude(g.polygonAltitude()).polygonCapColor(g.polygonCapColor()); })
          .onPolygonClick(p => o.onPick('co', p.c))
          .polygonsTransitionDuration(o.reduced ? 0 : 600);
      } else {
        const mx = Math.max(1, ...o.cities.map(val));
        hover = null;
        // country borders as a faint outline under the city towers
        g.polygonsData(land.map(f => ({ type: 'Feature', geometry: f.geometry, properties: {} })))
          .polygonAltitude(() => 0.005).polygonCapColor(() => 'rgba(0,0,0,0)').polygonSideColor(() => 'rgba(0,0,0,0)')
          .polygonStrokeColor(() => 'rgba(25,201,138,0.38)').polygonLabel(() => '')
          .onPolygonHover(() => {}).onPolygonClick(() => {}).polygonsTransitionDuration(0);
        g.pointsData(o.cities).pointLat('lat').pointLng('lng')
          .pointAltitude(c => 0.012 + 0.34 * Math.sqrt(val(c) / mx))
          .pointRadius(c => 0.17 + 0.5 * Math.sqrt(val(c) / mx))
          .pointColor(c => ramp(0.3 + 0.7 * Math.sqrt(val(c) / mx)))
          .pointResolution(12)
          .pointLabel(c => o.label('ci', c))
          .onPointHover(c => { el.style.cursor = c ? 'pointer' : 'grab'; })
          .onPointClick(c => o.onPick('ci', c))
          .pointsTransitionDuration(o.reduced ? 0 : 700);
      }
    }
    apply();
    if (!o.reduced && o.recent.length) {
      g.ringsData(o.recent.slice(0, 60)).ringLat('lat').ringLng('lng')
        .ringColor(() => t => `rgba(255,214,224,${Math.max(0, 1 - t)})`)
        .ringMaxRadius(3.2).ringPropagationSpeed(2.2).ringRepeatPeriod(1700).ringAltitude(0.004);
    }
    // the trail of the tour
    g.arcsData([]).arcStartLat('a').arcStartLng('b').arcEndLat('c').arcEndLng('d')
      .arcColor(() => ['rgba(25,201,138,0.15)', 'rgba(25,201,138,0.95)', 'rgba(255,214,224,0.95)'])
      .arcAltitudeAutoScale(0.42).arcStroke(0.45).arcsTransitionDuration(0);
    if (!o.reduced) g.arcDashLength(0.45).arcDashGap(0.18).arcDashAnimateTime(2600);
    // the marker of the round on show
    const mk = document.createElement('button'); mk.type = 'button'; mk.className = 'gmk'; mk.style.pointerEvents = 'auto';
    let marked = null;
    mk.addEventListener('click', () => { if (marked && o.onMark) o.onMark(marked); });
    g.htmlElementsData([]).htmlLat('lat').htmlLng('lng').htmlAltitude(0.02).htmlElement(() => mk);

    // keep the sphere at the same share of the frame whatever its shape
    const fit = () => {
      const w = el.clientWidth, h = el.clientHeight; if (!w || !h) return 2;
      const fov = (g.camera().fov || 50) * Math.PI / 360;
      const ratio = Math.min(0.9, 0.8 * Math.min(w, h) / h);
      return 1 / Math.sin(Math.atan(ratio * Math.tan(fov))) - 1;
    };
    let alt = fit();
    g.pointOfView({ lat: 26, lng: -28, altitude: alt }, 0);
    const ctr = g.controls();
    ctr.autoRotate = !o.reduced; ctr.autoRotateSpeed = 0.35; ctr.enableZoom = false; ctr.enablePan = false;
    el.addEventListener('pointerdown', () => { ctr.autoRotate = false; if (o.onGrab) o.onGrab(); });
    el.style.cursor = 'grab';
    new ResizeObserver(() => {
      if (!el.clientWidth) return;
      g.width(el.clientWidth).height(el.clientHeight);
      const a = fit(); if (Math.abs(a - alt) > 0.02) { alt = a; const p = g.pointOfView(); g.pointOfView({ lat: p.lat, lng: p.lng, altitude: alt }, 0); }
    }).observe(el);
    let paused = false;
    new IntersectionObserver(es => es.forEach(e => {
      if (e.isIntersecting && paused) { g.resumeAnimation(); paused = false; }
      else if (!e.isIntersecting && !paused) { g.pauseAnimation(); paused = true; }
    })).observe(el);
    let trail = [];
    function mark(x) {
      if (!x) { marked = null; g.htmlElementsData([]); return; }
      if (marked && (marked.lat !== x.lat || marked.lng !== x.lng)) {
        trail = trail.concat({ a: marked.lat, b: marked.lng, c: x.lat, d: x.lng }).slice(-3);
        g.arcsData(trail);
      }
      marked = x; mk.innerHTML = x.html || ''; if (x.aria) mk.setAttribute('aria-label', x.aria);
      g.htmlElementsData([{ lat: x.lat, lng: x.lng }]);
    }
    return {
      set(m, k) { mode = m; metric = k; apply(); },
      relabel(fn) { o.label = fn; apply(); },
      fly(x, ms) { ctr.autoRotate = false; mark(x); g.pointOfView({ lat: Math.max(-70, x.lat - 7), lng: x.lng + (small() ? 16 : -5), altitude: alt }, o.reduced ? 0 : ms == null ? 1500 : ms); },
      mark,
      spin(on) { ctr.autoRotate = !!on && !o.reduced; },
      pause() { g.pauseAnimation(); paused = true; },
      resume() { g.resumeAnimation(); paused = false; },
    };
  }
  return { mount, webgl, preload: (base, cdn) => webgl() ? libsOnce(base, cdn).then(() => true, () => false) : Promise.resolve(false) };
})();
