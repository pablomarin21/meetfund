/* Raised · the 3D globe. Loaded only when the globe band comes into view.
   RaisedGlobe.mount(el, opts) -> { set(mode, metric), relabel(fn), pause(), resume() }
   opts: base (site root), countries [{name, iso, n, a}], cities [{name, co, lat, lng, n, a}], recent [{lat, lng}],
         mode 'co' | 'ci', metric 'a' | 'n', label(kind, item) -> html, onPick(kind, item), reduced (bool) */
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
  const ramp = s => { const a = [16, 184, 119], b = [255, 214, 224]; const k = Math.min(1, Math.max(0, s)); return `rgba(${a.map((x, i) => Math.round(x + (b[i] - x) * k)).join(',')},0.92)`; };

  async function mount(el, o) {
    if (!webgl()) throw new Error('nowebgl');
    const feats = await libsOnce(o.base, o.cdn);
    const byId = new Map(), byName = new Map();
    feats.forEach(f => { byId.set(String(f.id), f); byName.set(f.properties.name, f); });
    const small = () => el.clientWidth < 640;
    el.textContent = '';
    const g = new Globe(el, { animateIn: !o.reduced })
      .width(el.clientWidth).height(el.clientHeight)
      .backgroundColor('rgba(0,0,0,0)')
      .showAtmosphere(true).atmosphereColor('#10b877').atmosphereAltitude(0.2);
    const mat = g.globeMaterial();
    if (mat.color) mat.color.set('#05170f');
    if (mat.emissive) { mat.emissive.set('#03110a'); mat.emissiveIntensity = 0.6; }
    if ('shininess' in mat) mat.shininess = 4;
    // land drawn as a field of dots
    g.hexPolygonsData(feats.filter(f => String(f.id) !== '010')).hexPolygonResolution(small() ? 2 : 3).hexPolygonMargin(0.45)
      .hexPolygonColor(() => 'rgba(16,184,119,0.42)').hexPolygonAltitude(0.003);
    if (g.hexPolygonUseDots) g.hexPolygonUseDots(true);

    const countries = o.countries.map(c => ({ ...c, feat: byId.get(c.iso) || byName.get(ALT[c.name] || c.name) })).filter(c => c.feat);
    let mode = o.mode, metric = o.metric, hover = null;
    const val = x => metric === 'a' ? x.a : x.n;
    function apply() {
      if (mode === 'co') {
        const mx = Math.max(1, ...countries.map(val));
        g.pointsData([]);
        g.polygonsData(countries.map(c => ({ type: 'Feature', geometry: c.feat.geometry, properties: {}, c })))
          .polygonAltitude(p => 0.01 + 0.12 * Math.sqrt(val(p.c) / mx) + (hover === p ? 0.02 : 0))
          .polygonCapColor(p => hover === p ? '#ffffff' : ramp(Math.sqrt(val(p.c) / mx)))
          .polygonSideColor(() => 'rgba(16,184,119,0.28)')
          .polygonStrokeColor(() => '#04140d')
          .polygonLabel(p => o.label('co', p.c))
          .onPolygonHover(p => { hover = p; el.style.cursor = p ? 'pointer' : 'grab'; g.polygonAltitude(g.polygonAltitude()).polygonCapColor(g.polygonCapColor()); })
          .onPolygonClick(p => o.onPick('co', p.c))
          .polygonsTransitionDuration(o.reduced ? 0 : 600);
      } else {
        const mx = Math.max(1, ...o.cities.map(val));
        g.polygonsData([]);
        g.pointsData(o.cities).pointLat('lat').pointLng('lng')
          .pointAltitude(c => 0.012 + 0.42 * Math.sqrt(val(c) / mx))
          .pointRadius(c => 0.16 + 0.5 * Math.sqrt(val(c) / mx))
          .pointColor(c => ramp(0.35 + 0.65 * Math.sqrt(val(c) / mx)))
          .pointResolution(12)
          .pointLabel(c => o.label('ci', c))
          .onPointHover(c => { el.style.cursor = c ? 'pointer' : 'grab'; })
          .onPointClick(c => o.onPick('ci', c))
          .pointsTransitionDuration(o.reduced ? 0 : 700);
      }
    }
    apply();
    if (!o.reduced && o.recent.length) {
      g.ringsData(o.recent).ringLat('lat').ringLng('lng')
        .ringColor(() => t => `rgba(255,214,224,${Math.max(0, 1 - t)})`)
        .ringMaxRadius(3.2).ringPropagationSpeed(2.2).ringRepeatPeriod(1600).ringAltitude(0.004);
    }
    g.pointOfView({ lat: 50, lng: 10, altitude: small() ? 2.05 : 1.62 }, 0);
    const ctr = g.controls();
    ctr.autoRotate = !o.reduced; ctr.autoRotateSpeed = 0.32; ctr.enableZoom = false; ctr.enablePan = false;
    const stopSpin = () => { ctr.autoRotate = false; };
    el.addEventListener('pointerdown', stopSpin, { once: true });
    el.style.cursor = 'grab';
    new ResizeObserver(() => { if (el.clientWidth) g.width(el.clientWidth).height(el.clientHeight); }).observe(el);
    let paused = false;
    new IntersectionObserver(es => es.forEach(e => {
      if (e.isIntersecting && paused) { g.resumeAnimation(); paused = false; }
      else if (!e.isIntersecting && !paused) { g.pauseAnimation(); paused = true; }
    })).observe(el);
    return {
      set(m, k) { mode = m; metric = k; hover = null; apply(); },
      relabel(fn) { o.label = fn; apply(); },
      pause() { g.pauseAnimation(); paused = true; },
      resume() { g.resumeAnimation(); paused = false; },
    };
  }
  return { mount, webgl };
})();
