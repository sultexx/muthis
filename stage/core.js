// One small state per scene. The brain sets a target, the stage animates the difference, undo is the state before.
// Every message carries the turn it belongs to; a message from a turn that was cut off is dropped.

export const STOP = Symbol('stop');
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), mix = (a, b, t) => a + (b - a) * t;
export const ease = t => t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2, easeOut = t => 1 - (1 - t) ** 3;
export const spring = t => t <= 0 ? 0 : t >= 1 ? 1 : 1 - Math.cos(t * 9.4) * Math.exp(-5.2 * t); // a small overshoot
export const calm = matchMedia('(prefers-reduced-motion:reduce)').matches;

// ---- the log: the same lines the real core and stage would send each other ----
const lines = [], seen = new Set(); let seq = 0;
export const onLog = f => { seen.add(f); return lines; };
export function log(way, t, body = {}) {
  const line = { way, v: 1, turn: turnNow ? turnNow.id : 0, seq: ++seq, t, ...body };
  lines.push(line); if (lines.length > 80) lines.shift(); seen.forEach(f => f(line)); return line;
}

// ---- the pace of a lesson: 1 is a teacher at a board ----
export const pace = { v: 1, set(v) { pace.v = clamp(v, 0.5, 2.2); } };

// ---- turns ----
let turnNow = null, turnId = 0;
export class Turn {
  constructor() { turnNow?.cancel(); this.id = ++turnId; this.live = true; this.rate = 1; this.stops = new Set(); turnNow = this; log('in', 'turn.start'); }
  static get now() { return turnNow; }
  check() { if (!this.live) throw STOP; }
  cancel() { if (!this.live) return; this.live = false; for (const f of this.stops) f(); this.stops.clear(); log('in', 'turn.cancel', { turn: this.id }); }
  onStop(f) { this.stops.add(f); return () => this.stops.delete(f); }
  wait(ms) { return new Promise((ok, no) => { if (!this.live) return no(STOP); if (this.fast) return ok(); let left = calm ? 0 : ms, last = performance.now(); const off = this.onStop(() => { clearTimeout(id); no(STOP); }); let id; const step = () => { const now = performance.now(); left -= (now - last) * this.rate * pace.v; last = now; if (left <= 1) { off(); ok(); } else id = setTimeout(step, Math.max(4, Math.min(left / (this.rate * pace.v), 60))); }; step(); }); }
  tween(ms, f) { return new Promise((ok, no) => { if (!this.live) return no(STOP); if (this.fast) { f(1); return ok(); } let t = 0, last = performance.now(), id; const off = this.onStop(() => { cancelAnimationFrame(id); no(STOP); }); const step = now => { t = calm ? 1 : Math.min(1, t + Math.max(0, now - last) * this.rate * pace.v / ms); last = now; f(t); if (t < 1) id = requestAnimationFrame(step); else { off(); ok(); } }; id = requestAnimationFrame(step); }); }
}
// A panel supplies a demand-driven clock so a cut can complete all finite transitions.
export let animate = fn=>requestAnimationFrame(fn);
export function driveTransitions(queue) { animate=queue; }
const running = new Map();
export function glide(key, ms, f) {
  running.get(key)?.(); if (turnNow?.fast) ms = Math.min(ms, 90); let on = true, t = 0, last = performance.now();
  return new Promise(ok => { const end = done => { on = false; if (running.get(key) === stop) running.delete(key); ok(done); }, stop = () => end(false); running.set(key, stop);
    const step = now => { if (!on) return; t = calm ? 1 : Math.min(1, t + Math.max(0, now - last) / ms); last = now; f(t); t < 1 ? animate(step) : end(true); }; animate(step); });
}
export const settle = key => running.get(key)?.();

// ---- the state ----
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
export class Store {
  // schema: { key: {num:[min,max]} | {one:[...]} | {ids:[...]} | {map:[ids], one:[...]} | {flag:true} }
  constructor(name, schema, first, sync) { Object.assign(this, { name, schema, sync, s: structuredClone(first), first, past: [], future: [] }); }
  clean(patch) {
    const ok = {}, dropped = [];
    for (const k in patch) {
      const r = Object.hasOwn(this.schema, k) && this.schema[k], v = patch[k]; if (!r) { dropped.push(k); continue; }
      if (r.num) {
        if (!Number.isFinite(v)) { dropped.push(k); continue; }
        ok[k] = clamp(r.integer ? Math.round(v) : v, ...r.num);
        if (ok[k] !== v) dropped.push(`${k}: ${v} -> ${ok[k]}`);
      }
      else if (r.flag) { if (typeof v === 'boolean') ok[k] = v; else dropped.push(k); }
      else if (r.map) { const m = {}; for (const id in v || {}) r.map.includes(id) && r.one.includes(v[id]) ? m[id] = v[id] : dropped.push(k + '.' + id); ok[k] = m; }
      else if (r.ids) { const l = (Array.isArray(v) ? v : v ? [v] : []).filter(id => r.ids.includes(id) || (dropped.push(k + ':' + id), false)); ok[k] = r.single ? l[0] ?? null : l; }
      else if (r.one) r.one.includes(v) ? ok[k] = v : dropped.push(k);
    }
    return { ok, dropped };
  }
  set(patch, { quiet = false, by = 'in' } = {}) {
    const { ok, dropped } = this.clean(patch), next = { ...this.s, ...ok }, prev = this.s;
    log(by, 'scene.set', { scene: this.name, set: ok, ...(dropped.length ? { dropped } : {}) });
    if (same(prev, next)) return Promise.resolve();
    if (!quiet) { this.past.push(prev); this.future = []; if (this.past.length > 60) this.past.shift(); }
    this.s = next; return Promise.resolve(this.sync(prev, next));
  }
  undo() { if (!this.past.length) return null; const prev = this.s; this.future.push(prev); this.s = this.past.pop(); log('in', 'undo', { scene: this.name }); this.sync(prev, this.s, true); return this.s; }
  redo() { if (!this.future.length) return null; const prev = this.s; this.past.push(prev); this.s = this.future.pop(); log('in', 'redo', { scene: this.name }); this.sync(prev, this.s, true); return this.s; }
  reset() { this.past = []; this.future = []; this.s = structuredClone(this.first); }
}
