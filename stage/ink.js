// The ink layer: strokes with a hand's pressure, handwriting, highlighter, arrows, and the drop that draws them.
// A stroke lives in a space ("screen", or a plane inside the 3D scene), so it stays on what it was drawn on.
import { glyph, layout } from './glyphs.js';
import { clamp, mix, ease, calm } from './core.js';
const TAU = Math.PI * 2, HAND = '"Playpen Sans Arabic","Segoe Print",cursive';

export class Ink {
  constructor(canvas) {
    this.c = canvas; this.x = canvas.getContext('2d'); this.items = []; this.dirty = true; this.spaces = { screen: { map: p => p, k: () => 1 } }; this.over = new Set();
    this.pen = { x: -60, y: -60, tx: -60, ty: -60, on: 0, want: 0, a: -0.7, held: 0, mood: 'rest', level: 0 }; this.trail = []; this.rings = [];
  }
  size(w, h, d) { this.w = w; this.h = h; this.d = d; this.c.width = Math.round(w * d); this.c.height = Math.round(h * d); this.dirty = true; }
  space(name, s) { this.spaces[name] = s; this.dirty = true; }

  // ---- making marks ----
  smooth(pts) { // a curve through the points; a third value on a point keeps it sharp
    const out = [], cut = [0]; pts.forEach((p, i) => { if (p[2] && i && i < pts.length - 1) cut.push(i); }); cut.push(pts.length - 1);
    for (let c = 0; c < cut.length - 1; c++) {
      const s = pts.slice(cut[c], cut[c + 1] + 1), n = s.length;
      for (let i = 0; i < n - 1; i++) {
        const a = s[Math.max(0, i - 1)], b = s[i], d = s[i + 1], e = s[Math.min(n - 1, i + 2)], m = n === 2 ? 5 : 7;
        for (let j = 0; j < m; j++) { const t = j / m, f = q => 0.5 * (2 * b[q] + (d[q] - a[q]) * t + (2 * a[q] - 5 * b[q] + 4 * d[q] - e[q]) * t * t + (3 * b[q] - a[q] - 3 * d[q] + e[q]) * t ** 3); out.push([f(0), f(1)]); }
      }
    }
    out.push(pts[pts.length - 1].slice(0, 2)); return out;
  }
  stroke(pts, o = {}) {
    const p = o.raw ? pts : this.smooth(pts), at = [0]; for (let i = 1; i < p.length; i++) at.push(at[i - 1] + Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]));
    const it = { kind: 'stroke', space: 'screen', color: '#f2380a', w: 6, a: 1, p: 0, group: '', ...o, pts: p, at, len: at[at.length - 1] || 0.001, seed: Math.random() * 9 }; this.items.push(it); return it;
  }
  text(str, x, y, o = {}) { const it = { kind: 'text', space: 'screen', color: '#f2380a', size: 28, a: 1, p: 0, group: '', align: 'right', str, x, y, len: str.length * (o.size || 28) * 0.42, ...o }; this.items.push(it); return it; }
  math(tokens, x, y, size, o = {}) { // one line of an equation, sign by sign
    const l = layout(tokens, { color: o.color || '#12272b', id: o.id }), items = [], x0 = o.align === 'mid' ? x - l.w * size / 2 : o.align === 'right' ? x - l.w * size : x;
    for (const m of l.marks) {
      const j = m.bar ? 0 : (Math.random() - 0.5) * 0.07, k = m.s * size * (m.bar ? 1 : 1 + (Math.random() - 0.5) * 0.06), dy = m.bar ? 0 : (Math.random() - 0.5) * 0.04 * size;
      for (const s of m.strokes) items.push(this.stroke(s.map(([a, b, c]) => { const u = a * k, v = b * k; return [x0 + m.x * size + u - v * j, y - m.y * size - v - u * j + dy, c]; }), { space: 'screen', ...o, color: m.color || o.color || '#12272b', w: size * (o.bold || 0.142) * Math.max(0.74, Math.min(1, m.s)), id: m.id, pen: true, taper: 0.35, hand: size * m.s }));
    }
    items.w = l.w * size; items.x = x0; items.up = l.up * size; items.down = l.down * size; return items;
  }
  ring(r, o = {}) { if (!r) return null; const cx = r.x + r.w / 2, cy = r.y + r.h / 2, a = r.w / 2 + (o.pad ?? 12), b = r.h / 2 + (o.pad ?? 12) * 0.8, p = []; for (let i = 0; i <= 26; i++) { const t = -2.2 + i / 24 * TAU, q = 1 + 0.03 * Math.sin(t * 2 + 1) + i * 0.0022; p.push([cx + Math.cos(t) * a * q, cy + Math.sin(t) * b * q]); } return this.stroke(p, o); }
  arrow(pts, o = {}) { const s = this.stroke(pts, o), n = s.pts, b = n[n.length - 1], a = n[Math.max(0, n.length - 6)], t = Math.atan2(b[1] - a[1], b[0] - a[0]), h = o.head || o.w * 3.4, f = d => [b[0] - Math.cos(t + d) * h, b[1] - Math.sin(t + d) * h]; return [s, this.stroke([f(0.5), [...b, 1], f(-0.5)], o)]; }

  // ---- drawing them over time: one hand, at a speed an eye can follow. It slows into corners' ends and lifts between strokes. ----
  beat(it) { // how long one stroke takes, in ms
    const k = this.unit(it), px = it.len * k; if (it.kind === 'text') return 200 + px / 0.17; const h = (it.hand || 0) * k; return h ? 62 + px / (h * 0.0105) : 120 + px / 0.56;
  }
  async draw(turn, list, { ms, pen = true, speed = 1 } = {}) {
    list = [].concat(list).flat(9).filter(Boolean); if (!list.length) return; const plan = []; let run = 0, end = null;
    for (const it of list) { const a = this.point(it, 0), gap = end ? Math.hypot(a[0] - end[0], a[1] - end[1]) : 0, hop = end ? clamp(26 + gap * 0.7, 40, 340) : 0; plan.push({ it, from: run, a: run + hop, b: run += hop + this.beat(it) / speed, up: end, dn: a, gap }); end = this.point(it, 1); }
    if (pen) await this.go(turn, ...this.point(list[0], 0));
    await turn.tween(ms ?? clamp(run, 200, 26000), t => {
      const d = t * run; for (const q of plan) { const u = clamp((d - q.a) / (q.b - q.a), 0, 1), p = u * 0.45 + u * u * (3 - 2 * u) * 0.55; if (p !== q.it.p) { q.it.p = p; if (pen && u < 1 && u > 0) this.hold(...this.point(q.it, p)); } else if (pen && q.up && d >= q.from && d < q.a) { const w = ease((d - q.from) / (q.a - q.from)), h = Math.sin(w * Math.PI) * Math.min(16, q.gap * 0.12); this.hold(mix(q.up[0], q.dn[0], w), mix(q.up[1], q.dn[1], w) - h); } } this.dirty = true;
    });
    list.forEach(it => { it.p = 1; }); if (pen) this.hold(...this.point(list[list.length - 1], 1)); this.dirty = true;
  }
  unit(it) { return this.spaces[it.space].k(it.kind === 'text' ? [it.x, it.y] : it.pts[0]); }
  point(it, p) {
    const s = this.spaces[it.space]; if (it.kind === 'text') { const w = this.measure(it), left = it.align === 'right' ? it.x - w : it.align === 'mid' ? it.x - w / 2 : it.x, rtl = /[\u0600-\u06ff]/.test(it.str); return s.map([rtl ? left + w * (1 - p) : left + w * p, it.y - it.size * 0.2]); }
    const d = p * it.len; let i = 1; while (i < it.at.length - 1 && it.at[i] < d) i++; const a = it.at[i - 1], b = it.at[i] || 1, t = clamp((d - a) / ((b - a) || 1), 0, 1); return s.map([mix(it.pts[i - 1][0], it.pts[i][0], t), mix(it.pts[i - 1][1], it.pts[i][1], t)]);
  }
  measure(it) { this.x.save(); this.x.setTransform(1, 0, 0, 1, 0, 0); this.x.font = `${it.weight || 700} 100px ${HAND}`; const w = this.x.measureText(it.str).width * it.size / 100; this.x.restore(); return w; }
  show(list) { [].concat(list).flat(9).forEach(it => { it.p = 1; it.a = 1; }); this.dirty = true; }
  of(test) { return this.items.filter(typeof test === 'function' ? test : it => it.group === test || it.group.startsWith(test + '.')); }
  async erase(test, ms = 260) { const l = this.of(test); if (!l.length) return; const a0 = l.map(i => i.a), t0 = performance.now(); l.forEach(i => { i.dying = true; }); await new Promise(ok => { const f = now => { const t = calm ? 1 : clamp((now - t0) / ms, 0, 1); l.forEach((it, i) => { it.a = a0[i] * (1 - t); }); this.dirty = true; t < 1 ? requestAnimationFrame(f) : ok(); }; requestAnimationFrame(f); }); this.items = this.items.filter(i => !l.includes(i)); this.dirty = true; }
  drop(test) { const l = new Set(this.of(test)); this.items = this.items.filter(i => !l.has(i)); this.dirty = true; }
  clear() { this.items = []; this.rings = []; this.dirty = true; }

  // ---- the pen ----
  land(x, y) { const p = this.pen; if (p.on < 0.06) { p.x = x + 34; p.y = y + 46; this.trail = []; } this.busy = performance.now(); }
  async go(turn, x, y) { this.land(x, y); const p = this.pen; p.want = 1; const far = Math.hypot(x - p.x, y - p.y); p.tx = x; p.ty = y; this.dirty = true; if (far > 24) await turn.wait(clamp(far * 0.62, 90, 420)); }
  hold(x, y) { this.busy = performance.now(); const p = this.pen; p.x = p.tx = x; p.y = p.ty = y; p.held = 2; p.want = 1; }
  at(x, y) { this.land(x, y); const p = this.pen; p.tx = x; p.ty = y; p.want = 1; this.dirty = true; }
  tap(x, y, color) { this.rings.push({ x, y, t: 0, color: color || '255,96,40' }); this.dirty = true; }
  rest() { this.pen.want = 0; this.dirty = true; }

  // ---- painting ----
  paint(it) {
    const g = this.x, s = this.spaces[it.space]; if (it.a <= 0.003 || it.p <= 0) return; g.globalAlpha = it.a * (it.alpha ?? 1);
    if (it.kind === 'text') {
      const o = s.map([it.x, it.y]), k = s.k([it.x, it.y]), w = this.measure(it) * k, h = it.size * k, rtl = /[\u0600-\u06ff]/.test(it.str), left = it.align === 'right' ? -w : it.align === 'mid' ? -w / 2 : 0;
      g.save(); g.translate(...o); g.rotate(it.turn || 0); if (it.p < 1) { g.beginPath(); rtl ? g.rect(left + w * (1 - it.p), -h * 1.5, w * it.p + h, h * 2.4) : g.rect(left - h, -h * 1.5, w * it.p + h, h * 2.4); g.clip(); }
      g.font = `${it.weight || 700} ${h}px ${HAND}`; g.textAlign = 'left'; g.direction = rtl ? 'rtl' : 'ltr'; g.fillStyle = it.color; if (it.glow) { g.shadowColor = it.glow; g.shadowBlur = 10; } g.fillText(it.str, left, 0); g.restore(); return;
    }
    const d = it.p * it.len, n = it.pts, q = []; let i = 0; while (i < n.length && it.at[i] <= d) { q.push(s.map(n[i])); i++; }
    if (i < n.length && i) { const t = (d - it.at[i - 1]) / ((it.at[i] - it.at[i - 1]) || 1); q.push(s.map([mix(n[i - 1][0], n[i][0], t), mix(n[i - 1][1], n[i][1], t)])); }
    const k = s.k(n[0]), base = it.w * k / 2; g.fillStyle = g.strokeStyle = it.color; g.lineCap = g.lineJoin = 'round'; if (it.mult) g.globalCompositeOperation = 'multiply';
    if (q.length < 2 || it.len * k < 2) { g.beginPath(); g.arc(q[0][0], q[0][1], base * 1.15, 0, TAU); g.fill(); g.globalCompositeOperation = 'source-over'; return; }
    if (it.flat) { g.lineWidth = base * 2; if (it.dash) { g.setLineDash(it.dash.map(v => v * k)); g.lineDashOffset = -(it.move || 0) * k; } g.lineCap = it.dash || it.butt ? 'butt' : 'round'; g.beginPath(); q.forEach((p, j) => j ? g.lineTo(...p) : g.moveTo(...p)); g.stroke(); g.setLineDash([]); g.globalCompositeOperation = 'source-over'; return; }
    const L = [], R = [], m = q.length, taper = it.taper ?? 0.5; let thin = 1e9;
    for (let j = 0; j < m; j++) {
      const a = q[Math.max(0, j - 1)], b = q[Math.min(m - 1, j + 1)], dx = b[0] - a[0], dy = b[1] - a[1], l = Math.hypot(dx, dy) || 1, u = (it.at[Math.min(j, it.at.length - 1)] || 0) / it.len;
      const r = base * (1 - taper + taper * Math.min(1, u * 8 + 0.25, (1 - u) * 9 + 0.3)) * (1 + 0.13 * Math.sin(u * 17 + it.seed) * Math.sin(u * 5.3 + it.seed * 2)); thin = Math.min(thin, r);
      L.push([q[j][0] - dy / l * r, q[j][1] + dx / l * r]); R.push([q[j][0] + dy / l * r, q[j][1] - dx / l * r]);
    }
    if (it.halo) { g.save(); g.strokeStyle = it.halo; g.lineWidth = base * 2 + 5; g.beginPath(); q.forEach((p, j) => j ? g.lineTo(...p) : g.moveTo(...p)); g.stroke(); g.restore(); }
    g.beginPath(); L.forEach((p, j) => j ? g.lineTo(...p) : g.moveTo(...p)); for (let j = m - 1; j >= 0; j--) g.lineTo(...R[j]); g.closePath(); g.fill();
    g.lineWidth = Math.max(0.6, thin * 1.8); g.beginPath(); q.forEach((p, j) => j ? g.lineTo(...p) : g.moveTo(...p)); g.stroke(); g.globalCompositeOperation = 'source-over';
  }
  dropShape(px, py, a, s, p) {
    const g = this.x; g.save(); g.translate(px, py); g.rotate(a); g.scale(s, s);
    if (p.mood === 'listen') { const b = 1 + 0.08 * Math.sin(performance.now() / 130) + p.level * 0.5; g.strokeStyle = 'rgba(255,120,70,.55)'; g.lineWidth = 3; for (const r of [27, 36]) { g.beginPath(); g.arc(0, 32, r * b, 0, TAU); g.stroke(); } }
    const body = () => { g.beginPath(); g.moveTo(0, 0); g.bezierCurveTo(5, 13, 18, 19, 18, 34); g.arc(0, 34, 18, 0, Math.PI); g.bezierCurveTo(-18, 19, -5, 13, 0, 0); g.closePath(); };
    g.save(); g.shadowColor = 'rgba(6,20,26,.45)'; g.shadowBlur = 12 * this.d; g.shadowOffsetY = 5 * this.d; body(); g.lineWidth = 5.5; g.strokeStyle = '#fff'; g.stroke(); g.restore();
    const f = g.createRadialGradient(-6, 26, 2, 0, 34, 26); f.addColorStop(0, '#ffb48a'); f.addColorStop(0.35, '#ff6a33'); f.addColorStop(0.75, '#ee3a08'); f.addColorStop(1, '#a81c02'); body(); g.fillStyle = f; g.fill(); g.clip();
    g.fillStyle = 'rgba(255,190,150,.5)'; g.beginPath(); g.ellipse(4, 47, 12, 4.5, 0, 0, TAU); g.fill();
    if (p.mood === 'think') { const t = performance.now() / 420; g.fillStyle = 'rgba(255,255,255,.9)'; for (let i = 0; i < 3; i++) { g.beginPath(); g.arc(Math.cos(t + i * TAU / 3) * 7, 35 + Math.sin(t + i * TAU / 3) * 7, 2.6, 0, TAU); g.fill(); } }
    g.restore(); g.save(); g.translate(px, py); g.rotate(a); g.scale(s, s); g.fillStyle = 'rgba(255,255,255,.86)'; g.beginPath(); g.ellipse(-7.5, 29, 3.1, 7.4, 0.28, 0, TAU); g.fill(); g.restore();
  }
  frame() {
    const p = this.pen; if (p.want && p.mood === 'rest' && performance.now() - this.busy > 1300) p.want = 0; const moving = p.mood !== 'rest' || p.held || Math.abs(p.want - p.on) > 0.01 || Math.hypot(p.tx - p.x, p.ty - p.y) > 0.3 || this.rings.length || this.trail.some((q, i, a) => i && (q[0] !== a[0][0] || q[1] !== a[0][1])) || this.over.size;
    if (!this.dirty && !moving) return; this.dirty = false;
    const g = this.x, d = this.d; g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, this.w, this.h);
    const spaces = {}; for (const it of this.items) (spaces[it.space] ??= []).push(it);
    for (const n in spaces) { const s = this.spaces[n]; g.save(); if (s.a !== undefined) g.globalAlpha = s.a; if (s.clip) { const c = s.clip(); if (c) { g.beginPath(); c.forEach((q, i) => i ? g.lineTo(...q) : g.moveTo(...q)); g.closePath(); g.clip(); } } if (s.a === undefined || s.a > 0.01) for (const z of [0, 1]) for (const it of spaces[n]) if (!!it.under === !z) this.paint(it); g.restore(); g.globalAlpha = 1; }
    for (const f of this.over) f(g);
    const ox = p.x, oy = p.y; if (!p.held) { p.x += (p.tx - p.x) * 0.2; p.y += (p.ty - p.y) * 0.2; } else p.held--;
    p.on += (p.want - p.on) * 0.2; const vx = p.x - ox, vy = p.y - oy, v = Math.hypot(vx, vy); this.trail.push([p.x, p.y]); if (this.trail.length > 12) this.trail.shift(); for (let i = this.trail.length - 1, d = 0; i > 0; i--) { d += Math.hypot(this.trail[i][0] - this.trail[i - 1][0], this.trail[i][1] - this.trail[i - 1][1]); if (d > 120) { this.trail.splice(0, i); break; } }
    this.rings = this.rings.filter(r => (r.t += 0.035) < 1); for (const r of this.rings) { g.strokeStyle = `rgba(${r.color},${1 - r.t})`; g.lineWidth = 3.5 * (1 - r.t) + 0.6; g.beginPath(); g.arc(r.x, r.y, 6 + 30 * r.t, 0, TAU); g.stroke(); }
    if (p.on > 0.02) {
      g.lineCap = 'round'; for (let i = 1; i < this.trail.length; i++) { const u = i / this.trail.length, a = this.trail[i - 1], b = this.trail[i]; if (Math.hypot(b[0] - a[0], b[1] - a[1]) < 0.4) continue; g.strokeStyle = `rgba(255,140,90,${0.42 * u * p.on})`; g.lineWidth = 9 * u; g.beginPath(); g.moveTo(...a); g.lineTo(...b); g.stroke(); }
      const aim = v > 5 ? Math.atan2(vx, -vy) : -0.7, q = Math.atan2(Math.sin(aim - p.a), Math.cos(aim - p.a)); p.a += q * 0.14; this.dropShape(p.x, p.y, p.a, p.on * (this.penSize || 0.62), p);
    }
  }
}
