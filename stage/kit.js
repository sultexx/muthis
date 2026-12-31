// The 3D side of the stage: one renderer, one camera rig, one studio of light, and the looks every model can wear.
import * as T from 'three';
import { clamp, mix, glide, ease } from './core.js';
import { sketch, clean, creaseLines } from './sketch.js';
export { T };
export const FAR = 1e3;

// ---- pictures made by code ----
export function picture(w, h, draw, { repeat, color = true, aniso = 8 } = {}) {
  const c = document.createElement('canvas'); c.width = w; c.height = h; const x = c.getContext('2d'); draw(x, w, h);
  const t = new T.CanvasTexture(c); if (repeat) { t.wrapS = t.wrapT = T.RepeatWrapping; t.repeat.set(...repeat); } if (color) t.colorSpace = T.SRGBColorSpace; t.anisotropy = aniso; t.ctx = x; return t;
}
export const rand = seed => () => (seed = seed * 16807 % 2147483647) / 2147483647;
export const metal = (color, roughness, more = {}) => new T.MeshPhysicalMaterial({ color, metalness: 1, roughness, ...more });
export const matte = (color, roughness, more = {}) => new T.MeshPhysicalMaterial({ color, metalness: 0, roughness, ...more });
export const glowDot = () => glowDot.t ??= picture(128, 128, x => { const g = x.createRadialGradient(64, 64, 0, 64, 64, 64); g.addColorStop(0, '#fff'); g.addColorStop(0.18, 'rgba(255,255,255,.85)'); g.addColorStop(0.45, 'rgba(255,255,255,.24)'); g.addColorStop(1, 'rgba(255,255,255,0)'); x.fillStyle = g; x.fillRect(0, 0, 128, 128); });
export const softShadow = () => softShadow.t ??= picture(256, 256, x => { x.filter = 'blur(22px)'; x.fillStyle = 'rgba(0,10,14,1)'; x.beginPath(); x.roundRect(44, 44, 168, 168, 14); x.fill(); });
export function slab(w, d, h, r, mats, bevel = 0.03) { // a rounded plate lying on the ground, its top at y = h
  const s = new T.Shape(), a = w / 2 - bevel, b = d / 2 - bevel, q = Math.max(0.001, r - bevel); s.moveTo(-a + q, -b); s.lineTo(a - q, -b); s.quadraticCurveTo(a, -b, a, -b + q); s.lineTo(a, b - q); s.quadraticCurveTo(a, b, a - q, b); s.lineTo(-a + q, b); s.quadraticCurveTo(-a, b, -a, b - q); s.lineTo(-a, -b + q); s.quadraticCurveTo(-a, -b, -a + q, -b);
  const g = new T.ExtrudeGeometry(s, { depth: Math.max(0.001, h - bevel * 2), bevelEnabled: true, bevelSize: bevel, bevelThickness: bevel, bevelSegments: 3, curveSegments: 10 }); g.rotateX(-Math.PI / 2); g.translate(0, bevel, 0);
  const p = g.attributes.position, uv = g.attributes.uv; for (let i = 0; i < p.count; i++) uv.setXY(i, p.getX(i) / w + 0.5, 0.5 - p.getZ(i) / d); // the picture covers the whole top
  const m = new T.Mesh(g, mats); m.castShadow = m.receiveShadow = true; return m;
}
export function mesh(g, m, x = 0, y = 0, z = 0) { const o = new T.Mesh(g, m); o.position.set(x, y, z); o.castShadow = o.receiveShadow = true; return o; }
export function lathe(profile, m, seg = 40) { return mesh(new T.LatheGeometry(profile.map(([x, y]) => new T.Vector2(x, y)), seg), m); }

function studio() { // what metal reflects: a dark room with soft panels of light
  const s = new T.Scene(); s.background = new T.Color(0x141c21);
  const panel = (w, h, x, y, z, c, k) => { const m = new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ color: new T.Color(c).multiplyScalar(k), side: T.DoubleSide })); m.position.set(x, y, z); m.lookAt(0, 0, 0); s.add(m); };
  panel(8, 11, -9, 5, 7, 0xfff1e0, 7); panel(2, 13, 9, 3, 6, 0xd6ecff, 8); panel(16, 5, 0, 12, 1, 0xffffff, 4.5); panel(3, 10, -9, 1, -7, 0xffb683, 5); panel(4, 11, 8, 4, -8, 0xa8d8ff, 5); panel(30, 30, 0, -9, 0, 0x8a6a52, 0.5); panel(9, 3, 1, 1, 13, 0xffffff, 0.7);
  return s;
}

// ---- the camera: every value drifts to its goal and starts and stops gently ----
const KEYS = ['x', 'y', 'z', 'yaw', 'pitch', 'zoom', 'fov', 'cx', 'cy'];
class Rig {
  constructor() { this.v = { x: 0, y: 0, z: 0, yaw: 0, pitch: Math.PI / 2, zoom: Math.log(40), fov: 8, cx: 0, cy: 0 }; this.g = { ...this.v }; this.s = Object.fromEntries(KEYS.map(k => [k, 0])); this.time = 0.7; this.held = false; this.drift = 0; }
  to(goal, time = 0.7) { const g = { ...goal }; if (g.scale) { g.zoom = Math.log(g.scale); delete g.scale; } Object.assign(this.g, g); this.time = time; }
  jump(goal) { this.to(goal); for (const k of KEYS) { this.v[k] = this.g[k]; this.s[k] = 0; } }
  get scale() { return Math.exp(this.v.zoom); }
  far() { return KEYS.reduce((m, k) => Math.max(m, Math.abs(this.g[k] - this.v[k]) / (k === 'cx' || k === 'cy' ? 40 : k === 'fov' ? 10 : 1)), 0); }
  step(dt) { const o = 2 / this.time, x = o * dt, e = 1 / (1 + x + 0.48 * x * x + 0.235 * x ** 3); for (const k of KEYS) { const c = this.v[k] - this.g[k], t = (this.s[k] + o * c) * dt; this.s[k] = (this.s[k] - o * t) * e; this.v[k] = this.g[k] + (c + t) * e; } }
}

export class Space {
  constructor(canvas,debug=true) {
    const r = this.r = new T.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' }); r.debug.checkShaderErrors=debug; r.toneMapping = T.NeutralToneMapping; r.localClippingEnabled = true; r.shadowMap.enabled = true; r.shadowMap.type = T.PCFSoftShadowMap; r.setClearColor(0, 0);
    this.scene = new T.Scene();
    const env=new T.PMREMGenerator(r);
    this.scene.environment=env.fromScene(studio(),.02).texture;
    env.dispose();
    this.flash=new T.PointLight(0xff8a2a,0,7,1.6);
    this.scene.add(this.flash); this.scene.environmentIntensity = 0.9;
    this.sun = new T.DirectionalLight(0xfff1df, 2.6); this.sun.castShadow = true; this.sun.shadow.bias = -0.0006; this.sun.shadow.normalBias = 0.02; this.rim = new T.DirectionalLight(0xffc9a0, 1.6); this.rim.position.set(6, 5, -8); this.scene.add(this.sun, this.sun.target, this.rim);
    this.cam = new T.PerspectiveCamera(26, 1, 0.1, 4000); this.rig = new Rig(); this.ray = new T.Raycaster(); this.tmp = new T.Vector3(); this.models = {}; this.big = Math.min(innerWidth, innerHeight) > 600; this.box([0, 0, 0], 8);
  }
  box(c, r, from = [-5, 11, 9]) { const s = this.sun, k = r / 8; s.target.position.set(...c); s.position.set(c[0] + from[0] * k * 1.2, c[1] + from[1] * k * 1.2, c[2] + from[2] * k * 1.2); Object.assign(s.shadow.camera, { left: -r, right: r, top: r, bottom: -r, near: 0.5, far: r * 5 }); s.shadow.camera.updateProjectionMatrix(); const m = this.big ? 2048 : 1024; if (s.shadow.mapSize.x !== m) { s.shadow.mapSize.set(m, m); } }
  size(w, h) { this.w = w; this.h = h; this.r.setPixelRatio(Math.min(devicePixelRatio || 1, 2)); this.r.setSize(w, h, false); }
  add(name, o) { this.models[name] = o; o.visible = false; this.scene.add(o); return o; }
  place() {
    const v = this.rig.v, c = this.cam, half = this.h / this.rig.scale / 2, d = half / Math.tan(v.fov * Math.PI / 360), cp = Math.cos(v.pitch), sp = Math.sin(v.pitch), sy = Math.sin(v.yaw), cy = Math.cos(v.yaw);
    c.fov = v.fov; c.near = Math.max(0.1, d - 18); c.far = d + 30; c.up.set(-sp * sy, cp, -sp * cy); c.position.set(v.x + sy * cp * d, v.y + sp * d, v.z + cy * cp * d); c.lookAt(v.x, v.y, v.z); c.aspect = this.w / this.h; c.setViewOffset(this.w, this.h, this.w / 2 - v.cx, this.h / 2 - v.cy, this.w, this.h); c.updateMatrixWorld(); this.d = d;
  }
  at(x, y, z) { const p = this.tmp.set(x, y, z).project(this.cam); return [(p.x + 1) / 2 * this.w, (1 - p.y) / 2 * this.h]; }
  k(x, y, z) { return this.rig.scale * this.d / Math.max(0.1, this.tmp.set(x, y, z).distanceTo(this.cam.position)); } // pixels in one unit, there
  hit(px, py, root) { // the named part under a point on the screen
    this.ray.setFromCamera(new T.Vector2(px / this.w * 2 - 1, 1 - py / this.h * 2), this.cam);
    for (const h of this.ray.intersectObject(root, true)) { if (h.object.userData.skip || h.object.isLineSegments || !h.object.visible) continue; let o = h.object, ok = true; while (o && !o.info) { if (!o.visible) ok = false; o = o.parent; } if (!o || !ok) continue; for (let q = o; q; q = q.parent) if (!q.visible) ok = false; if (ok && !(o.ghost)) return { part: o, point: h.point }; }
    return null;
  }
  draw() {
    this.place(); const r = this.r, s = this.split; if (!s) return r.render(this.scene, this.cam); const y = Math.round(this.h * s.f); r.setScissorTest(true); // two styles of one scene, above and below a line that comes down the screen
    if (y > 0) { s.now(); r.setScissor(0, this.h - y, this.w, y); r.render(this.scene, this.cam); } if (y < this.h) { s.old(); r.setScissor(0, 0, this.w, this.h - y); r.render(this.scene, this.cam); } r.setScissorTest(false);
  }
  wipe(ms, old, now) { this.split?.now(); const s = this.split = { f: 0, old, now }; return glide('space.wipe', ms, t => { s.f = ease(t); }).then(() => { if (this.split === s) this.split = null; now(); }); }
  line(g) { const s = this.split; if (!s || s.f <= 0 || s.f >= 1) return; const y = this.h * s.f, q = g.createLinearGradient(0, y - 46, 0, y + 7); q.addColorStop(0, 'rgba(90,215,255,0)'); q.addColorStop(0.86, 'rgba(120,225,255,.34)'); q.addColorStop(0.9, 'rgba(235,252,255,.95)'); q.addColorStop(1, 'rgba(120,225,255,0)'); g.fillStyle = q; g.fillRect(0, y - 46, this.w, 53); }
}

// ---- looks: the same part in ink, as an engineer's drawing, as real metal, or as an x-ray, with a seam that can travel between any two ----
export const XRAY = (c, { k = 1, scan = { value: -1e4 }, planes } = {}) => new T.ShaderMaterial({ clippingPlanes: planes || null,
  clipping: true, transparent: true, depthWrite: false, side: T.DoubleSide, blending: T.CustomBlending, blendSrc: T.OneFactor, blendDst: T.OneMinusSrcAlphaFactor, uniforms: { c: { value: new T.Color(c) }, k: { value: k }, scan },
  vertexShader: '#include <clipping_planes_pars_vertex>\nvarying vec3 n; varying vec3 v; varying float wy; void main(){ vec4 q4 = vec4(position,1.); vec3 nn = normal;\n#ifdef USE_INSTANCING\nq4 = instanceMatrix * q4; nn = mat3(instanceMatrix) * nn;\n#endif\nvec4 mvPosition = modelViewMatrix * q4;\n#include <clipping_planes_vertex>\nn = normalMatrix * nn; v = -mvPosition.xyz; wy = (modelMatrix * q4).y; gl_Position = projectionMatrix * mvPosition; }',
  fragmentShader: '#include <clipping_planes_pars_fragment>\nuniform vec3 c; uniform float k, scan; varying vec3 n; varying vec3 v; varying float wy; void main(){\n#include <clipping_planes_fragment>\nfloat f = pow(1. - abs(dot(normalize(n), normalize(v))), 2.4); float g = exp(-abs(wy - scan) * 9.); vec3 q = c * (.016 + .4 * f + g * .16) * k; gl_FragColor = vec4(q, (.02 + .2 * f + g * .06) * k);\n#include <colorspace_fragment>\n}' });
export function through(root, { tone = () => 0x4db4e6, k = () => 0.5, keep = () => false, planes } = {}) { // a whole group, solid or seen through
  const mats = new Set(), shells = [], list = [], scan = { value: -1e4 }; let on = false; root.traverse(o => { if (o.isMesh && !o.userData.skip && !keep(o)) list.push(o); });
  for (const o of list) { for (const m of [].concat(o.material)) mats.add(m); const x = XRAY(tone(o), { k: k(o), planes, scan }), q = o.isInstancedMesh ? new T.InstancedMesh(o.geometry, x, o.count) : new T.Mesh(o.geometry, x); if (o.isInstancedMesh) { q.instanceMatrix = o.instanceMatrix; q.frustumCulled = false; } q.userData.skip = true; q.renderOrder = 6; q.visible = false; o.add(q); shells.push(q); }
  return { scan, get on() { return on; }, set(v) { on = v; for (const m of mats) m.visible = !v; for (const q of shells) q.visible = v; } };
}
const HOT = new T.Color(0xffc93c), CORAL = new T.Color(0xf2380a);
export function looks(parts, tint = {}, { marker = {}, fill = {}, dense = {} } = {}) {
  const size = { value: new T.Vector2(400, 520) }, beat = { value: 0 }, scan = { value: -1e4 }, hook = { seen: null }, width = { value: 3 }, blue = (c, hatch) => new T.ShaderMaterial({ clipping: true, side: T.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1.5, polygonOffsetUnits: 3, uniforms: { c: { value: new T.Color(c) }, h: { value: hatch || 0 } }, vertexShader: '#include <clipping_planes_pars_vertex>\nvarying vec3 n; varying vec3 p; void main(){ vec4 mvPosition = modelViewMatrix * vec4(position,1.);\n#include <clipping_planes_vertex>\nn = normalMatrix * normal; p = position; gl_Position = projectionMatrix * mvPosition; }', fragmentShader: '#include <clipping_planes_pars_fragment>\nuniform vec3 c; uniform float h; varying vec3 n; varying vec3 p; void main(){\n#include <clipping_planes_fragment>\nvec3 q = c * (.7 + .3 * abs(normalize(n).z)); if (h != 0.) { float s = (p.x + h * p.y) / .15, w = fwidth(s); q = mix(q, vec3(.72, .87, 1.), smoothstep(.5 - w * 1.25, .5 - w * .35, abs(fract(s) - .5)) * .75); } gl_FragColor = vec4(q, 1.);\n#include <colorspace_fragment>\n}' }), out = {}, edges = new Map(), V = y => new T.Vector3(0, y, 0);
  const lit = s => { s.fragmentShader = s.fragmentShader.replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n#if NUM_CLIPPING_PLANES > 0\nfloat e1 = clippingPlanes[0].w - dot(vClipPosition, clippingPlanes[0].xyz), e2 = clippingPlanes[1].w - dot(vClipPosition, clippingPlanes[1].xyz);\ntotalEmissiveRadiance += vec3(1.0, 0.34, 0.07) * 3.2 * exp(-11.0 * min(e1, e2));\n#endif'); };
  const edgesOf = g => { if (!edges.has(g)) edges.set(g, creaseLines(g, 24)); return edges.get(g); };
  let turn = 1; for (const key in parts) {
    turn = -turn; const pair = () => [new T.Plane(V(-1), FAR), new T.Plane(V(1), FAR)], P = { real: pair(), line: pair(), xray: pair(), ink: pair() }, list = [], own = new Map(), kids = { line: [], xray: [], ink: [] };
    parts[key].traverse(o => { if (o.isMesh && !o.userData.skip) list.push(o); });
    const body = blue(0x12497f), cut = blue(0x1d62a3, turn); body.clippingPlanes = cut.clippingPlanes = P.line; const line = new T.LineBasicMaterial({ color: 0xeaf7ff, transparent: true, opacity: 0.82, clippingPlanes: P.line }), ghost = XRAY(tint[key] || 0x4db4e6, { k: dense[key] || 0.4, scan, planes: P.xray }), k0 = dense[key] || 0.4;
    const rim = new T.ShaderMaterial({ side: T.BackSide, clipping: true, clippingPlanes: P.line, uniforms: { size },
      vertexShader: '#include <clipping_planes_pars_vertex>\nuniform vec2 size; void main(){ vec4 mvPosition = modelViewMatrix * vec4(position, 1.);\n#include <clipping_planes_vertex>\nvec4 p = projectionMatrix * mvPosition; vec3 n = normalMatrix * normal; p.xy += normalize(n.xy + vec2(1e-5)) * 2.6 / size * p.w; gl_Position = p; }',
      fragmentShader: '#include <clipping_planes_pars_fragment>\nvoid main(){\n#include <clipping_planes_fragment>\ngl_FragColor = vec4(1.);\n#include <colorspace_fragment>\n}' });
    const drawLines = [];
    const mine = m => { if (!own.has(m)) { const c = m.clone(); c.name = m.name; c.clippingPlanes = P.real; c.onBeforeCompile = lit; c.emissive.set(0xff5a2c); c.emissiveIntensity = 0; own.set(m, c); } return own.get(m); }, each = (m, f) => Array.isArray(m) ? m.map(f) : f(m);
    for (const o of list) {
      const put = (kind, q) => { q.userData.skip = true; q.visible = false; q.castShadow = false; o.add(q); kids[kind].push(q); };
      drawLines.push(()=>{ put('line', new T.Mesh(o.geometry, each(o.material, m => m.name === 'cut' ? cut : body))); put('line', new T.LineSegments(o.strokes?.line??edgesOf(o.geometry), line)); put('line', new T.Mesh(o.strokes?.hull??clean(o.geometry), rim)); kids.line[kids.line.length - 1].userData.hull = true; });
      put('xray', new T.Mesh(o.geometry, ghost)); kids.xray[kids.xray.length - 1].renderOrder = 6;
      o.material = each(o.material, mine); o.userData.cast = o.castShadow;
    }
    const mats = [...own.values()], me = out[key] = { mats, now: 'real', ghost,
      get ink() { if (!me.pen) { me.pen = sketch(parts[key], list, { seen: hook.seen, width, size, beat, planes: P.ink, cut: marker[key] || 0xffe2a8, fill: fill[key] || 0xffffff }); kids.ink = me.pen.kids; } return me.pen; },
      strip() { if (!me.pen) return; for (const q of me.pen.kids) q.removeFromParent(); me.pen = null; kids.ink = []; },
      set(below, above = below, y = FAR) { // `below` under the height y, `above` over it
        if (below === 'line' || above === 'line') for (const draw of drawLines.splice(0)) draw();
        if (below === 'ink' || above === 'ink') me.ink; for (const k in P) { const a = below === k, b = above === k; P[k][0].constant = a && !b ? y : FAR; P[k][1].constant = b && !a ? -y : FAR; const on = a || b; if (k === 'real') { for (const m of mats) m.visible = on; for (const o of list) o.castShadow = on && o.userData.cast; } else for (const q of kids[k]) q.visible = on; }
        if (below === above) me.now = below; parts[key].ghost = me.now === 'xray' || me.now === 'off';
      }, glow(v) { for (const m of mats) m.emissiveIntensity = v; const q = clamp(v * 3, 0, 1); ghost.uniforms.k.value = k0 * (1 + v * 2.4); line.color.setHex(0xeaf7ff).lerp(HOT, q); me.pen?.U.color.value.setHex(0x12272b).lerp(CORAL, q); } };
    me.set('real');
  }
  return { size, beat, scan, hook, width, parts: out };
}
export { clamp, mix };
