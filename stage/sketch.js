// Any model with named parts, drawn by hand. Its edges become pen strokes that belong to the part,
// so the drawing can move, turn and come apart like the model it came from.
import * as T from 'three';
import { clamp } from './core.js';
export const INK = 0x12272b;
const NOISE = 'float h1(float n){ return fract(sin(n * 12.9898) * 43758.5453); } float wob(float x){ float i = floor(x), f = fract(x); f = f * f * (3. - 2. * f); return mix(h1(i), h1(i + 1.), f) * 2. - 1.; }\n';

// ---- edges to strokes ----
export function creases(g, angle = 24) { // where a surface really turns. A sliver of a triangle has no say: it only fills a gap in a flat face
  const p = g.attributes.position.array, ix = g.index?.array, n = ix ? ix.length : p.length / 3, cos = Math.cos(angle * Math.PI / 180), ids = new Map(), at = [], edges = new Map(); g.boundingSphere || g.computeBoundingSphere(); const f = 3e4 / (g.boundingSphere.radius || 1), id = i => { const x = p[i * 3], y = p[i * 3 + 1], z = p[i * 3 + 2], k = (Math.round(x * f) + 4e4) * 1e10 + (Math.round(y * f) + 4e4) * 1e5 + Math.round(z * f) + 4e4; let q = ids.get(k); if (q === undefined) { ids.set(k, q = at.length / 3); at.push(x, y, z); } return q; };
  for (let i = 0; i < n; i += 3) {
    const a = id(ix ? ix[i] : i), b = id(ix ? ix[i + 1] : i + 1), c = id(ix ? ix[i + 2] : i + 2); if (a === b || b === c || a === c) continue; const v = (s, e) => [at[e * 3] - at[s * 3], at[e * 3 + 1] - at[s * 3 + 1], at[e * 3 + 2] - at[s * 3 + 2]], u = v(a, b), w = v(a, c), t = v(b, c), N = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]], l = Math.hypot(...N), far = Math.max(Math.hypot(...u), Math.hypot(...w), Math.hypot(...t)), thin = l < far * g.boundingSphere.radius * 2.5e-4; if (!thin) { N[0] /= l; N[1] /= l; N[2] /= l; }
    for (const [s, e] of [[a, b], [b, c], [c, a]]) { const k = s < e ? s * 1e7 + e : e * 1e7 + s, q = edges.get(k); if (!q) edges.set(k, { s, e, N: thin ? null : N, wild: thin, hard: false, n: 1 }); else { q.n++; if (thin) q.wild = true; else if (!q.N) q.N = N; else if (Math.abs(q.N[0] * N[0] + q.N[1] * N[1] + q.N[2] * N[2]) <= cos) q.hard = true; } }
  }
  // an edge with one neighbour is a real border, unless another such edge lies along it: then two triangles of one flat face just do not share corners
  const P = i => [at[i * 3], at[i * 3 + 1], at[i * 3 + 2]], eps = g.boundingSphere.radius * 0.0015, on = (x, a, b) => { const d = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], L = d[0] ** 2 + d[1] ** 2 + d[2] ** 2, t = ((x[0] - a[0]) * d[0] + (x[1] - a[1]) * d[1] + (x[2] - a[2]) * d[2]) / L; return t > -0.001 && t < 1.001 && Math.hypot(a[0] + d[0] * t - x[0], a[1] + d[1] * t - x[1], a[2] + d[2] * t - x[2]) < eps; }, rim = []; for (const q of edges.values()) if (!q.hard && q.n === 1 && !q.wild) rim.push(q);
  if (rim.length < 1200) for (const q of rim) { const a = P(q.s), b = P(q.e); for (const o of rim) { if (o === q || Math.abs(q.N[0] * o.N[0] + q.N[1] * o.N[1] + q.N[2] * o.N[2]) <= cos) continue; const c = P(o.s), d = P(o.e); if ((on(c, a, b) && on(d, a, b)) || (on(a, c, d) && on(b, c, d))) { q.false = true; break; } } }
  const out = []; for (const q of edges.values()) if (q.hard || (q.n === 1 && !q.wild && !q.false)) out.push(at[q.s * 3], at[q.s * 3 + 1], at[q.s * 3 + 2], at[q.e * 3], at[q.e * 3 + 1], at[q.e * 3 + 2]); return new Float32Array(out);
}
export function clean(g) { // drop the triangles that have no area: they are never seen, and their broken normals draw stray lines
  if (g.index) g = g.toNonIndexed(); g.boundingSphere || g.computeBoundingSphere(); const p = g.attributes.position.array, keep = [], tiny = g.boundingSphere.radius * 2.5e-4; for (let i = 0; i < p.length; i += 9) { const u = [p[i + 3] - p[i], p[i + 4] - p[i + 1], p[i + 5] - p[i + 2]], w = [p[i + 6] - p[i], p[i + 7] - p[i + 1], p[i + 8] - p[i + 2]], t = [p[i + 6] - p[i + 3], p[i + 7] - p[i + 4], p[i + 8] - p[i + 5]], l = Math.hypot(u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]), far = Math.max(Math.hypot(...u), Math.hypot(...w), Math.hypot(...t)); if (l > far * tiny) keep.push(i / 9); }
  if (keep.length * 9 === p.length) return g; const q = new T.BufferGeometry(); for (const k in g.attributes) { const a = g.attributes[k], n = a.itemSize * 3, o = new Float32Array(keep.length * n); keep.forEach((t, j) => o.set(a.array.subarray(t * n, t * n + n), j * n)); q.setAttribute(k, new T.BufferAttribute(o, a.itemSize)); } return q;
}
export const creaseLines = (g, angle) => { const q = new T.BufferGeometry(); q.setAttribute('position', new T.BufferAttribute(creases(g, angle), 3)); return q; };
function trace(g, angle, min, unit = 1) { // walk along the creases: go on through gentle turns, stop at a crossing. Lengths are in the scene's units
  const p = creases(g, angle).map(v => v * unit), at = new Map(), pts = [], link = [];
  const id = i => { const k = Math.round(p[i] * 400) + ',' + Math.round(p[i + 1] * 400) + ',' + Math.round(p[i + 2] * 400); let n = at.get(k); if (n === undefined) { at.set(k, n = pts.length); pts.push([p[i], p[i + 1], p[i + 2]]); link.push([]); } return n; };
  for (let i = 0; i < p.length; i += 6) { const a = id(i), b = id(i + 3); if (a !== b && !link[a].includes(b)) { link[a].push(b); link[b].push(a); } }
  const N = pts.length, used = new Set(), e = (a, b) => a < b ? a * N + b : b * N + a, dir = (a, b) => { const d = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], l = Math.hypot(...d) || 1; return d.map(v => v / l); };
  const next = (a, b) => { const free = link[b].filter(c => c !== a && !used.has(e(b, c))); if (link[b].length === 2) return free[0] ?? -1; const u = dir(pts[a], pts[b]); let best = -1, bd = 0.82; for (const c of free) { const v = dir(pts[b], pts[c]), q = u[0] * v[0] + u[1] * v[1] + u[2] * v[2]; if (q > bd) { bd = q; best = c; } } return best; };
  const out = []; for (let a = 0; a < N; a++) for (const b of link[a]) { if (used.has(e(a, b))) continue; used.add(e(a, b)); const l = [a, b]; for (let k = 0; k < 2; k++) { let n; while ((n = next(l[l.length - 2], l[l.length - 1])) >= 0) { used.add(e(l[l.length - 1], n)); l.push(n); } l.reverse(); } out.push(l.map(i => pts[i])); }
  return out.map(l => { let len = 0; const q = [l[0]]; for (let i = 1; i < l.length; i++) { const a = q[q.length - 1], d = Math.hypot(l[i][0] - a[0], l[i][1] - a[1], l[i][2] - a[2]); if (d < 0.014 && i < l.length - 1) continue; const n = Math.max(1, Math.ceil(d / 0.12)); for (let j = 1; j <= n; j++) q.push([0, 1, 2].map(c => a[c] + (l[i][c] - a[c]) * j / n)); len += d; } q.len = len; return q; }).filter(l => l.len > min && l.length > 1).sort((a, b) => b.len - a.len);
}
function thin(list, cell = 0.05) { // a bevel is two lines side by side: a hand draws it once
  const full = new Set(), k = (p, x = 0, y = 0, z = 0) => (Math.round(p[0] / cell) + x) + ',' + (Math.round(p[1] / cell) + y) + ',' + (Math.round(p[2] / cell) + z), near = p => { for (let x = -1; x < 2; x++) for (let y = -1; y < 2; y++) for (let z = -1; z < 2; z++) if (full.has(k(p, x, y, z))) return true; return false; };
  return list.filter(l => { const hit = l.reduce((s, p) => s + near(p), 0) / l.length; if (hit > 0.7) return false; l.forEach(p => full.add(k(p))); return true; });
}
function order(list) { // the shortest way for a hand: always the nearest end
  const left = list.slice(), out = []; let at = left.length ? left[0][0] : null; while (left.length) { let best = 0, bd = 1e9, flip = false; for (let i = 0; i < left.length; i++) { const l = left[i]; for (const [q, f] of [[l[0], false], [l[l.length - 1], true]]) { const d = (q[0] - at[0]) ** 2 + (q[1] - at[1]) ** 2 + (q[2] - at[2]) ** 2; if (d < bd) { bd = d; best = i; flip = f; } } } const l = left.splice(best, 1)[0], n = l.len; if (flip) l.reverse(); l.len = n; out.push(l); at = l[l.length - 1]; } return out;
}

// What can be seen from the front: one small picture of the depth, asked point by point. A hand draws what it sees; the rest is there when you turn it.
export function probe(space, { min, max }, n = 520) {
  const dx = max.x - min.x, dy = max.y - min.y, w = n, h = Math.round(n * dy / dx), z0 = min.z - 1, z1 = max.z + 1, cam = new T.OrthographicCamera(min.x, max.x, max.y, min.y, 0, z1 - z0), rt = new T.WebGLRenderTarget(w, h), px = new Uint8Array(w * h * 4), { r, scene } = space, sh = r.shadowMap.enabled; cam.position.set(0, 0, z1); cam.updateMatrixWorld();
  const m = new T.ShaderMaterial({ side: T.DoubleSide, uniforms: { z: { value: new T.Vector2(z0, z1) } }, vertexShader: 'varying float d; uniform vec2 z; void main(){ vec4 w = modelMatrix * vec4(position, 1.); d = (w.z - z.x) / (z.y - z.x); gl_Position = projectionMatrix * viewMatrix * w; }', fragmentShader: 'varying float d; void main(){ float q = clamp(d, 0., .999) * 255.; gl_FragColor = vec4(floor(q) / 255., fract(q), 0., 1.); }' });
  scene.overrideMaterial = m; r.shadowMap.enabled = false; r.setRenderTarget(rt); r.setClearColor(0, 0); r.clear(); r.render(scene, cam); r.readRenderTargetPixels(rt, 0, 0, w, h, px); r.setRenderTarget(null); scene.overrideMaterial = null; r.shadowMap.enabled = sh; rt.dispose(); m.dispose();
  return v => { const x = Math.floor((v.x - min.x) / dx * w), y = Math.floor((v.y - min.y) / dy * h); if (x < 0 || y < 0 || x >= w || y >= h) return true; const i = (y * w + x) * 4, z = z0 + (px[i] + px[i + 1] / 255) / 255 * (z1 - z0); return v.z > z - 0.08; };
}

// ---- one part, in ink ----
const quad = [0, -1, 0, 1, -1, 0, 1, 1, 0, 0, 1, 0];
export function sketch(part, meshes, { size, beat, planes, fill = 0xffffff, cut = 0xffe2a8, width = { value: 3 }, angle = 28, min = 0.1, seen }) {
  const lines = [], fills = [], U = { size, beat, grow: { value: 1e9 }, wash: { value: 1 }, color: { value: new T.Color(INK) }, width }; let run = 0, back = 0; const w3 = new T.Vector3();
  const pen = new T.ShaderMaterial({ clipping: true, clippingPlanes: planes, side: T.DoubleSide, uniforms: U, vertexShader: '#include <clipping_planes_pars_vertex>\n' + NOISE + `uniform vec2 size; uniform float width, beat; attribute vec3 a, b; attribute vec4 e; varying float vD;
void main(){ vec4 va = modelViewMatrix * vec4(a, 1.), vb = modelViewMatrix * vec4(b, 1.); va.xyz *= 1. - .032 / length(va.xyz); vb.xyz *= 1. - .032 / length(vb.xyz); vec4 A = projectionMatrix * va, B = projectionMatrix * vb; vec2 d = (B.xy / B.w - A.xy / A.w) * size; float l = length(d); d = l > .01 ? d / l : vec2(1., 0.); vec2 n = vec2(-d.y, d.x);
float t = position.x, s = mix(e.x, e.y, t), w = mix(e.z, e.w, t) * (1. + .3 * wob(s * 2.7 + 3.)); vec4 P = t < .5 ? A : B; vec2 off = n * position.y * width * w + d * (t * 2. - 1.) * width * .35 + n * 1.7 * wob(s * 1.9 + beat * 17.3); P.xy += off / size * P.w; vD = s;
vec4 mvPosition = modelViewMatrix * vec4(mix(a, b, t), 1.);\n#include <clipping_planes_vertex>\ngl_Position = P; }`,
    fragmentShader: '#include <clipping_planes_pars_fragment>\nuniform vec3 color; uniform float grow; varying float vD; void main(){\n#include <clipping_planes_fragment>\nif (vD > grow) discard; gl_FragColor = vec4(color, 1.);\n#include <colorspace_fragment>\n}' });
  const paper = c => new T.ShaderMaterial({ clipping: true, clippingPlanes: planes, side: T.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1.5, polygonOffsetUnits: 3, uniforms: { wash: U.wash, ink: U.color, c: { value: new T.Color(c.color) }, mark: { value: c.mark ? 1 : 0 } },
    vertexShader: '#include <clipping_planes_pars_vertex>\nvarying vec3 n; varying vec3 p; void main(){ vec4 mvPosition = modelViewMatrix * vec4(position, 1.);\n#include <clipping_planes_vertex>\nn = normalMatrix * normal; p = position; gl_Position = projectionMatrix * mvPosition; }',
    fragmentShader: '#include <clipping_planes_pars_fragment>\nuniform vec3 c, ink; uniform float wash, mark; varying vec3 n; varying vec3 p; void main(){\n#include <clipping_planes_fragment>\nif (fract((gl_FragCoord.x - gl_FragCoord.y) / 19.) > wash * 1.02) discard; vec3 q = normalize(n) * (gl_FrontFacing ? 1. : -1.); float l = dot(q, normalize(vec3(-.42, .66, .62))); vec3 k = c; if (mark > .5) { float s = abs(fract((p.x + p.y) * 2.4) - .5) * 2.; k = mix(c, c * c, smoothstep(.62, .95, s) * .55); } else { float dark = smoothstep(.42, -.3, l), s = abs(fract((gl_FragCoord.x + gl_FragCoord.y) / 8.) - .5) * 2.; k = mix(c, ink, smoothstep(dark * .62, dark * .62 - .2, s) * step(.1, dark) * .42); }\ngl_FragColor = vec4(k, 1.);\n#include <colorspace_fragment>\n}' });
  const body = paper({ color: fill }), section = paper({ color: cut, mark: true });
  const rim = slim => new T.ShaderMaterial({ side: T.BackSide, clipping: true, clippingPlanes: planes, uniforms: { ...U, slim: { value: slim } }, vertexShader: '#include <clipping_planes_pars_vertex>\n' + NOISE + 'uniform vec2 size; uniform float width, slim, beat; void main(){ vec4 mvPosition = modelViewMatrix * vec4(position, 1.);\n#include <clipping_planes_vertex>\nvec4 p = projectionMatrix * mvPosition; vec3 n = normalMatrix * normal; float w = 1. + .38 * wob(dot(position, vec3(3.1, 2.3, 1.7)) + beat * 5.); p.xy += normalize(n.xy + vec2(1e-5)) * (width * 1.55 * w * slim) / size * p.w; gl_Position = p; }',
    fragmentShader: '#include <clipping_planes_pars_fragment>\nuniform vec3 color; uniform float wash; void main(){\n#include <clipping_planes_fragment>\nif (fract((gl_FragCoord.x - gl_FragCoord.y) / 19.) > wash * 1.02) discard; gl_FragColor = vec4(color, 1.);\n#include <colorspace_fragment>\n}' });
  const hull = rim(1), hair = rim(0.36);
  for (const o of meshes) {
    let A,B,E,n;
    if(o.strokes){
      ({a:A,b:B,e:E}=o.strokes);
      n=A.length/3;
      run=part.strokeLength;
    }else {
    const unit = o.getWorldScale(w3).x || 1, all = thin(trace(o.geometry, o.userData.inkAngle ?? angle, min, unit)), look = l => { let k = 0, n = 0; for (let i = 0; i < l.length; i += Math.max(1, l.length >> 3)) { n++; if (seen(o.localToWorld(w3.set(...l[i]).divideScalar(unit)))) k++; } return k / n > 0.34; }, front = seen ? all.filter(look) : all, hid = seen ? all.filter(l => !front.includes(l)) : [], mine = order(front).concat(hid); n = mine.reduce((s, l) => s + l.length - 1, 0); A = new Float32Array(n * 3); B = new Float32Array(n * 3); E = new Float32Array(n * 4); let k = 0;
    mine.forEach((l, li) => { const far = li >= front.length; let d = 0; const from = far ? 1e6 + back : run; const end = x => clamp(Math.min(x, l.len - x) / 0.16, 0, 1) * 0.62 + 0.38, loop = Math.hypot(l[0][0] - l[l.length - 1][0], l[0][1] - l[l.length - 1][1], l[0][2] - l[l.length - 1][2]) < 0.02; for (let i = 1; i < l.length; i++) { const a = l[i - 1], b = l[i], s = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]); A.set(a.map(v => v / unit), k * 3); B.set(b.map(v => v / unit), k * 3); E.set([from + d, from + d + s, loop ? 1 : end(d), loop ? 1 : end(d + s)], k * 4); d += s; k++; } if (far) back += d; else { lines.push({ o, l, unit, from: run, to: run + d }); run += d; } });
    }
    const g = new T.InstancedBufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(quad, 3)); g.setIndex([0, 1, 2, 0, 2, 3]); g.setAttribute('a', new T.InstancedBufferAttribute(A, 3)); g.setAttribute('b', new T.InstancedBufferAttribute(B, 3)); g.setAttribute('e', new T.InstancedBufferAttribute(E, 4)); g.instanceCount = n;
    const kids = [new T.Mesh(o.geometry, Array.isArray(o.material) ? o.material.map(m => m.name === 'cut' ? section : body) : o.material.name === 'cut' ? section : body), new T.Mesh(o.strokes?.hull??clean(o.geometry), o.userData.fine ? hair : hull), new T.Mesh(g, pen)]; kids[2].frustumCulled = false; if (!n) kids.pop(); for (const q of kids) { q.userData.skip = true; q.visible = false; q.castShadow = false; o.add(q); fills.push(q); }
  }
  const v = new T.Vector3();
  return { kids: fills, len: run, count: lines.length, U,
    draw(p) { U.grow.value = p >= 1 ? 1e9 : p * run; U.wash.value = clamp((p - 0.7) / 0.3, 0, 1); },
    at(p) { const d = clamp(p, 0, 1) * run; let i = 0, j = lines.length - 1; while (i < j) { const m = (i + j) >> 1; lines[m].to < d ? i = m + 1 : j = m; } const { o, l, unit, from } = lines[i]; let s = d - from; for (let k = 1; k < l.length; k++) { const a = l[k - 1], b = l[k], q = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]); if (s <= q || k === l.length - 1) { const t = clamp(s / (q || 1), 0, 1); v.set(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t).divideScalar(unit); return o.localToWorld(v); } s -= q; } return v; } };
}
