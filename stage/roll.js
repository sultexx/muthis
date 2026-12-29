// What is inside the can: two foils and paper, rolled together. It comes out, unrolls its end, and fills with charge.
import { T, clamp, mix } from './kit.js';
const R0 = 0.12, P = 0.1, LEN = 9.4, TAIL = 2.0, H = 1.2, N = 170, SEG = 230;
export function buildRoll() {
  const root = new T.Group(), layers = [], coral = new T.Color(0xff7a4d), blue = new T.Color(0x5aa9ff), theta = s => (-R0 + Math.sqrt(R0 * R0 + P * s / Math.PI)) / (P / (2 * Math.PI)); let open = -1;
  const place = (s, k, o, out) => { // where the point at length s on layer k is, when the roll is this far open
    const S0 = LEN - o * TAIL, t0 = theta(S0), dir = 0.72, turn = dir - (t0 + Math.PI / 2), c = Math.cos(turn), n = Math.sin(turn); let x, z, nx, nz;
    if (s <= S0) { const t = theta(s), r = R0 + P * t / (2 * Math.PI) + k * P / 4; nx = Math.cos(t); nz = Math.sin(t); x = nx * r; z = nz * r; }
    else { const d = s - S0, r = R0 + P * t0 / (2 * Math.PI), fan = 1 + 6 * clamp(d / 1.3, 0, 1) ** 1.4; nx = Math.cos(t0); nz = Math.sin(t0); const off = r + k * P / 4 * fan; x = nx * off - nz * d; z = nz * off + nx * d; }
    out[0] = x * c - z * n; out[1] = x * n + z * c; out[2] = nx * c - nz * n; out[3] = nx * n + nz * c; return out;
  }, q = [0, 0, 0, 0];
  const ribbon = (k, y0, y1, color, opacity, order) => { const pos = new Float32Array((SEG + 1) * 6), idx = []; for (let i = 0; i < SEG; i++) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); } const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(pos, 3)); g.setIndex(idx); const m = new T.Mesh(g, new T.MeshBasicMaterial({ color, transparent: true, opacity, side: T.DoubleSide, depthWrite: false, toneMapped: false })); m.frustumCulled = false; m.renderOrder = order; m.userData.skip = true; root.add(m); layers.push({ k, y0, y1, pos, g, m }); return m; };
  const plus = ribbon(0, 0, H, 0xffa283, 0.2, 7), minus = ribbon(2, 0, H, 0x74b8ff, 0.2, 7); ribbon(1, 0.03, H - 0.03, 0xf2f7f8, 0.05, 7); ribbon(3, 0.03, H - 0.03, 0xf2f7f8, 0.05, 7); ribbon(0, H - 0.028, H, 0xffc3ae, 0.95, 8); ribbon(2, H - 0.028, H, 0xb3dbff, 0.95, 8);
  const balls = (k, c) => { const m = new T.InstancedMesh(new T.SphereGeometry(0.03, 12, 9), new T.MeshBasicMaterial({ color: c, toneMapped: false }), N); m.frustumCulled = false; m.renderOrder = 9; m.userData.skip = true; root.add(m); const at = Array.from({ length: N }, (_, i) => ({ s: LEN - ((i * 0.61803) % 1) ** 1.35 * (LEN - 0.4) - 0.04, y: 0.08 + ((i * 0.7548) % 1) * (H - 0.18) })); return { k, m, at }; }, pos = balls(0, coral), neg = balls(2, blue), mx = new T.Matrix4();
  const F = 26, fp = new Float32Array(F * 6), fg = new T.BufferGeometry(); fg.setAttribute('position', new T.BufferAttribute(fp, 3)); const field = new T.LineSegments(fg, new T.LineBasicMaterial({ color: 0xfff1c9, transparent: true, opacity: 0, toneMapped: false })); field.frustumCulled = false; field.renderOrder = 8; root.add(field);
  const o = { root, H, fill: 0,
    spot(k, u, y) { place(LEN - TAIL * (1 - u) * o.open, k, o.open, q); return [q[0], y, q[1]]; }, open: 0,
    step(op, f) { // op: how far out of the can and unrolled; f: how full, 0..1
      if (Math.abs(op - open) > 1e-4) { open = o.open = op; for (const l of layers) { for (let i = 0; i <= SEG; i++) { place(i / SEG * LEN, l.k, op, q); l.pos.set([q[0], l.y0, q[1], q[0], l.y1, q[1]], i * 6); } l.g.attributes.position.needsUpdate = true; } for (let i = 0; i < F; i++) { const s = LEN - (0.04 + (i % 13) / 13 * 0.78) * TAIL * Math.max(op, 0.02), y = i < 13 ? H * 0.28 : H * 0.72; place(s, 0, op, q); fp.set([q[0], y, q[1]], i * 6); place(s, 2, op, q); fp.set([q[0], y, q[1]], i * 6 + 3); } fg.attributes.position.needsUpdate = true; }
      const n = f * N; for (const b of [pos, neg]) { for (let i = 0; i < N; i++) { const k = clamp(n - i, 0, 1), a = b.at[i]; if (k > 0) place(a.s, b.k, op, q); const e = 0.05 * (b.k ? 1 : -1); mx.makeScale(k, k, k); mx.setPosition(q[0] - q[2] * e * 0.2, a.y, q[1] - q[3] * e * 0.2); b.m.setMatrixAt(i, mx); } b.m.instanceMatrix.needsUpdate = true; }
      field.material.opacity = 0.75 * f * op; plus.material.opacity = 0.16 + 0.14 * f; minus.material.opacity = 0.16 + 0.14 * f; o.fill = f;
    } };
  o.step(0, 0); return o;
}
export { mix };
