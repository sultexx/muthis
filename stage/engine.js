// A four-stroke engine cut in half, built from code with three.js: no model file, no textures from outside.
// Every part is a named group, so it can arrive one at a time, be tapped, pulled apart, or saved as a GLB.
// Units: 1 = bore radius. The crank turns round z; the cut is the plane z = 0; moving parts stay whole.

export const CRANK = 0.85, ROD = 3.16, MM = 40; // 1 unit is 40 mm: an 80 mm bore, a 68 mm stroke
const HALF = [Math.PI / 2, Math.PI]; // the half of a turned part behind the cut (phi 0 looks at the viewer)

export function buildEngine(T, {cornerSteps=4}={}) {
  let throwR = CRANK;
  const V2 = (x, y) => new T.Vector2(x, y);
  const metal = (color, roughness, more = {}) => new T.MeshPhysicalMaterial({ color, metalness: 1, roughness, side: T.DoubleSide, ...more });
  const grain = noise(T, 6), fine = noise(T, 1.6), rings = turned(T), hatch = honed(T);
  const M = {
    cast: metal(0xbcc4ce, 0.62, { metalness: 0.92, roughnessMap: grain, bumpMap: grain, bumpScale: 0.9 }),
    alu: metal(0xe3e8ee, 0.4, { roughnessMap: rings, bumpMap: rings, bumpScale: 0.35 }),
    steel: metal(0xcfd6df, 0.15),
    turned: metal(0xd3d9e1, 0.55, { roughnessMap: rings, bumpMap: rings, bumpScale: 0.16 }),
    liner: metal(0xb9c1cb, 0.5, { roughnessMap: hatch, bumpMap: hatch, bumpScale: 0.35 }),
    dark: metal(0x39414c, 0.32),
    forged: metal(0xb9c2ce, 0.5, { roughnessMap: fine, bumpMap: fine, bumpScale: 0.28 }),
    brass: metal(0xe0aa45, 0.2),
    copper: metal(0xc06a3a, 0.27),
    paint: new T.MeshPhysicalMaterial({ color: 0x0b7f7b, metalness: 0.25, roughness: 0.34, clearcoat: 1, clearcoatRoughness: 0.1, side: T.DoubleSide }),
    cut: new T.MeshPhysicalMaterial({ color: 0xfffffe, metalness: 0, roughness: 0.62, clearcoat: 0.35, clearcoatRoughness: 0.5, envMapIntensity: 0.55, map: hatching(T), side: T.DoubleSide }),
    white: new T.MeshPhysicalMaterial({ color: 0xf6f3ec, metalness: 0, roughness: 0.22, clearcoat: 1, side: T.DoubleSide }),
    stone: new T.MeshPhysicalMaterial({ color: 0xf1e6d6, metalness: 0, roughness: 0.42, clearcoat: 0.6, clearcoatRoughness: 0.3 }),
    inPort: new T.MeshPhysicalMaterial({ color: 0x2f9fd0, metalness: 0.3, roughness: 0.4, side: T.DoubleSide }),
    outPort: new T.MeshPhysicalMaterial({ color: 0x5b4a45, metalness: 0.5, roughness: 0.5, side: T.DoubleSide }),
    oil: new T.MeshPhysicalMaterial({ color: 0xd08a1e, metalness: 0, roughness: 0.06, clearcoat: 1, transparent: true, opacity: 0.86, side: T.DoubleSide }),
  };
  for (const k in M) M[k].name = k;

  // --- shapes ---
  // A closed outline with its corners rounded; radius may be given per corner as [x, y, r].
  const soften = (points, r = 0.03, steps = cornerSteps) => {
    const out = [], n = points.length;
    for (let i = 0; i < n; i++) {
      const [px, py] = points[(i + n - 1) % n], [x, y, own] = points[i], [qx, qy] = points[(i + 1) % n];
      const a = Math.hypot(px - x, py - y), b = Math.hypot(qx - x, qy - y), k = Math.min(own ?? r, a * 0.45, b * 0.45);
      if (k < 0.004 || x < 1e-6) { out.push(V2(x, y)); continue; }
      const s = V2(x + (px - x) / a * k, y + (py - y) / a * k), e = V2(x + (qx - x) / b * k, y + (qy - y) / b * k);
      for (let j = 0; j <= steps; j++) {
        const t = j / steps, u = 1 - t;
        out.push(V2(u * u * s.x + 2 * u * t * x + t * t * e.x, u * u * s.y + 2 * u * t * y + t * t * e.y));
      }
    }
    return out;
  };
  const mesh = (g, m) => { const o = new T.Mesh(g, m); o.castShadow = o.receiveShadow = true; return o; };
  const lathe = (outline, m, r) => { const p = soften(outline, r); p.push(p[0].clone()); return mesh(new T.LatheGeometry(p, 72), m); };
  // Half of a turned part, with the two halves of its section in the cut colour. `holes` are openings in the section.
  const halfLathe = (outline, m, r, holes = []) => {
    const g = new T.Group(), p = soften(outline, r), loop = p.concat(p[0].clone());
    g.add(mesh(new T.LatheGeometry(loop, 56, ...HALF), m));
    for (const side of [1, -1]) {
      const shape = new T.Shape(p.map(v => V2(v.x * side, v.y)));
      for (const h of holes) if (Math.sign(h[0].x) === side) shape.holes.push(new T.Path(h));
      const face = mesh(new T.ShapeGeometry(shape), M.cut);
      face.position.z = 0.002;
      g.add(face);
    }
    return g;
  };
  const extrude = (outline, depth, m, { holes = [], bevel = 0.025, round = 0.05, z = 0 } = {}) => {
    const shape = new T.Shape(round ? soften(outline, round) : outline.map(([x, y]) => V2(x, y)));
    for (const h of holes) shape.holes.push(h);
    const g = new T.ExtrudeGeometry(shape, { depth: depth - 2 * bevel, bevelEnabled: bevel > 0, bevelSize: bevel, bevelThickness: bevel, bevelOffset: -bevel, bevelSegments: 3, curveSegments: 40 });
    const o = mesh(g, m);
    o.position.z = z + bevel;
    return o;
  };
  const circlePath = (x, y, r) => { const p = new T.Path(); p.absarc(x, y, r, 0, Math.PI * 2, true); return p; };
  const arc = (cx, cy, r, from, to, n = 40) => Array.from({ length: n + 1 }, (_, i) => { const a = from + (to - from) * i / n; return [cx + Math.cos(a) * r, cy + Math.sin(a) * r]; });
  const rodZ = (r, z0, z1, m) => { const o = mesh(new T.CylinderGeometry(r, r, z1 - z0, 40), m); o.rotation.x = Math.PI / 2; o.position.z = (z0 + z1) / 2; return o; };
  const gear = (r, teeth, depth, m, hole = 0.12, tall = 0.09) => {
    const pts = [];
    for (let i = 0; i < teeth; i++) for (const [f, k] of [[0, 0], [0.22, 1], [0.5, 1], [0.72, 0]]) {
      const a = (i + f) / teeth * Math.PI * 2, q = r + k * tall; pts.push([Math.cos(a) * q, Math.sin(a) * q]);
    }
    return extrude(pts, depth, m, { round: 0, bevel: 0.015, holes: [circlePath(0, 0, hole)] });
  };

  const tinted = new Map(), smooth = (a, b, v) => { const t = Math.min(1, Math.max(0, (v - a) / (b - a))); return t * t * (3 - 2 * t); };
  const shade = (o, f) => { o.traverse(m => {
    if (!m.isMesh || m.material === M.cut || Array.isArray(m.material)) return;
    const p = m.geometry.attributes.position, c = new Float32Array(p.count * 3);
    for (let i = 0; i < p.count; i++) { const v = f(p.getX(i), p.getY(i), p.getZ(i)); c[i * 3] = c[i * 3 + 1] = c[i * 3 + 2] = v; }
    m.geometry.setAttribute('color', new T.BufferAttribute(c, 3));
    if (!tinted.has(m.material)) { const q = m.material.clone(); q.vertexColors = true; q.name = m.material.name + '_shaded'; tinted.set(m.material, q); }
    m.material = tinted.get(m.material);
  }); return o; };
  const root = new T.Group(); root.name = 'engine';
  const parts = {};
  const part = (key, ar, note, explode, from, children) => {
    const g = new T.Group();
    g.name = key; children.forEach(c => g.add(c)); root.add(g);
    parts[key] = Object.assign(g, { userData: { key } });
    g.info = { ar, note, explode: new T.Vector3(...explode), from: new T.Vector3(...from) };
    return g;
  };

  // --- stand ---
  part('stand', 'القاعدة', 'تثبّت المحرك.', [0, -1.6, 0], [0, -1.4, 0], [
    plain(lathe([[0, -2.62], [2.62, -2.62, 0.05], [2.7, -2.5, 0.05], [2.7, -2.36, 0.08], [2.52, -2.28, 0.05], [0, -2.28]], M.stone)),
    lathe([[2.5, -2.3], [2.6, -2.3], [2.6, -2.22], [2.5, -2.22]], M.brass, 0.02), nameplate(T, extrude, metal, M),
  ]);

  // --- crankcase: the half behind the cut ---
  const deck = 1.72, ro = 1.95, ri = 1.7, open = Math.sqrt(ri * ri - 1);
  const ring = [[-1, deck], [-1.5, deck], [-1.5, 1.5], ...arc(0, 0, ro, Math.PI - 0.54, Math.PI * 2 + 0.54, 60), [1.5, 1.5], [1.5, deck], [1, deck], [1, open],
    ...arc(0, 0, ri, Math.atan2(open, 1), Math.atan2(open, -1) - Math.PI * 2, 60), [-1, open]];
  const caseRing = extrude(ring, 0.95, [M.cut, M.paint], { round: 0, bevel: 0.02, z: -0.95 });
  const wall = extrude([[-1.5, deck], [-1.5, 1.5], ...arc(0, 0, ro, Math.PI - 0.54, Math.PI * 2 + 0.54, 60), [1.5, 1.5], [1.5, deck]], 0.14, M.paint, { round: 0, bevel: 0.02, z: -1.08, holes: [circlePath(0, 0, 0.36)] });
  const foot = x => extrude([[x - 0.5, -2.3], [x + 0.5, -2.3], [x + 0.36, -1.5], [x - 0.36, -1.5]], 0.75, M.paint, { z: -0.95, round: 0.08 });
  const bolts = [[-1.32, 1.6], [1.32, 1.6], [-1.83, 0], [1.83, 0], [0, -1.83], [-1.29, -1.29], [1.29, -1.29]].map(([x, y]) => { const b = new T.Group(), w = rodZ(0.105, -0.005, 0.02, M.steel), h = mesh(new T.CylinderGeometry(0.074, 0.08, 0.07, 6), M.brass); h.rotation.x = Math.PI / 2; h.position.z = 0.05; b.add(w, h); b.position.set(x, y, 0); return b; });
  const level = -1.44, wet = Math.acos(-level / (ri - 0.004)), oil = extrude(arc(0, 0, ri - 0.004, -Math.PI / 2 - wet, -Math.PI / 2 + wet, 30), 0.93, M.oil, { round: 0, bevel: 0, z: -0.945 });
  part('case', 'علبة المرفق', 'البيت اللي يدور داخله عمود الكرنك، وتحته الزيت.', [0, -1.0, 0], [0, 0, -4], [caseRing, oil, shade(wall, (x, y) => 0.42 + 0.5 * (1 - smooth(0.2, 1.75, Math.hypot(x, y)))), foot(-0.95), foot(0.95), rodRing(T, mesh, M.brass, 0.42, 0.3, -1.12, -0.86), ...bolts]);

  // --- crankshaft ---
  const web = z => extrude([...arc(0, throwR, 0.43, 0.12, Math.PI - 0.12, 24), ...arc(0, 0, 1.3, Math.PI + 0.42, Math.PI * 2 - 0.42, 36)], 0.2, M.forged, { z, round: 0, bevel: 0.045, holes: [circlePath(0, -0.86, 0.17), circlePath(-0.55, -0.68, 0.13), circlePath(0.55, -0.68, 0.13)] });
  const webs = [web(0.32), web(-0.52)];
  const boss = lathe([[0.3, 0], [0.52, 0, 0.02], [0.47, 0.07, 0.03], [0.3, 0.07]], M.turned); boss.rotation.x = Math.PI / 2; boss.position.z = 0.5;
  const pinCap = lathe([[0, 0], [0.265, 0], [0.25, 0.045, 0.02], [0, 0.05]], M.turned); pinCap.rotation.x = Math.PI / 2; pinCap.position.set(0, throwR, 0.5);
  const pin = rodZ(0.265, -0.34, 0.34, M.steel); pin.position.y = throwR;
  const crankGear = gear(0.34, 16, 0.2, M.dark, 0.1, 0.06); crankGear.position.z = -1.98;
  const wheel = gear(1.5, 72, 0.24, M.forged, 0.3, 0.07); wheel.position.z = -1.44;
  const face = (z, a, b, m) => { const d = lathe([[a, -0.02], [b, -0.02], [b, 0.03], [a, 0.03]], m, 0.01); d.rotation.x = Math.PI / 2; d.position.z = z; return d; };
  const dish = new T.Group(); dish.add(face(-1.19, 0.3, 1.36, M.turned), face(-1.45, 0.24, 1.36, M.turned));
  part('crank', 'عمود الكرنك', 'يحوّل الطلوع والنزول إلى دوران.', [0, -0.75, 2.1], [0, 0, 4.5], [
    ...webs, boss, pinCap, pin, rodZ(0.3, 0.5, 0.92, M.steel), rodZ(0.16, 0.9, 1.16, M.dark), rodZ(0.3, -1.6, -0.5, M.steel), rodZ(0.16, -2.08, -1.55, M.dark), crankGear, wheel, dish]);

  // --- connecting rod: origin at the big end, small end at y = ROD ---
  const outline = [...arc(0, 0, 0.5, Math.PI - 0.85, Math.PI * 2 + 0.85, 36), [0.2, 0.72], [0.15, ROD - 0.5], ...arc(0, ROD, 0.34, -0.9, Math.PI + 0.9, 28), [-0.15, ROD - 0.5], [-0.2, 0.72]];
  const pocket = new T.Path([V2(0.1, 0.78), V2(0.075, ROD - 0.5), V2(-0.075, ROD - 0.5), V2(-0.1, 0.78)].reverse());
  const holes = () => [circlePath(0, 0, 0.27), circlePath(0, ROD, 0.175)];
  part('rod', 'ذراع التوصيل', 'يربط المكبس بالكرنك وينقل القوة.', [0, 0.15, 2.1], [0, 0, 4], [
    extrude(outline, 0.34, M.forged, { z: -0.17, round: 0, bevel: 0.03, holes: [...holes(), pocket] }),
    extrude(outline, 0.13, M.forged, { z: -0.065, round: 0, bevel: 0.01, holes: holes() }),
    rodRing(T, mesh, M.brass, 0.3, 0.265, -0.185, 0.185), at(rodRing(T, mesh, M.brass, 0.205, 0.172, -0.18, 0.18), 0, ROD),
  ]);

  // --- piston: origin at its pin ---
  const ringAt = y => lathe([[0.9, y], [0.987, y], [0.987, y + 0.055], [0.9, y + 0.055]], M.dark, 0.012);
  part('piston', 'المكبس', 'الاحتراق يدفعه لتحت، وهو يدفع الذراع.', [0, 1.0, 2.1], [0, 3.2, 1.5], [
    lathe([[0, 0.34], [0.3, 0.34, 0.1], [0.82, 0.2, 0.1], [0.84, -0.5], [0.965, -0.5], [0.97, 0.06], [0.9, 0.065], [0.9, 0.135], [0.97, 0.14], [0.97, 0.205], [0.9, 0.21], [0.9, 0.28], [0.97, 0.285], [0.97, 0.35], [0.9, 0.355], [0.9, 0.425], [0.97, 0.43], [0.965, 0.55, 0.03], [0.74, 0.56, 0.06], [0.52, 0.47, 0.1], [0, 0.45]], M.alu, 0.012),
    ringAt(0.072), ringAt(0.217), ringAt(0.362), rodZ(0.17, -0.8, 0.8, M.steel),
  ]);

  // --- cylinder ---
  const barrel = [[1, deck], [1.5, deck], [1.5, deck + 0.17], [1.2, deck + 0.17, 0.05]];
  for (let i = 0; i < 7; i++) { const y = 2.12 + i * 0.335; barrel.push([1.2, y, 0.05], [1.76, y + 0.015, 0.04], [1.76, y + 0.1, 0.04], [1.2, y + 0.125, 0.05]); }
  barrel.push([1.2, 4.42, 0.05], [1.5, 4.42], [1.5, 4.6], [1, 4.6]);
  part('cylinder', 'الأسطوانة', 'المكبس يتحرك داخلها، والزعانف تبرّدها.', [0, 1.35, 0], [0, 4.2, 0], [
    shade(halfLathe(barrel, M.cast, 0.02), (x, y, z) => { const r = Math.hypot(x, z); return r > 1.18 ? 0.3 + 0.7 * smooth(1.2, 1.72, r) : 0.8; }),
    shade(halfLathe([[0.985, deck], [1.03, deck], [1.03, 4.6], [0.985, 4.6]], M.liner, 0.004), (x, y, z) => 0.55 + 0.45 * smooth(-1, 0, z)),
    halfLathe([[1.0, 4.585], [1.53, 4.585], [1.53, 4.615], [1.0, 4.615]], M.dark, 0.004)]);

  // --- head, with its two ports open in the section ---
  const roof = 4.72, top = 5.5, side = s => new T.CatmullRomCurve3([[0.46, roof + 0.03], [0.5, 4.98], [0.74, 5.15], [1.12, 5.2], [1.455, 5.2]].map(([x, y]) => new T.Vector3(x * s, y, 0)));
  const portWidth = 0.215;
  const band = curve => { // the port's outline in the section
    const a = [], b = [], n = 24;
    for (let i = 0; i <= n; i++) { const p = curve.getPoint(i / n), t = curve.getTangent(i / n); a.push(V2(p.x - t.y * portWidth, p.y + t.x * portWidth)); b.push(V2(p.x + t.y * portWidth, p.y - t.x * portWidth)); }
    return a.concat(b.reverse());
  };
  const groove = (curve, m) => { // the back half of the port's wall
    const pos = [], idx = [], n = 28, k = 14;
    for (let i = 0; i <= n; i++) { const p = curve.getPoint(i / n), t = curve.getTangent(i / n); for (let j = 0; j <= k; j++) { const a = Math.PI + Math.PI * j / k, c = Math.cos(a) * portWidth; pos.push(p.x - t.y * c, p.y + t.x * c, Math.sin(a) * portWidth); } }
    for (let i = 0; i < n; i++) for (let j = 0; j < k; j++) { const a = i * (k + 1) + j, b = a + k + 1; idx.push(a, b, a + 1, b, b + 1, a + 1); }
    const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals();
    return mesh(g, m);
  };
  const intakeCurve = side(-1), exhaustCurve = side(1);
  const headOutline = [[0, roof], [0.8, roof, 0.08], [1, 4.6, 0.03], [1.5, 4.6], [1.5, 4.78], [1.5, 4.84], [1.76, 4.855, 0.04], [1.76, 4.94, 0.04], [1.5, 4.965], [1.5, 5.4, 0.08], [1.36, top, 0.06], [0, top]];
  part('head', 'رأس المحرك', 'يقفل الأسطوانة، وفيه مدخل الهواء ومخرج العادم.', [0, 2.75, 0], [0, 4.6, 0], [
    shade(halfLathe(headOutline, M.cast, 0.02, [band(intakeCurve), band(exhaustCurve)]), (x, y, z) => { const r = Math.hypot(x, z); return r > 1.45 && y > 4.75 && y < 5.0 ? 0.35 + 0.65 * smooth(1.5, 1.74, r) : 1; }), groove(intakeCurve, M.inPort), groove(exhaustCurve, M.outPort),
    ...[-1, 1].flatMap(q => [
      at(lathe([[0.078, 5.36], [0.13, 5.36], [0.13, top + 0.02], [0.16, top + 0.02], [0.16, top + 0.05], [0.078, top + 0.05]], M.brass, 0.008), q * 0.46, 0),
      ...[-0.42, -1.22].map(z => { const n = new T.Group(), w = lathe([[0, 0], [0.19, 0], [0.19, 0.03], [0, 0.03]], M.steel, 0.008), h = mesh(new T.CylinderGeometry(0.135, 0.135, 0.15, 6), M.dark), b = mesh(new T.CylinderGeometry(0.066, 0.066, 0.1, 20), M.steel); h.position.y = 0.105; b.position.y = 0.21; n.add(w, h, b); n.position.set(q * (z < -1 ? 0.62 : 1.16), top, z); return n; })])]);

  // --- pipes ---
  const pipe = (s, m, pts, key, ar, note) => {
    const curve = new T.CatmullRomCurve3(pts.map(([x, y, z]) => new T.Vector3(x * s, y, z)));
    const flange = mesh(new T.CylinderGeometry(0.36, 0.36, 0.1, 40), m); flange.rotation.z = Math.PI / 2; flange.position.set(1.55 * s, 5.2, 0);
    const lip = mesh(new T.TorusGeometry(0.27, 0.045, 14, 40), m), end = curve.getPoint(1), dir = curve.getTangent(1); lip.position.copy(end); lip.lookAt(end.clone().add(dir));
    const tube = mesh(new T.TubeGeometry(curve, 64, 0.27, 32), m);
    if (s > 0) { // blue, straw, copper: hottest by the flange
      const p = tube.geometry.attributes.position, c = new Float32Array(p.count * 3), q = new T.Color(), stops = [[0, 0x5d6fb0], [0.12, 0x8a5f9a], [0.24, 0xd9a05a], [0.42, 0xffffff], [1, 0xffffff]].map(([t, h]) => [t, new T.Color(h)]);
      for (let i = 0; i < p.count; i++) { const t = Math.floor(i / 33) / 64; let j = 0; while (j < stops.length - 2 && t > stops[j + 1][0]) j++; q.copy(stops[j][1]).lerp(stops[j + 1][1], (t - stops[j][0]) / (stops[j + 1][0] - stops[j][0])); q.toArray(c, i * 3); }
      tube.geometry.setAttribute('color', new T.BufferAttribute(c, 3)); tube.material = m.clone(); tube.material.vertexColors = true; tube.material.name = 'copper_tint';
    }
    return part(key, ar, note, [s * 1.1, 2.75, 0], [s * 3.4, 0.6, 0], [tube, flange, lip]);
  };
  pipe(-1, M.paint, [[1.52, 5.2, 0], [1.95, 5.22, 0], [2.3, 5.45, 0], [2.42, 5.95, 0], [2.42, 6.35, 0]], 'intake', 'مدخل الهواء', 'منه يدخل الهواء والوقود.');
  pipe(1, M.copper, [[1.52, 5.2, 0], [1.95, 5.18, 0], [2.3, 4.95, 0], [2.42, 4.45, 0], [2.42, 3.7, 0]], 'exhaust', 'ماسورة العادم', 'منها يطلع الدخان بعد الاحتراق.');

  // --- valves, springs, cams ---
  const valveX = 0.46, camY = 6.92, moving = {};
  const valve = (s, m, key, ar, note) => {
    const stem = lathe([[0, roof - 0.07], [0.33, roof - 0.07, 0.02], [0.37, roof - 0.01, 0.02], [0.3, roof + 0.05, 0.05], [0.085, roof + 0.3, 0.12], [0.07, roof + 0.5], [0.07, 6.36], [0, 6.36]], M.steel, 0.01);
    const cap = lathe([[0, 6.34], [0.26, 6.34], [0.27, 6.6], [0, 6.62]], m, 0.04);
    const body = new T.Group(); body.add(stem, cap); body.name = key + '_stem';
    class Coil extends T.Curve { getPoint(t, p = new T.Vector3()) { const a = t * Math.PI * 2 * 5.5; return p.set(Math.cos(a) * 0.19, t * 0.8, Math.sin(a) * 0.19); } }
    const spring = mesh(new T.TubeGeometry(new Coil(), 180, 0.034, 10), M.brass); spring.position.y = top + 0.03; spring.name = key + '_spring';
    const g = part(key, ar, note, [s * 0.35, 3.75, 0], [s * 0.6, 3.4, 0], [body, spring]);
    g.position.x = g.info.home = s * valveX;
    moving[key] = { body, spring };
    return g;
  };
  valve(-1, M.dark, 'valveIn', 'صمام الدخول', 'يفتح في السحب ويدخّل الخليط.');
  valve(1, M.copper, 'valveOut', 'صمام العادم', 'يفتح في الأخير ويطلّع الدخان.');
  const lobe = Array.from({ length: 96 }, (_, i) => { const a = i / 96 * Math.PI * 2; let d = Math.atan2(Math.sin(a - Math.PI / 2), Math.cos(a - Math.PI / 2)); const r = 0.3 + (Math.abs(d) < Math.PI / 4 ? 0.26 * Math.cos(2 * d) ** 2 : 0); return [Math.cos(a) * r, Math.sin(a) * r]; });
  const cam = (s, key) => {
    const spin = new T.Group(); spin.name = key + '_spin';
    const mate = gear(0.425, 24, 0.18, M.brass, 0.1, 0.075); mate.position.z = -1.12; if (s > 0) mate.rotation.z = -0.0576;
    spin.add(extrude(lobe, 0.36, M.steel, { z: -0.18, round: 0, bevel: 0.02 }), rodZ(0.15, s < 0 ? -2.06 : -1.16, 0.42, M.forged), mate);
    if (s < 0) { const sprocket = gear(0.64, 32, 0.2, M.dark, 0.12, 0.06); sprocket.position.z = -1.98; spin.add(sprocket); }
    const g = part(key, 'الكامة', 'تلف بنص سرعة الكرنك وتفتح الصمام في وقته.', [s * 0.55, 4.7, 0], [0, 3.2, 0], [spin]);
    g.position.set(s * valveX, camY, 0); g.info.home = s * valveX; g.info.homeY = camY;
    moving[key] = spin;
    return g;
  };
  cam(-1, 'camIn'); cam(1, 'camOut');

  // --- spark plug ---
  const hex = extrude(arc(0, 0, 0.27, 0, Math.PI * 2 * 5 / 6, 5), 0.24, M.brass, { round: 0, bevel: 0.03 }); hex.rotation.x = -Math.PI / 2; hex.position.y = top + 0.06;
  const hook = mesh(new T.TubeGeometry(new T.CatmullRomCurve3([[0.11, roof, 0], [0.11, roof - 0.12, 0], [0.06, roof - 0.17, 0], [-0.02, roof - 0.175, 0]].map(p => new T.Vector3(...p))), 16, 0.024, 8), M.dark);
  part('plug', 'شمعة الاحتراق', 'تطلّع شرارة تولّع الخليط.', [0, 5.6, 0], [0, 3.4, 0], [
    lathe([[0, roof - 0.02], ...Array.from({ length: 15 }, (_, i) => [[0.135, roof - 0.02 + i * 0.05, 0.004], [0.165, roof + 0.005 + i * 0.05, 0.004]]).flat(), [0.17, top + 0.03], [0, top + 0.03]], M.steel), hex,
    lathe([[0, top + 0.25], [0.17, top + 0.25], [0.165, top + 0.5], [0.13, top + 0.56], [0.14, top + 0.62], [0.12, top + 0.68], [0.13, top + 0.74], [0.1, top + 0.95], [0, top + 0.95]], M.white, 0.02),
    lathe([[0, top + 0.94], [0.065, top + 0.94], [0.065, top + 1.1], [0, top + 1.1]], M.brass, 0.02),
    lathe([[0, roof - 0.11], [0.035, roof - 0.11], [0.035, roof], [0, roof]], M.dark, 0.008), hook]);

  // --- timing belt: round the crank gear and the intake cam's gear, twice its size (2 turns : 1) ---
  const hull = convexHull([...arc(0, 0, 0.42, 0, Math.PI * 2, 48), ...arc(-valveX, camY, 0.72, 0, Math.PI * 2, 48)]);
  const beltMap = stripes(T);
  const belt = mesh(band3(T, hull, 0.055, 0.17, -1.965), new T.MeshPhysicalMaterial({ map: beltMap, color: 0xffffff, metalness: 0, roughness: 0.75, side: T.DoubleSide }));
  part('belt', 'سير التوقيت', 'يربط الكرنك بالكامات عشان كل شي يفتح في وقته.', [0, 1.9, -2.2], [0, 0, -4], [belt]);

  // --- gas in the chamber, and the flash (left out of the GLB) ---
  const gas = new T.Mesh(new T.CylinderGeometry(0.965, 0.965, 1, 48), new T.MeshBasicMaterial({ color: 0x46b6ff, transparent: true, opacity: 0.25, depthWrite: false }));
  gas.name = 'gas'; gas.renderOrder = 3; root.add(gas);
  const flash = new T.PointLight(0xff8a2a, 0, 7, 1.6); flash.position.set(0, 4.45, 0.35); root.add(flash);
  const soft = glowMap(T), glow = new T.Group(); glow.renderOrder = 4; root.add(glow);
  const blob = (over) => { const q = new T.Sprite(new T.SpriteMaterial({ map: soft, transparent: true, depthWrite: false, depthTest: !over, blending: T.AdditiveBlending, opacity: 0 })); q.renderOrder = 4; glow.add(q); return q; };
  const core = blob(true), flames = Array.from({ length: 18 }, (_, i) => ({ q: blob(false), u: ((i * 0.618 + 0.21) % 1) * 2 - 1, v: (i * 0.381 + 0.1) % 1, z: 0.12 + 0.4 * ((i * 0.27) % 1), s: 0.75 + 0.6 * ((i * 0.47) % 1) }));
  const YOUNG = new T.Color(0xffe9b0), FIRE = new T.Color(0xff7a1c), EMBER = new T.Color(0x9c1f08);
  const burn = (t, crown, on) => { // t: 0..1 through the power stroke
    const spread = 1 - Math.exp(-t * 10), life = on ? Math.exp(-t * 3.4) : 0, tall = 4.66 - crown;
    core.position.set(0, 4.5, 0.4); core.scale.setScalar(0.7 + 2.6 * spread); core.material.opacity = 0.95 * (on ? Math.exp(-t * 9) : 0); core.material.color.copy(YOUNG);
    for (const f of flames) { f.q.position.set(f.u * 0.78 * spread, 4.6 - f.v * tall * spread, f.z); f.q.scale.setScalar((0.35 + 0.95 * spread) * f.s); f.q.material.opacity = 0.62 * life; const c = f.q.material.color; t < 0.16 ? c.copy(YOUNG).lerp(FIRE, t / 0.16) : c.copy(FIRE).lerp(EMBER, Math.min(1, (t - 0.16) / 0.5)); }
  };

  // --- what flows: fresh charge in, smoke out (left out of the GLB) ---
  const inPath = new T.CatmullRomCurve3([[-2.42, 6.6], [-2.42, 5.95], [-2.3, 5.45], [-1.95, 5.22], [-1.45, 5.2], [-1.0, 5.19], [-0.62, 5.0], [-0.72, 4.62], [-0.5, 4.2], [-0.15, 3.7]].map(([x, y]) => new T.Vector3(x, y, 0.05)));
  const outPath = new T.CatmullRomCurve3([[0.1, 3.6], [0.45, 4.2], [0.74, 4.62], [0.62, 5.0], [1.0, 5.19], [1.45, 5.2], [1.95, 5.18], [2.3, 4.95], [2.42, 4.45], [2.42, 3.4]].map(([x, y]) => new T.Vector3(x, y, 0.05)));
  const flow = (color, size) => { const m = new T.InstancedMesh(new T.SphereGeometry(size, 10, 8), new T.MeshBasicMaterial({ color, transparent: true, opacity: 0.9 }), 26); m.frustumCulled = false; m.renderOrder = 5; root.add(m); return m; };
  const inFlow = flow(0x7fd4ff, 0.05), outFlow = flow(0xcfc6be, 0.06), dot = new T.Matrix4(), at0 = new T.Vector3();
  const drift = (m, path, t, on) => { m.visible = on; if (!on) return; for (let i = 0; i < 26; i++) { const u = (i / 26 + t * 0.85 + (i * 0.37 % 1) * 0.03) % 1; path.getPoint(u, at0); const k = Math.sin(u * Math.PI) ** 0.4, w = i * 2.4; dot.makeScale(k, k, k); dot.setPosition(at0.x + Math.cos(w) * 0.09, at0.y + Math.sin(w) * 0.09, at0.z + Math.sin(w * 1.7) * 0.08); m.setMatrixAt(i, dot); } m.instanceMatrix.needsUpdate = true; };

  // --- motion: phi is the crank's angle over one whole cycle, 0..4π (four strokes) ---
  const COLD = new T.Color(0x46b6ff), TIGHT = new T.Color(0xb06bff), HOT = new T.Color(0xff6a1a), SMOKE = new T.Color(0x9aa0a8);
  const lift = (phi, start) => { const d = (phi - start) / Math.PI; return d > 0 && d < 1 ? 0.26 * Math.sin(d * Math.PI) ** 2 : 0; };
  const pinY = phi => throwR * Math.cos(phi) + Math.sqrt(ROD * ROD - (throwR * Math.sin(phi)) ** 2);
  function pose(phi, e = 0) {
    phi = ((phi % (4 * Math.PI)) + 4 * Math.PI) % (4 * Math.PI);
    const y = pinY(phi), X = parts, off = k => X[k].info.explode;
    X.crank.rotation.z = -phi;
    X.rod.position.set(throwR * Math.sin(phi), throwR * Math.cos(phi), 0); X.rod.rotation.z = Math.atan2(throwR * Math.sin(phi), y - throwR * Math.cos(phi));
    X.piston.position.set(0, y, 0);
    const a = lift(phi, 0), b = lift(phi, 3 * Math.PI);
    moving.valveIn.body.position.y = -a; moving.valveIn.spring.scale.y = 1 - a / 0.8;
    moving.valveOut.body.position.y = -b; moving.valveOut.spring.scale.y = 1 - b / 0.8;
    // The lobe's nose is drawn up (+y); it must point down when its valve is fully open.
    moving.camIn.rotation.z = Math.PI - (phi - Math.PI / 2) / 2; moving.camOut.rotation.z = Math.PI + (phi - 3.5 * Math.PI) / 2;
    beltMap.offset.x = phi * 0.42 / belt.geometry.userData.length * belt.geometry.userData.repeat;
    const stroke = Math.floor(phi / Math.PI), t = phi / Math.PI - stroke, crown = y + 0.5, h = Math.max(0.06, 4.7 - crown);
    gas.scale.y = h; gas.position.y = crown + h / 2;
    const c = gas.material.color;
    if (stroke === 0) c.copy(COLD); else if (stroke === 1) c.copy(COLD).lerp(TIGHT, t); else if (stroke === 2) c.copy(HOT).lerp(SMOKE, t * 0.7); else c.copy(SMOKE);
    const boom = stroke === 2 ? Math.exp(-t * 5.5) : stroke === 1 && t > 0.965 ? (t - 0.965) / 0.035 : 0;
    gas.material.opacity = (stroke === 3 ? 0.22 : 0.24 + (stroke === 1 ? 0.16 * t : 0) + 0.45 * boom) * (1 - Math.min(1, e * 4));
    flash.intensity = 60 * boom * (1 - Math.min(1, e * 4)); burn(stroke === 2 ? t : 0, crown, (stroke === 2 || boom > 0) && e < 0.02);
    gas.visible = glow.visible = e < 0.25 && !!root.userData.running;
    const live = e < 0.02 && !!root.userData.running;
    drift(inFlow, inPath, t, live && stroke === 0); drift(outFlow, outPath, t, live && stroke === 3);
    if (e) for (const k in X) X[k].position.addScaledVector(off(k), e);
    return { stroke, t, phi };
  }
  // Sizes read off the model, in millimetres and cubic centimetres.
  const ROOF = 4.72, gap = () => ROOF - (throwR + ROD + 0.5);
  const facts = () => ({ bore: 2 * MM, stroke: 2 * throwR * MM, rod: ROD * MM, litres: Math.PI * MM * MM * 2 * throwR * MM / 1000, ratio: (2 * throwR + gap()) / gap() });
  // A textbook cycle: squeeze and expand with PV^1.3, burn at the top, breathe at one atmosphere.
  function chamber(phi) {
    phi = ((phi % (4 * Math.PI)) + 4 * Math.PI) % (4 * Math.PI); const k = phi / Math.PI, stroke = Math.floor(k), t = k - stroke, v = ROOF - (pinY(phi) + 0.5), v0 = 2 * throwR + gap(), top = (v0 / gap()) ** 1.3;
    const burn = 1 + 2.4 * Math.min(1, t / 0.14) * (1 - t * 0.12), p = stroke === 0 ? 0.92 : stroke === 1 ? (v0 / v) ** 1.3 : stroke === 2 ? Math.max(1, (v0 / v) ** 1.3 * burn * (t > 0.9 ? 1 - (t - 0.9) * 6 : 1)) : 1 + 0.6 * (1 - t) ** 3;
    return { v: v / v0, p, top: top * 3.2, stroke };
  }
  function setStroke(mm) { // a new crank, the same everything else
    throwR = mm / MM / 2; webs.forEach((w, i) => { const n = web(i ? -0.52 : 0.32); w.geometry.dispose(); w.geometry = n.geometry; }); pinCap.position.y = pin.position.y = throwR; return parts.crank;
  }
  function home(k) { const i = parts[k].info; if (k !== 'crank' && k !== 'rod' && k !== 'piston') parts[k].position.set(i.home || 0, i.homeY || 0, 0); }
  return { root, parts, materials: M, moving, extras: [gas, glow, flash, inFlow, outFlow], facts, chamber, setStroke, get throw() { return throwR; }, pinY, pose(phi, e) { for (const k in parts) home(k); parts.crank.position.set(0, 0, 0); return pose(phi, e); }, intakeCurve, exhaustCurve };
}

// ---- helpers that need no closure ----
function rodRing(T, mesh, m, ro, ri, z0, z1) {
  const s = new T.Shape(); s.absarc(0, 0, ro, 0, Math.PI * 2); const h = new T.Path(); h.absarc(0, 0, ri, 0, Math.PI * 2, true); s.holes.push(h);
  const o = mesh(new T.ExtrudeGeometry(s, { depth: z1 - z0, bevelEnabled: false, curveSegments: 40 }), m); o.position.z = z0; return o;
}
function plain(o) { o.userData.plain = true; return o; }
function at(o, x, y) { o.position.x = x; o.position.y = y; return o; }
function convexHull(pts) {
  const p = pts.map(q => q.slice()).sort((a, b) => a[0] - b[0] || a[1] - b[1]), cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const half = list => { const h = []; for (const q of list) { while (h.length > 1 && cross(h[h.length - 2], h[h.length - 1], q) <= 0) h.pop(); h.push(q); } h.pop(); return h; };
  return half(p).concat(half(p.reverse()));
}
function band3(T, loop, thick, width, z) { // a flat belt that follows a closed outline
  const n = loop.length, pos = [], uv = [], idx = []; let run = 0; const at = [0];
  for (let i = 1; i <= n; i++) { run += Math.hypot(loop[i % n][0] - loop[i - 1][0], loop[i % n][1] - loop[i - 1][1]); at.push(run); }
  const repeat = Math.round(run / 0.16);
  for (let i = 0; i <= n; i++) {
    const [x, y] = loop[i % n], [ax, ay] = loop[(i + n - 1) % n], [bx, by] = loop[(i + 1) % n], d = Math.hypot(bx - ax, by - ay) || 1, nx = (by - ay) / d, ny = -(bx - ax) / d, u = at[i] / run * repeat;
    for (const [k, zz, v] of [[1, 0, 0], [1, 1, 1], [0, 1, 0], [0, 0, 1]]) { pos.push(x + nx * k * thick, y + ny * k * thick, z + zz * width); uv.push(u, v); }
  }
  for (let i = 0; i < n; i++) for (let j = 0; j < 4; j++) { const a = i * 4 + j, b = i * 4 + (j + 1) % 4; idx.push(a, b, a + 4, b, b + 4, a + 4); }
  const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new T.Float32BufferAttribute(uv, 2)); g.setIndex(idx); g.computeVertexNormals();
  g.userData = { length: run, repeat }; return g;
}
function stripes(T) {
  if (typeof document==='undefined') return new T.Texture();
  const c = document.createElement('canvas'); c.width = 32; c.height = 8; const x = c.getContext('2d'); x.fillStyle = '#20242b'; x.fillRect(0, 0, 32, 8); x.fillStyle = '#59616d'; x.fillRect(4, 0, 10, 8);
  const t = new T.CanvasTexture(c); t.wrapS = t.wrapT = T.RepeatWrapping; t.colorSpace = T.SRGBColorSpace; return t;
}
function glowMap(T) {
  if (typeof document==='undefined') return new T.Texture();
  const c = document.createElement('canvas'); c.width = c.height = 128; const x = c.getContext('2d'), g = x.createRadialGradient(64, 64, 0, 64, 64, 64); g.addColorStop(0, '#fff'); g.addColorStop(0.25, 'rgba(255,220,160,.8)'); g.addColorStop(1, 'rgba(255,140,40,0)'); x.fillStyle = g; x.fillRect(0, 0, 128, 128); return new T.CanvasTexture(c);
}
function noise(T, repeat) { // the skin of a casting
  return canvasTexture(T, 128, 128, (x, w, h) => { const d = x.createImageData(w, h); let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647; for (let i = 0; i < w * h; i++) { d.data[i * 4] = d.data[i * 4 + 1] = d.data[i * 4 + 2] = 150 + rnd() * 70 + rnd() * 35; d.data[i * 4 + 3] = 255; } x.putImageData(d, 0, 0); }, [repeat, repeat]);
}
function canvasTexture(T, w, h, draw, repeat, color) {
  if (typeof document==='undefined') return new T.Texture();
  const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h);
  const t = new T.CanvasTexture(c); t.wrapS = t.wrapT = T.RepeatWrapping; if (repeat) t.repeat.set(...repeat); if (color) t.colorSpace = T.SRGBColorSpace; t.anisotropy = 4; return t;
}
// a section is hatched, as on a drawing
const hatching = T => canvasTexture(T, 128, 128, (x, w, h) => { x.fillStyle = '#f23d10'; x.fillRect(0, 0, w, h); x.strokeStyle = '#c92f08'; x.lineWidth = 9; for (const d of [-w, 0, w]) { x.beginPath(); x.moveTo(d - 8, h + 8); x.lineTo(d + w + 8, -8); x.stroke(); } }, [5, 5], true);
// fine circles left by a lathe: the same all the way round, different at every radius
const turned = T => canvasTexture(T, 8, 256, (x, w, h) => { let s = 3; for (let y = 0; y < h; y++) { s = s * 16807 % 2147483647; const v = 120 + s % 110; x.fillStyle = `rgb(${v},${v},${v})`; x.fillRect(0, y, w, 1); } }, [1, 2]);
// the crossed marks of a honing tool
const honed = T => canvasTexture(T, 256, 256, (x, w, h) => { x.fillStyle = '#b4b4b4'; x.fillRect(0, 0, w, h); let s = 11; for (let i = 0; i < 260; i++) { s = s * 16807 % 2147483647; const a = s % w, v = 90 + s % 140; x.strokeStyle = `rgba(${v},${v},${v},.5)`; x.lineWidth = 0.8; for (const d of [-1, 1]) { x.beginPath(); x.moveTo(a - w, d > 0 ? 0 : h); x.lineTo(a + w, d > 0 ? h : 0); x.stroke(); } } }, [6, 3]);
function nameplate(T, extrude, metal, M) {
  const g = new T.Group(), body = extrude([[-0.92, -0.27, 0.09], [0.92, -0.27, 0.09], [0.92, 0.27, 0.09], [-0.92, 0.27, 0.09]], 0.09, M.brass, { bevel: 0.02 });
  const map = canvasTexture(T, 512, 140, (x, w, h) => { x.fillStyle = '#e8bd62'; x.fillRect(0, 0, w, h); x.fillStyle = '#2b1d0c'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.direction = 'rtl'; x.font = '700 96px "Readex Pro",Tahoma,sans-serif'; x.fillText('مطحس', w / 2, h / 2 + 2); }, null, true);
  const face = new T.Mesh(new T.PlaneGeometry(1.7, 0.46), metal(0xffffff, 0.34, { map, metalness: 0.45, name: 'nameplate' })); face.position.z = 0.092;
  g.add(body, face); g.position.set(0, -2.09, 2.02); g.rotation.x = -0.62; g.name = 'nameplate'; return g;
}
