// What every model with named parts can do, whoever made it: wear the four styles, be drawn by the pen, come apart, answer a touch.
import { T, clamp, mix } from './kit.js';
import { glide, settle, ease } from './core.js';
import { PAPER } from './styles.js';
export const KIND = { ink: 'ink', plan: 'line', real: 'real', xray: 'xray' };

export class Model { // needs: this.app, this.L (looks), this.parts, this.root, this.p, this.low / this.high, sheets(), aim(), spot()
  get s() { return this.store.s; }
  get legend() { return this.app.R.w > 640; }
  rect() { const { R, wide } = this.app; return wide ? { x: R.x + 4, y: R.y + 2, w: R.w - 8, h: R.h - 4 } : { x: 6, y: R.y + 6, w: R.w - 12, h: R.h - 10 }; }
  papers(s = this.s) { const { sheet } = this.app; for (const id of ['ink', 'plan']) s.style === id ? sheet.show(id) : sheet.hide(id); this.crop(PAPER[s.style]); }
  crop(on) { const { W, H, sheet: { r }, space } = this.app, c = space.r.domElement.style; if (r) { c.transition = `clip-path ${on ? 0.25 : 0.6}s`; c.clipPath = on ? `inset(${r.y}px ${W - r.x - r.w}px ${H - r.y - r.h}px ${r.x}px round 16px)` : 'inset(0px 0px 0px 0px round 0px)'; } } // on paper, nothing is drawn past its edge
  resize(w, h) { if (!this.L) return; this.L.size.value.set(w, h); this.sheets(); if (PAPER[this.s.style] && !this.seam) this.crop(true); }
  leave() { this.root.visible = false; this.app.sheet.hide(); this.app.space.r.domElement.style.clipPath = ''; }
  columns() { const { R } = this.app; return PAPER[this.s.style] && (this.s.cam === 'auto' || (this.s.style === 'plan' && this.legend)) ? { l: this.mid - this.reach - 26, r: this.mid + this.reach + 26 } : { l: R.x + R.w / 2 - 330, r: R.x + R.w / 2 + 330 }; }
  frameOf(ids) { const b = new T.Box3(), q = new T.Box3(); for (const id of ids) b.union(q.setFromObject(this.parts[id])); return { x: (b.min.x + b.max.x) / 2, y: (b.min.y + b.max.y) / 2, h: b.max.y - b.min.y, w: b.max.x - b.min.x }; }
  lookOf(s, k) { return s.iso.length && !s.iso.includes(k) ? 'off' : s.look[k] || KIND[s.style]; }
  // the part of a change that every model shares: which look each part wears, and how it gets there
  dressUp(a, b, jump) {
    const P = this.L.parts, change = Object.keys(P).filter(k => this.lookOf(a, k) !== this.lookOf(b, k)), ms = jump ? 500 : 1000; if (a.style !== b.style) return this.restyle(a, b, jump ? 900 : 1700);
    if (change.length > Object.keys(P).length * 0.75 && !b.iso.length && !a.iso.length) return this.sweep(b, change, ms * 1.15); if (change.length) settle('m.all'); return Promise.all(change.map(k => this.wear(k, this.lookOf(b, k), ms * 0.75)));
  }
  sweep(b, keys, ms, f) { const P = this.L.parts, from = Object.fromEntries(keys.map(k => [k, P[k].now])), lo = this.low, hi = this.high; keys.forEach(k => settle('m.' + k)); return glide('m.all', ms, t => { const y = mix(lo, hi, f ? f(t) : ease(t)); for (const k of keys) P[k].set(this.lookOf(b, k), from[k], y); this.seam?.(y); }).then(() => keys.forEach(k => P[k].set(this.lookOf(this.s, k)))); }
  restyle(a, b, ms) { // the seam climbs the model; the paper behind it is cut on the same line
    const { sheet, space } = this.app, on = !!PAPER[b.style], was = !!PAPER[a.style], r = sheet.r; this.app.lights(a.style, b.style, ms * 0.7, true); this.turned = false; if (!was) this.crop(false); if (on) { this.sheets(); this.aim(was ? 0.6 : 0.5); }
    this.seam = y => { const Y = space.at(0, y, 0)[1], top = Y - r.y, low = r.y + r.h - Y; for (const id of ['ink', 'plan']) { if (id === b.style) sheet.show(id, top, 0); else if (id === a.style) sheet.show(id, 0, low); else sheet.hide(id); } };
    let half = false; return this.sweep(b, Object.keys(this.L.parts), ms * (on === was ? 1 : 1.25), t => { if (on && !was) return ease(clamp((t - 0.34) / 0.66, 0, 1)); if (!on && was) { if (t > 0.42 && !half) { half = true; this.aim(1.25); this.crop(false); } return ease(clamp(t / 0.72, 0, 1)); } return ease(t); }).then(() => { this.seam = null; this.papers(); if (!half) this.aim(0.8); });
  }
  dimension(want) { if (this.wantDims === want) return; this.wantDims = want; const d0 = this.p.dims; glide('m.dims', want ? 1900 : 260, t => { this.p.dims = want ? mix(d0, 1, ease(clamp((t - 0.45) / 0.55, 0, 1))) : d0 * (1 - t); }); }
  wear(k, to, ms = 800) { const P = this.L.parts[k], from = P.now; settle('m.' + k); if (from === to) { P.set(to); return Promise.resolve(); } const { min, max } = new T.Box3().setFromObject(this.parts[k]), lo = min.y - 0.1, hi = max.y + 0.1; return glide('m.' + k, ms, t => P.set(to, from, mix(lo, hi, ease(t)))).then(done => { if (done) P.set(to); }); }
  flash(k) { if (!k) return; const P = this.L.parts[k]; glide('m.flash', 750, t => P.glow(0.6 * Math.sin(t * Math.PI))); }
  settleLooks() { settle('m.all'); this.seam = null; for (const k in this.L?.parts || {}) { settle('m.' + k); this.L.parts[k].pen?.draw(1); this.L.parts[k].set(this.lookOf(this.s, k)); } if (this.L) { this.papers(); this.app.far(!PAPER[this.s.style], true); this.app.room(this.s.style); this.wantDims = undefined; } }
  spot(k, q) { const v = new T.Vector3(...q); this.parts[k].localToWorld(v); return this.app.space.at(v.x, v.y, v.z); }
  hit(x, y) { const r = this.app.sheet.r; if (PAPER[this.s.style] && (x < r.x || x > r.x + r.w || y < r.y || y > r.y + r.h)) return null; const h = this.app.space.hit(x, y, this.root); return h ? h.part.name : null; }
  hover(id) { if (this.hot && this.hot !== id) this.L.parts[this.hot].glow(0); this.hot = id; if (id) this.L.parts[id].glow(0.16); }
  pick(id) { this.store.set({ sel: id }, { quiet: true, by: 'out' }); if (id) { const i = this.parts[id].info; this.app.saySoft(`${i.ar}: ${i.note}`); } }
  name_of(id) { return id ? `${id} (${this.parts[id].info.ar})` : ''; }
  slideIn() { const { sheet } = this.app; this.sheets(); sheet.show('ink'); this.crop(true); sheet.k.ink.c.animate([{ transform: 'translateY(108%)' }, { transform: 'none' }], { duration: 620, easing: 'cubic-bezier(.2,.8,.2,1)' }); }
  async pen(turn, keys, ms) { // the drop draws the model itself, part after part
    const P = keys.map(k => this.L.parts[k]), { ink, space } = this.app; P.forEach(p => { p.ink.draw(0); p.set('ink'); }); const total = P.reduce((s, p) => s + p.ink.len, 0), at = v => space.at(v.x, v.y, v.z); let x, y;
    await ink.go(turn, ...at(P[0].ink.at(0))); await turn.tween(ms, t => { let d = t * total; for (const p of P) { const q = clamp(d / p.ink.len, 0, 1); p.ink.draw(q); if (d > 0 && d <= p.ink.len) { const [a, b] = at(p.ink.at(q)); x = x === undefined ? a : mix(x, a, 0.4); y = y === undefined ? b : mix(y, b, 0.4); ink.hold(x, y); } d -= p.ink.len; } });
  }
}
