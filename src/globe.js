/* Raised · the globe of the landing hero: the Earth as it looks, with relief, drifting clouds and a thin blue atmosphere.
   RaisedGlobe.mount(el, opts) -> { set(mode, metric), relabel(fn), fly(item, ms), mark(item | null), spin(on), pause(), resume() }
   opts: base (site root), cdn (bool), countries [{name, iso, n, a}], cities [{name, co, lat, lng, n, a}], recent [{lat, lng}],
         mode 'co' | 'ci', metric 'a' | 'n', label(kind, item) -> html, onPick(kind, item), onMark(item), onGrab(), reduced (bool)
   fly/mark take {lat, lng, html}: the camera travels there, a marker with that html is pinned on the city and an arc is
   drawn from the previous marked place, so a tour of rounds leaves a short trail.
   Imagery: NASA Blue Marble (public domain), resized. */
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
  // drop degenerate rings (the 110m map has a one-point polygon)
  const ok = ring => new Set(ring.map(c => c[0].toFixed(5) + ',' + c[1].toFixed(5))).size >= 3;
  function clean(f) {
    const g = f.geometry; if (!g) return null;
    const polys = (g.type === 'Polygon' ? [g.coordinates] : g.coordinates).filter(p => p[0] && ok(p[0])).map(p => p.filter(ok));
    if (!polys.length) return null;
    return { ...f, geometry: { type: 'MultiPolygon', coordinates: polys } };
  }
  const webgl = () => { try { const c = document.createElement('canvas'); return !!(window.WebGLRenderingContext && (c.getContext('webgl2') || c.getContext('webgl'))); } catch (e) { return false; } };
  const ALT = { 'United States': 'United States of America', 'North Macedonia': 'Macedonia', 'Bosnia and Herzegovina': 'Bosnia and Herz.' };
  // warm scale over the blue planet: sand -> amber -> terracotta, by share of the top value
  const STOPS = [[250, 232, 196], [240, 176, 74], [214, 84, 46]];
  const ramp = (s, al = 0.96) => {
    const k = Math.min(1, Math.max(0, s)) * 2, i = Math.min(1, Math.floor(k)), f = k - i, a = STOPS[i], b = STOPS[i + 1];
    return `rgba(${a.map((x, j) => Math.round(x + (b[j] - x) * f)).join(',')},${al})`;
  };
  const image = src => new Promise((ok, ko) => { const i = new Image(); i.crossOrigin = 'anonymous'; i.onload = () => ok(i); i.onerror = ko; i.src = src; });

  async function mount(el, o) {
    if (!webgl()) throw new Error('nowebgl');
    const feats = await libsOnce(o.base, o.cdn);
    const byId = new Map(), byName = new Map();
    feats.forEach(f => { byId.set(String(f.id), f); byName.set(f.properties.name, f); });
    const small = () => el.clientWidth < 560;
    // a phone gets the 2k Earth (0.45 MB less over its connection): at that size the 4k one is barely sharper
    const sharp = !small() && Math.min(el.clientWidth, el.clientHeight) * (window.devicePixelRatio || 1) > 760;
    const tex = o.base + 'vendor/';
    el.textContent = '';
    const g = new Globe(el, { animateIn: !o.reduced, rendererConfig: { antialias: true, alpha: true } })
      .width(el.clientWidth).height(el.clientHeight)
      .backgroundColor('rgba(0,0,0,0)')
      .globeImageUrl(tex + (sharp ? 'earth-4k.jpg' : 'earth-2k.jpg'))
      .bumpImageUrl(tex + 'earth-bump.jpg')
      .showAtmosphere(true).atmosphereColor('#9fcdf0').atmosphereAltitude(0.16);
    const mat = g.globeMaterial();
    if ('bumpScale' in mat) mat.bumpScale = 5;
    if ('shininess' in mat) mat.shininess = 16;
    if (mat.specular) mat.specular.set('#4d6f86');

    // studio light: a key light that travels with the camera, from the upper left, so the planet keeps its volume from any side
    try {
      const cam = g.camera(), ls = g.lights ? g.lights() : [];
      const amb = ls.find(l => l.isAmbientLight), key = ls.find(l => l.isDirectionalLight);
      if (amb) amb.intensity = 1.95;
      if (key) { key.intensity = 2.35; cam.add(key); key.position.set(-300, 270, 200); g.scene().add(cam); }
    } catch (e) { /* default lighting stays */ }

    let mode = o.mode, metric = o.metric, hover = null, paused = false;
    // sea glint and clouds need three's own classes, which the bundle does not export: take them from the live globe
    let clouds = null; const t0 = performance.now();
    const extras = () => {
      let mesh = null; g.scene().traverse(x => { if (!mesh && x.isMesh && x.material === mat) mesh = x; });
      if (!mesh || !mat.map) return false;
      const Tex = mat.map.constructor, Mesh = mesh.constructor, Geo = mesh.geometry.constructor, Mat = mat.constructor;
      const mk = img => { const t = new Tex(img); t.needsUpdate = true; return t; };
      image(tex + 'earth-water.jpg').then(img => { mat.specularMap = mk(img); mat.needsUpdate = true; }).catch(() => {});
      image(tex + 'clouds.jpg').then(img => {
        const R = g.getGlobeRadius ? g.getGlobeRadius() : 100;
        clouds = new Mesh(new Geo(R * 1.008, 72, 48), new Mat({ color: 0xffffff, alphaMap: mk(img), transparent: true, opacity: 0.82, depthWrite: false, shininess: 0 }));
        clouds.raycast = () => {};
        clouds.visible = mode === 'ci';
        mesh.parent.add(clouds);
        if (!o.reduced) { const tick = () => { requestAnimationFrame(tick); if (!paused && clouds) clouds.rotation.y = (performance.now() - t0) * 0.0000045; }; tick(); }
      }).catch(() => {});
      return true;
    };
    let tries = 0; const wait = setInterval(() => { let done = false; try { done = extras(); } catch (e) { done = true; } if (done || ++tries > 120) clearInterval(wait); }, 160);

    const land = feats.filter(f => String(f.id) !== '010');
    const countries = o.countries.map(c => ({ ...c, feat: byId.get(c.iso) || byName.get(ALT[c.name] || c.name) })).filter(c => c.feat);
    const val = x => metric === 'a' ? x.a : x.n;
    function apply() {
      if (clouds) clouds.visible = mode === 'ci';
      if (mode === 'co') {
        const mx = Math.max(1, ...countries.map(val));
        g.pointsData([]);
        g.polygonsData(countries.map(c => ({ type: 'Feature', geometry: c.feat.geometry, properties: {}, c })))
          .polygonAltitude(p => 0.012 + 0.13 * Math.sqrt(val(p.c) / mx) + (hover === p ? 0.02 : 0))
          .polygonCapColor(p => hover === p ? '#ffffff' : ramp(Math.sqrt(val(p.c) / mx), 0.93))
          .polygonSideColor(() => 'rgba(160,72,40,0.55)')
          .polygonStrokeColor(() => 'rgba(255,255,255,0.75)')
          .polygonLabel(p => o.label('co', p.c))
          .onPolygonHover(p => { hover = p; el.style.cursor = p ? 'pointer' : 'grab'; g.polygonAltitude(g.polygonAltitude()).polygonCapColor(g.polygonCapColor()); })
          .onPolygonClick(p => o.onPick('co', p.c))
          .polygonsTransitionDuration(o.reduced ? 0 : 600);
      } else {
        const mx = Math.max(1, ...o.cities.map(val));
        hover = null;
        // borders as a fine white line over the photograph of the planet
        g.polygonsData(land.map(f => ({ type: 'Feature', geometry: f.geometry, properties: {} })))
          .polygonAltitude(() => 0.004).polygonCapColor(() => 'rgba(0,0,0,0)').polygonSideColor(() => 'rgba(0,0,0,0)')
          .polygonStrokeColor(() => 'rgba(255,255,255,0.3)').polygonLabel(() => '')
          .onPolygonHover(() => {}).onPolygonClick(() => {}).polygonsTransitionDuration(0);
        g.pointsData(o.cities).pointLat('lat').pointLng('lng')
          .pointAltitude(c => 0.014 + 0.32 * Math.sqrt(val(c) / mx))
          .pointRadius(c => 0.16 + 0.46 * Math.sqrt(val(c) / mx))
          .pointColor(c => ramp(Math.sqrt(val(c) / mx)))
          .pointResolution(14)
          .pointLabel(c => o.label('ci', c))
          .onPointHover(c => { el.style.cursor = c ? 'pointer' : 'grab'; })
          .onPointClick(c => o.onPick('ci', c))
          .pointsTransitionDuration(o.reduced ? 0 : 700);
      }
    }
    apply();
    if (!o.reduced && o.recent.length) {
      g.ringsData(o.recent.slice(0, 60)).ringLat('lat').ringLng('lng')
        .ringColor(() => t => `rgba(255,247,226,${Math.max(0, 1 - t)})`)
        .ringMaxRadius(3).ringPropagationSpeed(2).ringRepeatPeriod(1900).ringAltitude(0.016);
    }
    // the trail of the tour
    g.arcsData([]).arcStartLat('a').arcStartLng('b').arcEndLat('c').arcEndLng('d')
      .arcColor(() => ['rgba(255,255,255,0.12)', 'rgba(255,226,170,0.95)', 'rgba(255,255,255,0.98)'])
      .arcAltitudeAutoScale(0.42).arcStroke(0.5).arcsTransitionDuration(0);
    if (!o.reduced) g.arcDashLength(0.45).arcDashGap(0.18).arcDashAnimateTime(2600);
    // the marker of the round on show
    const mk = document.createElement('button'); mk.type = 'button'; mk.className = 'gmk'; mk.style.pointerEvents = 'auto';
    let marked = null;
    mk.addEventListener('click', () => { if (marked && o.onMark) o.onMark(marked); });
    g.htmlElementsData([]).htmlLat('lat').htmlLng('lng').htmlAltitude(0.03).htmlElement(() => mk);

    // keep the sphere at the same share of the frame whatever its shape, and tell the page its size (for the shadow under it)
    const fit = () => {
      const w = el.clientWidth, h = el.clientHeight; if (!w || !h) return 2;
      const fov = (g.camera().fov || 50) * Math.PI / 360;
      const ratio = Math.min(0.9, 0.8 * Math.min(w, h) / h);
      el.parentNode.style.setProperty('--gd', Math.round(ratio * h) + 'px');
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
      wake(600);
      g.width(el.clientWidth).height(el.clientHeight);
      const a = fit(); if (Math.abs(a - alt) > 0.02) { alt = a; const p = g.pointOfView(); g.pointOfView({ lat: p.lat, lng: p.lng, altitude: alt }, 0); }
    }).observe(el);
    new IntersectionObserver(es => es.forEach(e => {
      if (e.isIntersecting && paused) { g.resumeAnimation(); paused = false; wake(600); }
      else if (!e.isIntersecting && !paused) { g.pauseAnimation(); paused = true; }
    })).observe(el);
    // a machine that cannot keep up: first the small luxuries go (double pixels, clouds, pulses); if it still crawls, the globe is only
    // drawn while something moves it. Measured on its own frames, once it has settled and only while it is on screen
    let low = 0, rest = 0;
    const wake = ms => { if (low < 2 || paused) return; g.resumeAnimation(); clearTimeout(rest); rest = setTimeout(() => { if (!paused) g.pauseAnimation(); }, ms); };
    const pace = () => new Promise(ok => { const a = []; let last = 0, sum = 0; const f = now => { if (paused || document.hidden) last = 0; else { if (last) { a.push(now - last); sum += now - last; } last = now; } if (a.length < 24 && (a.length < 5 || sum < 1200)) requestAnimationFrame(f); else ok(a.sort((x, y) => x - y)[a.length >> 1]); }; requestAnimationFrame(f); });
    const lighter = () => {
      low = 1; el.dataset.low = 1;
      try { g.renderer().setPixelRatio(1); const c = g.postProcessingComposer(); if (c && c.setPixelRatio) c.setPixelRatio(1); } catch (e) { /* the resolution stays */ }
      if (clouds) { clouds.parent.remove(clouds); clouds = null; }
      g.ringsData([]); g.arcDashAnimateTime(0).arcDashGap(0);
    };
    if (!o.reduced) setTimeout(async () => {
      if (await pace() < 45) return;
      lighter(); await new Promise(ok => setTimeout(ok, 800));
      if (await pace() < 80) return;
      low = 2; el.dataset.low = 2; ctr.autoRotate = false; wake(300);
      for (const ev of ['pointerdown', 'pointermove']) el.addEventListener(ev, () => wake(1500), { passive: true });
    }, 2000);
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
      set(m, k) { mode = m; metric = k; apply(); wake(1200); },
      relabel(fn) { o.label = fn; apply(); wake(600); },
      fly(x, ms) { ctr.autoRotate = false; wake((ms == null ? 1500 : ms) + 400); mark(x); g.pointOfView({ lat: Math.max(-70, x.lat - 7), lng: x.lng + (small() ? 16 : -5), altitude: alt }, o.reduced ? 0 : ms == null ? 1500 : ms); },
      mark(x) { wake(600); mark(x); },
      spin(on) { ctr.autoRotate = !!on && !o.reduced && low < 2; },
      pause() { g.pauseAnimation(); paused = true; },
      resume() { g.resumeAnimation(); paused = false; wake(600); },
    };
  }
  return { mount, webgl, preload: (base, cdn) => webgl() ? libsOnce(base, cdn).then(() => true, () => false) : Promise.resolve(false) };
})();
