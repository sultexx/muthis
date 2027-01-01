// The body of Mut'his: one outline that becomes other outlines. Every form has the same number of
// points, starts at its top and runs clockwise, so any form can turn into any other.
const N = 96, NS = 'http://www.w3.org/2000/svg';
const FORMS = {
  drop: 'M0 -54 C5 -36 37 -16 37 13 A37 37 0 0 1 -37 13 C-37 -16 -5 -36 0 -54Z',
  lens: 'M-5 -41 A35 35 0 0 1 22 16 L43 37 A8.5 8.5 0 0 1 31 49 L10 28 A35 35 0 1 1 -5 -41Z',
  box: 'M0 -33 H29 Q38 -33 38 -24 V25 Q38 34 29 34 H-29 Q-38 34 -38 25 V-24 Q-38 -33 -29 -33Z',
  page: 'M0 -43 H11 L32 -22 V35 Q32 43 24 43 H-24 Q-32 43 -32 35 V-35 Q-32 -43 -24 -43Z',
  eye: 'M0 -28 C23 -28 42 -9 49 0 C42 9 23 28 0 28 C-23 28 -42 9 -49 0 C-42 -9 -23 -28 0 -28Z',
  cube: 'M0 -42 L36 -21 V21 L0 42 L-36 21 V-21Z',
  puddle: 'M0 -2 C13 -2 20 8 33 13 C55 20 53 36 31 37 L-31 37 C-53 36 -55 20 -33 13 C-20 8 -13 -2 0 -2Z',
};
const el = (tag, attrs = {}, parent) => {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  parent?.append(e);
  return e;
};
const POINTS = {};
for (const name in FORMS) {
  const p = el('path', { d: FORMS[name] }), L = p.getTotalLength();
  POINTS[name] = Array.from({ length: N }, (_, i) => { const q = p.getPointAtLength(L * i / N); return [q.x, q.y]; });
}
const outline = pts => 'M' + pts.map(p => p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join('L') + 'Z';

// What each state looks like. `form` is the body, `show` the detail inside it.
const LOOK = {
  idle: { form: 'drop', show: 'face', lids: .22 }, listening: { form: 'drop', show: 'face', ripple: 1.5, sx: 1.09, sy: .94 },
  thinking: { form: 'drop', show: 'face', ink: 1, gaze: [3, -5] }, speaking: { form: 'drop', show: 'face', pulse: 1 },
  pointing: { form: 'drop', show: 'face' }, search: { form: 'lens', show: 'lens' }, run: { form: 'box', show: 'box' },
  read: { form: 'page', show: 'page' }, look: { form: 'eye', show: 'eye' }, build: { form: 'cube', show: 'cube' },
  open: { form: 'page', show: 'open' },
  trouble: { form: 'puddle', show: 'flat', lids: .5 },
};
let serial = 0;

export class Drop {
  constructor(parent, { x = 0, y = 0, scale = 1 } = {}) {
    Object.assign(this, { x, y, scale, tx: x, ty: y, vx: 0, vy: 0, turn: 0, turnTo: 0, t: 0, state: 'idle' });
    this.pts = POINTS.drop.map(p => [...p]); this.vel = this.pts.map(() => [0, 0]);
    this.amount = {}; this.level = 0; this.lid = 1; this.born = 1; this.mix = { ripple: 0, ink: 0, pulse: 0, sx: 1, sy: 1, gx: 0, gy: 0 };
    const id = 'body' + ++serial;
    this.trail = el('g', { fill: '#f2380a' }, parent); this.wet = [];
    this.g = el('g', { 'data-body': '' }, parent);
    this.edge = el('path', { fill: 'none', stroke: '#0a1c1f', 'stroke-opacity': .22, 'stroke-width': 11, 'stroke-linejoin': 'round' }, this.g);
    this.rim = el('path', { fill: '#fff', stroke: '#fff', 'stroke-width': 7, 'stroke-linejoin': 'round' }, this.g);
    this.clip = el('path', {}, el('clipPath', { id }, this.g));
    const inside = el('g', { 'clip-path': `url(#${id})` }, this.g);
    el('rect', { x: -70, y: -70, width: 140, height: 140, fill: '#f2380a' }, inside);
    this.shade = el('path', { d: 'M-60 70 V22 Q-20 52 60 -6 V70Z', fill: '#d92c02' }, inside);
    this.fluid = el('path', { fill: '#12272b' }, inside);
    this.part = {}; for (const k of ['nib', 'face', 'flat', 'lens', 'box', 'page', 'open', 'eye', 'cube']) this.part[k] = el('g', { opacity: 0 }, inside);
    const p = this.part, ink = '#12272b';
    // The tip is a nib in ink, so the drop is already a pen before it writes.
    this.tip = el('g', {}, inside);
    el('path', { d: 'M0 -58 C4 -42 12 -34 21 -25 Q0 -12 -21 -25 C-12 -34 -4 -42 0 -58Z', fill: ink }, this.tip);
    el('path', { d: 'M0 -50 V-31', stroke: '#fff', 'stroke-width': 1.8, 'stroke-linecap': 'round' }, this.tip);
    el('circle', { cx: 0, cy: -28, r: 2.8, fill: '#fff' }, this.tip);
    this.eyes = el('g', {}, p.face);
    for (const s of [-1, 1]) el('rect', { x: s * 12 - 4.6, y: 3, width: 9.2, height: 17, rx: 4.6, fill: '#fff' }, this.eyes);
    for (const s of [-1, 1]) el('rect', { x: s * 13 - 5, y: 23, width: 10, height: 4, rx: 2, fill: '#fff' }, p.flat);
    el('circle', { cx: -5, cy: -6, r: 24, fill: '#fff' }, p.lens);
    this.rows = [0, 1, 2].map(i => el('rect', { x: -19, y: -17 + i * 10, height: 4.6, rx: 2.3, fill: i ? '#9bb3b3' : '#097e75' }, p.lens));
    el('rect', { x: -31, y: -26, width: 62, height: 53, rx: 5, fill: ink }, p.box);
    el('path', { d: 'M-23 -17 L-16 -11 L-23 -5', fill: 'none', stroke: '#fff', 'stroke-width': 3.6, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }, p.box);
    this.cursor = el('rect', { x: -11, y: -9, width: 11, height: 3.6, rx: 1.8, fill: '#fff' }, p.box);
    this.code = [0, 1, 2].map(i => el('rect', { x: -23, y: 3 + i * 7.5, height: 3.6, rx: 1.8, fill: ['#5fd0c4', '#fff', '#ff9a76'][i] }, p.box));
    el('path', { d: 'M11 -43 V-29 Q11 -22 18 -22 H32Z', fill: '#ffd9cc' }, p.page);
    for (let i = 0; i < 5; i++) el('rect', { x: i % 2 ? -14 : -22, y: -13 + i * 10, width: i % 2 ? 36 : 44, height: 4.4, rx: 2.2, fill: '#fff' }, p.page);
    this.scan = el('rect', { x: -32, width: 64, height: 13, fill: ink, opacity: .34 }, p.page);
    el('path', { d:'M11 -43 V-22 H32 M-23 -22 H4 M-23 -13 H-7 M-23 25 H-5', fill:'none', stroke:'#fff', 'stroke-width':4 }, p.open);
    el('path', { d:'M6 17 L23 32', stroke:ink, 'stroke-width':8, 'stroke-linecap':'round' }, p.open);
    el('circle', { cx:-4, cy:7, r:16, stroke:ink, 'stroke-width':5, fill:'#fff' }, p.open);
    el('path', { d:'M-12 4 H4 M-12 10 H-1', stroke:'#097e75', 'stroke-width':3 }, p.open);
    el('path', { d: FORMS.eye, transform: 'scale(.78 .74)', fill: '#fff' }, p.eye);
    this.iris = el('g', {}, p.eye); el('circle', { r: 14, fill: ink }, this.iris); el('circle', { cx: 4.5, cy: -4.5, r: 4, fill: '#fff' }, this.iris);
    el('path', { d: 'M-36 -21 L0 0 L36 -21 V21 L0 42 L-36 21Z', fill: '#d92c02' }, p.cube); el('path', { d: 'M0 0 L36 -21 V21 L0 42Z', fill: '#a82103' }, p.cube);
    this.gear = el('path', { fill: 'none', stroke: '#fff', 'stroke-width': 3, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }, p.cube);
    this.beads = Array.from({ length: 9 }, (_, i) => ({ e: el('circle', { r: 0, fill: '#f2380a' }, this.g), a: i * 2.4, r: 3 + (i * 7 % 5) }));
  }
  set(state) { if (LOOK[state]) this.state = state; return this; }
  go(x, y) { this.tx = x; this.ty = y; return this; }
  // The tip of the nib touches (x, y). Nothing but the pen may move it while it writes.
  write(x, y, angle = -.72) {
    this.turnTo = angle; this.pen = [x, y];
    const a = this.turn, r = 57 * this.scale;
    this.tx = x - Math.sin(a) * r; this.ty = y + Math.cos(a) * r;
  }
  lift() { this.pen = null; this.turnTo = 0; }
  burst() { this.born = 0; }
  jump() { this.x = this.tx; this.y = this.ty; this.vx = this.vy = 0; this.turn = this.turnTo; this.pts = POINTS[LOOK[this.state].form].map(p => [...p]); }

  step(dt, pose) {
    dt = Math.min(dt, .034); this.t += dt;
    const L = LOOK[this.state], t = this.t, ease = k => 1 - Math.exp(-dt * k), m = this.mix;
    // Slide: a soft spring, a little too fast, so it overshoots like a drop on wet glass.
    if (pose) {
      Object.assign(this, pose);
    } else {
      const stiff = this.pen ? 900 : 74, damp = this.pen ? 52 : 12.5;
      this.vx += ((this.tx - this.x) * stiff - this.vx * damp) * dt; this.vy += ((this.ty - this.y) * stiff - this.vy * damp) * dt;
      this.x += this.vx * dt; this.y += this.vy * dt;
      this.turn += (this.turnTo - this.turn) * ease(this.pen ? 16 : 11);
    }
    const speed = Math.hypot(this.vx, this.vy), pull = this.pen ? 0 : Math.min(.34, speed / 2600), dir = Math.atan2(this.vy, this.vx);
    const gaze = speed > 60 ? [6 * Math.cos(dir), 5 * Math.sin(dir)] : pose?.gaze || L.gaze || [0, 0];
    for (const [k, v] of [['ripple', (L.ripple || 0) * this.level], ['ink', L.ink || 0], ['pulse', L.pulse || 0], ['sx', L.sx || 1], ['sy', L.sy || 1],
      ['gx', gaze[0]], ['gy', gaze[1]]]) m[k] += (v - m[k]) * ease(9);
    this.born += (1 - this.born) * ease(pose ? 7 : 3.4);
    if (this.born > .99) this.born = 1;
    const goal = POINTS[L.form], out = [];
    for (let i = 0; i < N; i++) {
      const p = this.pts[i], v = this.vel[i];
      for (const j of [0, 1]) { v[j] += ((goal[i][j] - p[j]) * 230 - v[j] * 21) * dt; p[j] += v[j] * dt; }
      const a = i / N * Math.PI * 2, low = Math.min(1, Math.max(0, (p[1] + 34) / 40));
      const w = low * (m.ripple * (Math.sin(a * 5 + t * 9) + .6 * Math.sin(a * 8 - t * 13)) + m.pulse * 2.1 * Math.sin(t * 11) * (.6 + .4 * Math.sin(t * 3.7)));
      const h = Math.hypot(p[0], p[1]) || 1;
      out.push([p[0] * (1 + w / h) * m.sx, p[1] * (1 + w / h) * m.sy]);
    }
    if (pose?.pen) { out[0] = [0, -54]; this.born = 1; }
    const d = outline(out); for (const e of [this.edge, this.rim, this.clip]) e.setAttribute('d', d);
    const deg = 180 / Math.PI, s = this.scale * (.15 + .85 * this.born);
    this.g.setAttribute('transform', `translate(${this.x.toFixed(2)} ${this.y.toFixed(2)}) rotate(${(dir * deg).toFixed(1)}) scale(${(1 + pull + (pose?.squeeze||0)).toFixed(3)} ${(1 - pull * .55 - (pose?.squeeze||0)).toFixed(3)}) rotate(${((this.turn - dir) * deg).toFixed(1)}) scale(${s.toFixed(3)})`);
    for (const k in this.part) { const on = L.show === k && !(k === 'face' && this.pen), a = this.amount[k] = (this.amount[k] || 0) + (on - (this.amount[k] || 0)) * ease(on ? 9 : 22); this.part[k].setAttribute('opacity', a.toFixed(3)); }
    const nib = this.nib = (this.nib ?? 1) + ((L.form === 'drop') - (this.nib ?? 1)) * ease(14); this.tip.setAttribute('opacity', nib.toFixed(3));
    this.shade.setAttribute('opacity', (1 - (this.amount.cube || 0)).toFixed(2));
    // Thinking: ink rises inside. Eyes stay readable above it.
    const top = 52 - 39 * m.ink * (.85 + .15 * Math.sin(t * 2.1));
    let f = 'M-60 70 L-60 ' + top; for (let x = -60; x <= 60; x += 6) f += `L${x} ${(top + Math.sin(x / 11 + t * 5) * 3.4 * m.ink).toFixed(1)}`;
    this.fluid.setAttribute('d', f + 'L60 70Z'); this.fluid.setAttribute('opacity', m.ink > .02 ? 1 : 0);
    const blink = pose?.blink ?? ((t % 3.9) > 3.76 ? .1 : 1); this.lid += ((L.lids || 1) * blink - this.lid) * ease(30);
    this.eyes.setAttribute('transform', `translate(${m.gx.toFixed(1)} ${(m.gy + 11.5).toFixed(1)}) scale(1 ${this.lid.toFixed(2)}) translate(0 -11.5)`);
    const open=pose?.open??1;
    this.eyes.firstChild.setAttribute('transform',`translate(0 11.5) scale(1 ${open*(1-.68*(pose?.squint||0))}) translate(0 -11.5)`);
    this.eyes.lastChild.setAttribute('transform',`translate(0 11.5) scale(1 ${open}) translate(0 -11.5)`);
    this.tip.setAttribute('transform',`rotate(${(pose?.wave||0)*23} 0 -24)`);
    this.rows.forEach((r, i) => r.setAttribute('width', (28 * Math.min(1, Math.max(.15, ((t * 1.1 + i * .3) % 1.6)))).toFixed(1)));
    this.code.forEach((r, i) => r.setAttribute('width', ([30, 42, 22][i] * Math.min(1, Math.max(0, (t * 1.5 % 2.6) - i * .5))).toFixed(1)));
    this.cursor.setAttribute('opacity', t * 2 % 1 > .5 ? 1 : 0); this.scan.setAttribute('y', (-40 + 78 * (.5 - .5 * Math.cos(t * 3))).toFixed(1));
    this.iris.setAttribute('transform', `translate(${(12 * Math.sin(t * 1.9)).toFixed(1)} ${(3 * Math.sin(t * 2.7)).toFixed(1)})`);
    const k = (t * .8) % 1.5; this.gear.setAttribute('d', 'M-36 -21 L0 0 L36 -21 M0 0 V42 M-36 -21 L0 -42 L36 -21 V21 L0 42 L-36 21Z'); this.gear.setAttribute('stroke-dasharray', '330'); this.gear.setAttribute('stroke-dashoffset', (330 * Math.max(0, 1 - k)).toFixed(0));
    for (const b of this.beads) { const q = this.born, r = 30 + 74 * Math.sin(Math.PI * Math.min(1, q)); b.e.setAttribute('cx', (Math.cos(b.a) * r).toFixed(1)); b.e.setAttribute('cy', (Math.sin(b.a) * r * .8).toFixed(1)); b.e.setAttribute('r', q < .985 ? (b.r * 2.1 * (1 - q)).toFixed(1) : 0); }
    // The wet trail: beads that stay behind and dry.
    if (!this.pen && speed > 200 && !pose?.calm) {
      const steps = Math.ceil(speed * dt / (5 * this.scale));
      for (let i = 0; i < steps; i++) this.wet.push({ e: el('circle', { cx: (this.x - this.vx * dt * i / steps).toFixed(1), cy: (this.y - this.vy * dt * i / steps).toFixed(1) }, this.trail), life: 1 - dt * 3.4 * i / steps, r: this.scale * (3 + Math.min(16, speed / 95)) });
    }
    this.wet = this.wet.filter(w => { w.life -= dt * 3.4; if (w.life <= 0) { w.e.remove(); return false; } w.e.setAttribute('r', (w.r * w.life).toFixed(2)); return true; });
  }
}
export { el, LOOK };
