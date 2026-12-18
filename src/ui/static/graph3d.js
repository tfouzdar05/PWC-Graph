/* 3D knowledge-graph explorer: spherical nodes, cylindrical directed edges, force-directed layout (no deps beyond three.js). */
window.Graph3D = (function () {
  const COLORS = { Drug: '#4da3ff', Enzyme: '#ff7a59', Condition: '#35c27d', Policy: '#c78bff', BillingCode: '#ffd24d', DataClass: '#ff5d9e' };
  const AMBER = 0xffb020, BASE_EDGE = 0x7d8fb8;
  let el, scene, camera, renderer, raycaster, tip, data, running = false, built = false;
  let nodes = {}, edges = [], adj = {}, pickables = [], sel = null, qEdges = new Set(), qNodes = new Set(), qSeeds = new Set();
  let theta = 0.7, phi = 1.15, radius = 30, center = new THREE.Vector3(), opts = { labels: true, edgeLabels: false, rotate: true, hops: 2 };
  let onSelect = () => {};

  const key = (h, r, t) => `${h}|${r}|${t}`;

  function layout(ns, es) {
    const P = {}, k = 4.2, N = ns.length;
    ns.forEach((n, i) => { const a = Math.acos(1 - 2 * (i + .5) / N), b = Math.PI * (1 + Math.sqrt(5)) * i; P[n.id] = new THREE.Vector3(8 * Math.sin(a) * Math.cos(b), 8 * Math.cos(a), 8 * Math.sin(a) * Math.sin(b)); });
    for (let it = 0; it < 500; it++) {
      const t = 1 - it / 500, D = {}; ns.forEach(n => D[n.id] = new THREE.Vector3());
      for (let i = 0; i < N; i++) for (let j = i + 1; j < N; j++) {
        const a = ns[i].id, b = ns[j].id, d = P[a].clone().sub(P[b]), L = Math.max(d.length(), .05), f = k * k / L;
        d.multiplyScalar(f / L); D[a].add(d); D[b].sub(d);
      }
      es.forEach(e => { const d = P[e.source].clone().sub(P[e.target]), L = Math.max(d.length(), .05), f = L * L / k; d.multiplyScalar(f / L); D[e.source].sub(d); D[e.target].add(d); });
      ns.forEach(n => { D[n.id].addScaledVector(P[n.id], -0.9); const L = D[n.id].length(); if (L > 0) P[n.id].addScaledVector(D[n.id], Math.min(L, 2.2 * t + .05) / L); });
    }
    return P;
  }

  function label(text, size, color) {
    const c = document.createElement('canvas'); c.width = 512; c.height = 96; const g = c.getContext('2d');
    g.font = `600 ${size}px system-ui,sans-serif`; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.lineWidth = 8; g.strokeStyle = 'rgba(6,10,20,.95)'; g.strokeText(text, 256, 48); g.fillStyle = color || '#e6ebf5'; g.fillText(text, 256, 48);
    const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: false, transparent: true }));
    s.renderOrder = 10; return s;
  }

  function build() {
    if (built) { scene.remove(...scene.children.filter(c => c.userData.graph)); }
    nodes = {}; edges = []; adj = {}; pickables = [];
    const pos = layout(data.nodes, data.edges);
    center.set(0, 0, 0); data.nodes.forEach(n => center.add(pos[n.id])); center.divideScalar(data.nodes.length);
    let maxD = 1; data.nodes.forEach(n => { pos[n.id].sub(center); maxD = Math.max(maxD, pos[n.id].length()); }); center.set(0, 0, 0);
    radius = Math.max(14, maxD * 2.7);
    const root = new THREE.Group(); root.userData.graph = true; scene.add(root);

    data.nodes.forEach(n => {
      const r = Math.min(1.8, .75 + .13 * n.degree), col = new THREE.Color(COLORS[n.type] || '#aaaaaa');
      const mat = new THREE.MeshPhongMaterial({ color: col, shininess: 90, specular: 0x666666, emissive: col.clone().multiplyScalar(.12), transparent: true });
      const m = new THREE.Mesh(new THREE.SphereGeometry(r, 40, 28), mat); m.position.copy(pos[n.id]); m.userData = { kind: 'node', id: n.id, r };
      const lb = label(n.name, 40); lb.scale.set(6.6, 1.24, 1); lb.position.copy(pos[n.id]).add(new THREE.Vector3(0, r + 1.0, 0));
      root.add(m, lb); pickables.push(m); nodes[n.id] = { mesh: m, label: lb, data: n, r, base: col }; adj[n.id] = new Set();
    });

    const up = new THREE.Vector3(0, 1, 0);
    data.edges.forEach(e => {
      const a = nodes[e.source], b = nodes[e.target]; if (!a || !b) return;
      adj[e.source].add(e.target); adj[e.target].add(e.source);
      const dir = b.mesh.position.clone().sub(a.mesh.position), L = dir.length(); dir.normalize();
      const start = a.mesh.position.clone().addScaledVector(dir, a.r), end = b.mesh.position.clone().addScaledVector(dir, -b.r);
      const len = Math.max(start.distanceTo(end), .1), mid = start.clone().add(end).multiplyScalar(.5);
      const mat = new THREE.MeshPhongMaterial({ color: BASE_EDGE, transparent: true, shininess: 40 });
      const cyl = new THREE.Mesh(new THREE.CylinderGeometry(.08, .08, len - .55, 10), mat);
      const q = new THREE.Quaternion().setFromUnitVectors(up, dir);
      cyl.quaternion.copy(q); cyl.position.copy(mid).addScaledVector(dir, -.25);
      const cone = new THREE.Mesh(new THREE.ConeGeometry(.26, .55, 14), mat); cone.quaternion.copy(q); cone.position.copy(end).addScaledVector(dir, -.25);
      const lb = label(e.relation.replace(/_/g, ' ').toLowerCase(), 34, '#b9c6e6'); lb.scale.set(5, .94, 1); lb.position.copy(mid).add(new THREE.Vector3(0, .5, 0));
      cyl.userData = { kind: 'edge', edge: e }; root.add(cyl, cone, lb); pickables.push(cyl);
      edges.push({ cyl, cone, mat, label: lb, e, k: key(e.source, e.relation, e.target) });
    });
    built = true; style();
  }

  function neighbourhood(id, hops) {
    const seen = new Set([id]); let fr = [id];
    for (let h = 0; h < hops; h++) { const nx = []; fr.forEach(x => adj[x].forEach(y => { if (!seen.has(y)) { seen.add(y); nx.push(y); } })); fr = nx; }
    return seen;
  }

  function style() {
    const act = sel ? neighbourhood(sel, opts.hops) : null, hasQ = qNodes.size > 0;
    Object.entries(nodes).forEach(([id, n]) => {
      const on = act ? act.has(id) : (hasQ ? qNodes.has(id) : true), seed = qSeeds.has(id), isSel = id === sel;
      n.mesh.material.opacity = on ? 1 : .13; n.mesh.scale.setScalar(isSel ? 1.3 : seed ? 1.18 : 1);
      n.mesh.material.emissive.copy(isSel ? new THREE.Color(0xffffff).multiplyScalar(.35) : seed ? new THREE.Color(AMBER).multiplyScalar(.22) : n.base.clone().multiplyScalar(.12));
      n.label.visible = opts.labels && (on || isSel); n.label.material.opacity = on ? 1 : .25;
    });
    edges.forEach(x => {
      const inQ = qEdges.has(x.k), on = act ? (act.has(x.e.source) && act.has(x.e.target)) : (hasQ ? inQ : true);
      x.mat.opacity = on ? (inQ ? 1 : .8) : .07; x.mat.color.setHex(inQ ? AMBER : BASE_EDGE);
      x.mat.emissive = new THREE.Color(inQ ? AMBER : 0x000000).multiplyScalar(inQ ? .45 : 0);
      x.label.visible = opts.edgeLabels && on;
    });
  }

  function setCamera() {
    camera.position.set(center.x + radius * Math.sin(phi) * Math.cos(theta), center.y + radius * Math.cos(phi), center.z + radius * Math.sin(phi) * Math.sin(theta));
    camera.lookAt(center);
  }

  function resize() { if (!el) return; const w = el.clientWidth, h = el.clientHeight; if (!w || !h) return; renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); }

  function pick(ev) {
    const r = el.getBoundingClientRect(), m = new THREE.Vector2(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    raycaster.setFromCamera(m, camera);
    const hits = raycaster.intersectObjects(pickables, false); if (!hits.length) return null;
    return hits.find(h => h.object.userData.kind === 'node') || hits[0];
  }

  function frame() {
    if (!running) return; requestAnimationFrame(frame);
    if (opts.rotate && !dragging) theta += .0025; setCamera(); renderer.render(scene, camera);
  }
  let dragging = false;

  function init(container, graph, cb) {
    el = container; data = graph; onSelect = cb || onSelect;
    scene = new THREE.Scene(); camera = new THREE.PerspectiveCamera(48, 1, .1, 400);
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true }); renderer.setPixelRatio(Math.min(devicePixelRatio, 2)); el.appendChild(renderer.domElement);
    scene.add(new THREE.AmbientLight(0xffffff, .55)); const d1 = new THREE.DirectionalLight(0xffffff, .9); d1.position.set(10, 18, 12); scene.add(d1);
    const d2 = new THREE.DirectionalLight(0x6f8fff, .45); d2.position.set(-14, -6, -10); scene.add(d2);
    raycaster = new THREE.Raycaster(); tip = document.getElementById('tip');
    let lx = 0, ly = 0, moved = 0;
    renderer.domElement.addEventListener('pointerdown', e => { dragging = true; moved = 0; lx = e.clientX; ly = e.clientY; renderer.domElement.setPointerCapture(e.pointerId); });
    renderer.domElement.addEventListener('pointermove', e => {
      if (dragging) { moved += Math.abs(e.clientX - lx) + Math.abs(e.clientY - ly); theta -= (e.clientX - lx) * .008; phi = Math.min(3.0, Math.max(.15, phi - (e.clientY - ly) * .008)); lx = e.clientX; ly = e.clientY; tip.classList.add('hidden'); return; }
      const h = pick(e); if (!h) { tip.classList.add('hidden'); renderer.domElement.style.cursor = 'grab'; return; }
      const u = h.object.userData, r = el.getBoundingClientRect(); renderer.domElement.style.cursor = 'pointer';
      tip.innerHTML = u.kind === 'node' ? `<b>${nodes[u.id].data.name}</b> · ${nodes[u.id].data.type}<br><span class="muted">${nodes[u.id].data.docs.join(', ')}</span>`
        : `<b>${nodes[u.edge.source].data.name}</b> —${u.edge.relation}→ <b>${nodes[u.edge.target].data.name}</b><br><span class="muted">${u.edge.provenance.join(', ')}</span>`;
      tip.style.left = (e.clientX - r.left + 14) + 'px'; tip.style.top = (e.clientY - r.top + 14) + 'px'; tip.classList.remove('hidden');
    });
    renderer.domElement.addEventListener('pointerup', e => { dragging = false; if (moved < 5) { const h = pick(e); select(h && h.object.userData.kind === 'node' ? h.object.userData.id : null); } });
    renderer.domElement.addEventListener('wheel', e => { e.preventDefault(); radius = Math.min(90, Math.max(6, radius * (1 + Math.sign(e.deltaY) * .08))); }, { passive: false });
    new ResizeObserver(resize).observe(el); build(); resize();
  }

  function select(id) { sel = id; style(); onSelect(id); }
  function highlightQuery(triples, seeds) {
    qEdges = new Set(triples.map(t => key(t.head, t.relation, t.tail))); qNodes = new Set(seeds || []);
    triples.forEach(t => { qNodes.add(t.head); qNodes.add(t.tail); }); qSeeds = new Set(seeds || []); sel = null; if (built) style();
  }
  function clear() { sel = null; qEdges.clear(); qNodes.clear(); qSeeds.clear(); theta = .7; phi = 1.15; style(); onSelect(null); }
  function setOption(k, v) { opts[k] = v; if (built) style(); }
  function start() { if (!running) { running = true; resize(); frame(); } }
  function stop() { running = false; }
  return { init, start, stop, select, clear, highlightQuery, setOption, colors: COLORS, isReady: () => built };
})();
