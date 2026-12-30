// Scene 1: a circuits problem, solved on paper, then standing on the desk as a real board.
import { T, clamp, mix } from './kit.js';
import { Store, Turn, STOP, glide, ease, spring, calm, animate } from './core.js';
import { buildBoard, figure, writing, check, num, kilo, COMP, SHEET, NOTES, LIFT, TONE } from './circuit.js';
import { STYLES, PAPER, styleIn } from './styles.js';
import { norm, number } from './talk.js';
const RS = ['R1', 'R2', 'R3', 'R4'], LAST = 9, PART = { nodes: ['c.4', 'w.na', 'w.nb', 'w.ng', 'w.va', 'w.vb'], flow: ['c.5', 'w.i1', 'w.i2', 'w.i3', 'w.c1', 'w.c2', 'w.c3'], eq: ['w.eq1', 'w.eq2', 'w.eq3', 'w.sol'] };
const snap = r => Number(r.toPrecision(2)), ohm = r => r >= 1000 ? kilo(r) + ' kΩ' : num(r) + ' Ω';

export class Circuit {
  constructor(app) {
    this.app = app; this.name = 'circuit'; this.title = 'دائرة كهربائية'; this.styles = STYLES; this.lines = new Map(); this.pos = { seam: 6, rise: 0, note: 1, tilt: 0 };
    this.store = new Store('circuit', { step: { integer: true, num: [0, LAST] }, style: { one: STYLES }, height: { flag: true }, near: { ids: RS, single: true }, R1: { num: [1, 1e6] }, R2: { num: [1, 1e6] }, R3: { num: [1, 1e6] }, R4: { num: [1, 1e6] }, sel: { ids: RS, single: true }, hide: { ids: Object.keys(PART) }, flow: { flag: true } }, { step: 0, style: 'ink', height: false, near: null, R1: 1000, R2: 4000, R3: 2000, R4: 2000, sel: null, hide: [], flow: true }, (a, b, j) => this.sync(a, b, j));
  }
  get s() { return this.store.s; }
  page() {
    const r = (x, y, up) => { let d = up ? `M${x} ${y - 24}v7` : `M${x - 24} ${y}h7`; for (let i = 0; i < 6; i++) d += up ? `l${i % 2 ? -10 : i ? 10 : 5} ${i ? 2 : 1}` : `l${i ? 2 : 1} ${i % 2 ? 10 : i ? -10 : -5}`; return d + (up ? `l${-5} 1V${y + 24}` : `l1 5H${x + 24}`); };
    return { title: 'Circuits_HW3.pdf', html: `<div class="pdf" dir="ltr"><h3>Problem 3.7</h3><p>Use nodal analysis to find the node voltages <i>V</i><sub>A</sub> and <i>V</i><sub>B</sub>, and the currents <i>I</i><sub>1</sub>, <i>I</i><sub>2</sub> and <i>I</i><sub>3</sub>.</p>
<svg id="fig" viewBox="0 0 400 214" fill="none" stroke="#1b2326" stroke-width="2" stroke-linejoin="round"><circle cx="50" cy="107" r="21"/><path d="M50 95v10M45 100h10M45 117h10M50 86V36H96M144 36H${246}M294 36H350V83M350 131V178H50V128M200 36V83M200 131V178M200 178v10M188 189h24M192 194h16M196 199h8"/><path d="M96 36h5l3-7 6 14 6-14 6 14 6-14 6 14 3-7h7M246 36h5l3-7 6 14 6-14 6 14 6-14 6 14 3-7h7M200 83v5l7 3-14 6 14 6-14 6 14 6-14 6 7 3v7M350 83v5l7 3-14 6 14 6-14 6 14 6-14 6 7 3v7"/><g fill="#1b2326" stroke="none" font-family="Cambria,Georgia,serif" font-size="15"><text x="78" y="112">12 V</text><text x="98" y="20">R₁ = 1 kΩ</text><text x="250" y="20">R₃ = 2 kΩ</text><text x="214" y="112">4 kΩ</text><text x="300" y="112">2 kΩ</text><text x="196" y="25">A</text><text x="356" y="30">B</text></g></svg>
<h3>Problem 3.8</h3><p>Repeat Problem 3.7 when <i>R</i><sub>1</sub> is replaced by a 2 kΩ resistor. Which node changes more?</p><div class="blank"></div><h3>Problem 3.9</h3><p>Find the power delivered by the source and the power absorbed by each resistor.</p><div class="blank"></div></div>` };
  }
  build() { if (this.b) return; const t = performance.now(); this.b = buildBoard(); this.app.space.add('circuit', this.b.root); this.ms = Math.round(performance.now() - t); }
  enter() {
    const { ink, space } = this.app; this.build(); this.b.root.visible = true; this.store.reset(); this.lines.clear(); this.fig = null; Object.assign(this.pos, { seam: 6, rise: 0, note: 0, tilt: 0, in: 0 }); this.b.values(this.s); Object.assign(this.b.see.V, this.b.target.V); Object.assign(this.b.see.I, this.b.target.I); this.b.wear('ink'); this.b.pop = false; this.near = null; space.box([0, 1, 0], 8.2);
    const at = ([x, z]) => space.at(x, 0, z), k = ([x, z]) => space.k(x, 0, z), pos = this.pos, b = this.b, cut = (z0, z1) => { if (b.l === b.r) return null; const [x0, x1] = b.l === 'ink' ? [-7, b.seam] : [b.seam, 7]; return [[x0, z0], [x1, z0], [x1, z1], [x0, z1]].map(at); }; ink.space('sheet', { map: at, k, get a() { return b.l === 'ink' || b.r === 'ink' ? 1 : 0; }, clip: () => cut(-5, 3.3) }); ink.space('notes', { map: at, k, get a() { return b.l === 'ink' || b.r === 'ink' ? pos.note : 0; }, clip: () => cut(3.3, 11) }); this.aim(0, true); this.b.root.visible = false;
  }
  leave() { this.b.root.visible = false; }
  // ---- framing ----
  aim(time = 1, jump) {
    const { space, R } = this.app, tall = R.h > R.w * 1.05, s = this.s, flat = !!PAPER[s.style], near = this.near || s.near, c = near && COMP[near].at, z0 = SHEET.z0, z1 = NOTES.z1, F = flat ? this.flatRect() : { x: R.x, y: R.y, w: R.w, h: R.h }, g = flat ? { x: 0, y: 0, z: (z0 + z1) / 2, yaw: 0, pitch: Math.PI / 2, fov: 8, scale: Math.min(F.w / 11.15, F.h / (z1 - z0 + 0.25)) } : near ? { x: c[0], y: 0.4 + (s.height ? 1 : 0), z: c[1], yaw: tall ? -0.3 : -0.42, pitch: 0.5, fov: 24, scale: Math.min(F.w / 5, F.h / 4) } : !s.height ? { x: 0, y: 0.1, z: -0.2, yaw: tall ? -0.36 : -0.5, pitch: tall ? 1.0 : 0.74, fov: 24, scale: Math.min(F.w / 12.4, F.h / 8.6) } : { x: 0.1, y: 1.2, z: 0, yaw: tall ? -0.56 : -0.42, pitch: tall ? 0.6 : 0.46, fov: 26, scale: Math.min(F.w / 12.2, F.h / 7.8) };
    g.cx = F.x + F.w / 2; g.cy = F.y + F.h / 2; jump ? space.rig.jump(g) : space.rig.to(g, time);
  }
  flatRect() { const { R, wide } = this.app; return wide ? { x: this.app.win.right + 22, y: R.y + 6, w: R.x + R.w - this.app.win.right - 26, h: R.h - 12 } : { x: R.x + 4, y: R.y + 118, w: R.w - 8, h: R.h - 120 }; }
  // ---- what changed? play exactly that ----
  sync(a, b, jump) {
    const jobs = []; if (RS.some(r => a[r] !== b[r])) { this.last = check(a); this.b.values(b); this.rewrite(b); }
    if (a.hide.join() !== b.hide.join()) this.fade(b); if (a.step !== b.step) jobs.push(this.steps(a.step, b.step, jump)); if (a.style !== b.style || a.height !== b.height) jobs.push(this.go(a, b)); else if (a.near !== b.near) this.aim(1); if (a.flow !== b.flow) { const f0 = this.b.flow; glide('c.flow', 400, t => { this.b.flow = mix(f0, b.flow ? 1 : 0, t); }); }
    if (a.sel !== b.sel || a.style !== b.style || a.height !== b.height || a.step !== b.step) this.app.panel(); return Promise.all(jobs);
  }
  fade(b) { for (const k in PART) for (const g of PART[k]) this.app.ink.of(g).forEach(i => { if (!i.dying) i.a = b.hide.includes(k) ? 0 : 1; }); this.app.ink.dirty = true; }
  write(l, shown) { const { ink } = this.app, items = ink.math(l.tokens, l.x, l.y, l.size, { space: l.space, color: l.color, align: l.align, group: 'w.' + l.key }); if (shown) ink.show(items); const sig = JSON.stringify(l.tokens); this.lines.set(l.key, { sig, items }); return items; }
  rewrite(b) { // only the signs that changed are written again
    const { ink } = this.app, fresh = []; for (const l of writing(b)) { const old = this.lines.get(l.key); if (!old || old.sig === JSON.stringify(l.tokens)) continue; const was = old.items.map(i => i); ink.drop(i => old.items.includes(i)); const now = this.write(l), n = Math.max(was.length, now.length); let same = 0; while (same < Math.min(was.length, now.length) && was[same].len.toFixed(1) === now[same].len.toFixed(1)) same++; ink.show(now.slice(0, same)); fresh.push(now.slice(same)); }
    if (fresh.length) { this.pend?.(); let dead = false; const list = fresh.flat(); this.pend = () => { dead = true; ink.show(list); }; const t0 = performance.now(), f = t => { if (dead) return; const u = clamp((t - t0) / (700 + list.length * 28), 0, 1); list.forEach((it, i) => { it.p = clamp(u * 3 - i / list.length * 2, 0, 1); }); ink.dirty = true; if (u < 1) animate(f); }; animate(f); this.fade(b); }
  }
  async steps(from, to, jump) {
    const { ink } = this.app; if (to < from) { this.app.ink.erase(i => { const g = i.group; return ((g.startsWith('c.') && +g[2] > to) || [...this.lines].some(([k, v]) => g === 'w.' + k && v.step > to)); }, 220); for (const [k, v] of this.lines) if (v.step > to) this.lines.delete(k); if (to < 1) this.fig = null; return; }
    if (from < 1 && to >= 1) { this.fig = null; this.sheetIn(); }
    let quick = jump, cut = false;
    for (let k = from + 1; k <= to; k++) {
      const list = []; if (k <= 5) { if (!this.fig || !this.fig['s' + k]) { const f = figure(ink); ink.drop(i => i.group.startsWith('c.') && !Object.values(this.fig || {}).flat(9).includes(i) && +i.group[2] !== k); this.fig = { ...(this.fig || {}), ['s' + k]: [...f.draw, f.nodes, f.flow][k - 1] }; } list.push(this.fig['s' + k]); }
      for (const l of writing(this.s)) if (l.step === k) { list.push(this.write(l)); this.lines.get(l.key).step = k; }
      const all = list.flat(9); this.fade(this.s); const turn = Turn.now; if (quick || !turn?.live) { ink.show(all); continue; }
      try { await ink.draw(turn, all, { ms: to - from > 1 ? 420 : undefined }); } catch (e) { ink.show(all); if (e !== STOP) throw e; quick = cut = true; }
    }
    if (cut) throw STOP;
  }
  sheetIn() { this.b.root.visible = true; const g = this.app.space.rig.g, cy = g.cy; this.app.space.rig.v.cy = cy + this.app.H * 0.9; this.app.space.rig.s.cy = 0; this.app.space.rig.time = 0.5; this.pos.note = 1; }
  go(a, b) { // from one style to another: a seam crosses the desk, the old on one side and the new on the other
    const p = this.pos, w = this.b, { space, R } = this.app, A = a.style, B = b.style, was = !PAPER[A], on = !PAPER[B], up = b.height && on ? 1 : 0, r0 = p.rise, n0 = p.note; this.app.lights(A, B, 1050);
    if (A === B) { this.aim(1.1); return glide('c.view', 1300, t => { p.rise = mix(r0, up, ease(t)); }); }
    const fwd = STYLES.indexOf(B) > STYLES.indexOf(A), l = fwd ? A : B, r = fwd ? B : A, x0 = fwd ? 6 : -6; p.half = 0; w.pop = on !== was; if (on === was) this.aim(1.1); else if (was) this.aim(0.9);
    return glide('c.view', on === was ? 1700 : on ? 2700 : 2300, t => {
      let u = ease(t); if (on === was) p.rise = mix(r0, up, u);
      else if (on) { u = ease(clamp((t - 0.06) / 0.56, 0, 1)); p.note = n0 * (1 - clamp(t / 0.16, 0, 1)); p.rise = up * ease(clamp((t - 0.62) / 0.38, 0, 1)); if (t > 0.05 && !p.half) { p.half = 1; space.rig.to({ z: -0.3, cy: R.y + R.h / 2, cx: R.x + R.w / 2, scale: Math.min(R.w / 11.6, R.h / 7.6) }, 0.8); } if (t > 0.46 && p.half === 1) { p.half = 2; this.aim(1.15); } }
      else { u = ease(clamp((t - 0.3) / 0.56, 0, 1)); p.rise = mix(r0, 0, clamp(t / 0.3, 0, 1)); p.note = clamp((t - 0.86) / 0.14, 0, 1); }
      p.seam = mix(x0, -x0, u); w.wear(l, r, p.seam);
    }).then(() => { p.half = 0; w.wear(this.s.style); w.pop = false; });
  }
  frame(dt) { if (!this.b) return false; const b = this.b, p = this.pos; Object.assign(b, { rise: p.rise, note: p.note }); const hot = this.s.sel; for (const r of RS) b.parts[r].hot = mix(b.parts[r].hot || 0, r === hot && !PAPER[this.s.style] ? 0.32 + 0.12 * Math.sin(performance.now() / 260) : 0, 0.12); b.step(dt); return !PAPER[this.s.style] || b.moving; }
  tidy() { this.app.ink.items.forEach(i => { if (i.space === 'sheet' || i.space === 'notes') i.p = 1; }); this.fade(this.s); this.pos.half = 0; this.near = null; }
  // ---- labels ----
  tags() {
    const L = [], { space } = this.app, p = this.pos, b = this.b, s = this.s; if (PAPER[s.style] || b.moving) return L; const V = b.see.V, y = n => b.y(n), small = this.app.W < 620;
    const node = (id, n, x, z, text, tone, dy = -30) => L.push({ id, tone, big: true, html: text, at: () => space.at(x, y(n) + 0.12, z), dy });
    node('S', 'S', -4, -2, `<b>${num(V.S, 1)} V</b>`, '#ff4a1c'); node('A', 'A', 0, -2, `A <b>${num(V.A, 2)} V</b>`, '#d98a00'); node('B', 'B', 4, -2, `B <b>${num(V.B, 2)} V</b>`, '#0b8f86'); node('G', 'G', 0.9, 2, '<b>0 V</b>', '#3f7fb5', 24);
    for (const r of RS) if (!small || s.sel === r) { const c = COMP[r]; L.push({ id: r, html: `${r} <b>${ohm(s[r])}</b>`, soft: true, on: s.sel === r, at: () => space.at(c.at[0], (y(c.na) + y(c.nb)) / 2 + 0.55, c.at[1] + (r === 'R1' || r === 'R3' ? 0.55 : 0)), dx: r === 'R2' || r === 'R4' ? 0 : 0, dy: r === 'R1' || r === 'R3' ? 24 : 0, side: r === 'R2' || r === 'R4' ? (r === 'R4' ? -1 : 1) : 0 }); }
    if (s.height && !small) for (const v of [4, 8, 12]) L.push({ id: 'v' + v, html: v + ' V', bare: true, at: () => space.at(-5.15, v * LIFT * p.rise + 0.04, -1.9), dx: -26 }); return L;
  }
  // ---- controls ----
  panel(el) {
    const s = this.s, r = s.sel || 'R1'; if (s.step < LAST && s.style === 'ink') return null; const f = v => Math.log10(v) / 6 * 100, val = q => snap(10 ** (q / 100 * 6)), box = document.createElement('div'); box.className = 'knob';
    box.innerHTML = `<div class="seg" role="group" aria-label="المقاومة">${RS.map(x => `<button type="button" data-r="${x}" aria-pressed="${x === r}">${x}</button>`).join('')}</div><input type="range" id="ohms" min="0" max="100" step="1" value="${f(s[r])}" aria-label="قيمة ${r}"><output dir="ltr">${ohm(s[r])}</output>`;
    box.querySelectorAll('[data-r]').forEach(b => b.onclick = () => this.store.set({ sel: b.dataset.r }, { quiet: true, by: 'out' })); const range = box.querySelector('input'), out = box.querySelector('output'); let start = null;
    range.oninput = () => { const v = val(+range.value); out.textContent = ohm(v); start ??= { ...this.s }; const prev = this.s; this.store.s = { ...prev, [r]: v, sel: r }; this.sync(prev, this.store.s); }; range.onchange = () => { if (!start) return; const now = this.s; this.store.s = start; start = null; this.store.set({ [r]: now[r], sel: r }, { by: 'out' }); this.app.saySoft(this.report()); }; return box;
  }
  say(s = this.s) { const r = check(s); return `جهد A صار ${num(r.V.A)} فولت، و B صار ${num(r.V.B)}.`; }
  report() { return this.say(); }
  suggest() { const s = this.s; return s.style === 'ink' ? ['خل R1 كيلوين', 'امسح التيارات', 'كم التيار في R2؟', 'ورني إياها حقيقية', 'ارجع خطوة'] : s.style === 'plan' ? ['خل R1 كيلوين', 'كم القدرة؟', 'كبّر R4', 'ارجع خطوة'] : !s.height ? ['ورني الجهد كارتفاع', 'قرّب على R1', 'خل R1 كيلوين', 'كبّر R4', 'ارجع خطوة'] : ['خل R1 كيلوين', 'خل R2 ستة كيلو', 'ارجع خطوة', 'وش يصير لو صغّرت R4؟', 'رجّع الرسم']; }
  hit(x, y) { const { space } = this.app; if (PAPER[this.s.style]) { if (this.s.step < 3 && this.s.style === 'ink') return null; let best = null, d = 1e9; for (const r of RS) { const [a, z] = COMP[r].at, p = space.at(a, 0, z), q = Math.hypot(p[0] - x, p[1] - y); if (q < d) { d = q; best = r; } } return d < space.rig.scale * 1.15 ? best : null; } const h = space.hit(x, y, this.b.root); return h ? h.part.name : null; }
  pick(id) { if (!id) { this.store.set({ sel: null }, { quiet: true, by: 'out' }); return; } if (id === 'Vs') { this.app.saySoft('هذا المصدر، يرفع الشحنة 12 فولت كل لفة.'); return; } this.store.set({ sel: id }, { quiet: true, by: 'out' }); const r = check(this.s), c = COMP[id], i = r.I[id] * 1000; this.app.saySoft(`${id}: ينزل عليها ${num(r.V[c.na] - r.V[c.nb])} فولت، ويمر فيها ${num(i)} ملي أمبير.`); }
  name(id) { return id === 'Vs' ? 'المصدر' : id ? 'المقاومة ' + id : ''; }
  // ---- the phrases it knows without asking anyone ----
  hear(text) {
    const t = norm(text), s = this.s, rq = t.match(/(?:r|ار|المقاومه|مقاومه)\s?(1|2|3|4|الاولي|الثانيه|الثالثه|الرابعه|واحد|اثنين|ثلاثه|اربعه)/), id = rq ? 'R' + ({ الاولي: 1, الثانيه: 2, الثالثه: 3, الرابعه: 4, واحد: 1, اثنين: 2, ثلاثه: 3, اربعه: 4 }[rq[1]] || rq[1]) : /(هذي|هذه|هذا)/.test(t) ? this.app.pointed || s.sel : null, rest = rq ? t.replace(rq[0], ' ') : t;
    const solid = PAPER[s.style] ? 'real' : s.style; if (/(ارتفاع|ارفع الجهد|جهد كارتفاع|درج)/.test(t)) return { set: { style: solid, height: !/(شيل|بدون|نزل)/.test(t), near: null, step: LAST }, say: 'الارتفاع هنا هو الجهد، وكل مقاومة تنزّل الشحنة درجة.' }; if (/(قرب|كبر الصوره|زوم)/.test(t)) return { set: { style: solid, near: id && RS.includes(id) ? id : s.sel || 'R1', step: LAST }, say: solid === 'xray' ? 'شف الشريط الملفوف جواها، والشحنة تلف معه.' : 'هذي من قريب.' }; if (/(ابعد|بعد الصوره|كلها)/.test(t) && s.near) return { set: { near: null }, say: 'رجعنا لكل اللوحة.' }; if (/(رجع|ورني|ابي).*(الرسم|الورقه)/.test(t)) return { set: { style: 'ink', height: false, near: null, step: LAST }, say: 'رجعنا للورقة.' }; const st = styleIn(t) || (/(لوحه|مجسم)/.test(t) ? 'real' : null); if (st) return { set: { ...this.dress(st).set, style: st }, say: this.dress(st).say };
    const what = /(تيار|الاسهم)/.test(t) ? 'flow' : /(معادل|الحل)/.test(t) ? 'eq' : /(عقد|العقده|النقاط)/.test(t) ? 'nodes' : null; if (/^(امسح|شيل|اخف|احذف)/.test(t)) return { set: { hide: what ? [...new Set([...s.hide, what])] : ['nodes', 'flow', 'eq'], style: 'ink', height: false, near: null }, say: 'مسحتها. قل رجّعها إذا تبيها.' }; if (/^(رجع|ورني|اظهر|رجعها)/.test(t) && (what || (/رجعها/.test(t) && s.hide.length))) return { set: { hide: what ? s.hide.filter(h => h !== what) : [], style: 'ink', height: false, near: null }, say: 'رجعتها.' };
    if (/^(وقف|ثبت)/.test(t)) return { set: { flow: false }, say: 'وقفت الحركة.' }; if (/^(شغل|كمل الحركه)/.test(t)) return { set: { flow: true }, say: 'مشّيتها.' };
    if (/^(كم|وش|ايش)/.test(t) && !/(يصير|لو|اذا)/.test(t)) { const r = check(s); if (/(تيار)/.test(t) && id && id !== 'Vs') return { say: `التيار في ${id} يساوي ${num(r.I[id] * 1000)} ملي أمبير.`, sel: id }; if (/(تيار)/.test(t)) return { say: `تيار المصدر ${num(r.I.R1 * 1000)} ملي أمبير، وينقسم ${num(r.I.R2 * 1000)} و ${num(r.I.R3 * 1000)}.` }; if (/(قدر|طاق|باور)/.test(t)) return { say: `المصدر يعطي ${num(r.given * 1000)} ملي واط، والمقاومات تستهلك نفس الرقم.` }; if (/(جهد|فولت)/.test(t)) return { say: `جهد A يساوي ${num(r.V.A)} فولت، وجهد B يساوي ${num(r.V.B)}.` }; if (id) { this.pick(id); return { done: true }; } }
    if (id && RS.includes(id)) { let v = null; const q = number(rest); if (/(ضاعف|دبل)/.test(t)) v = s[id] * 2; else if (/(نصف|نص)(?! كيلو)/.test(t)) v = s[id] / 2; else if (/(كبر|زد|زيد|ارفع|كبرت)/.test(t) && !q) v = s[id] * 3; else if (/(صغر|قلل|نقص|نزل|صغرت)/.test(t) && !q) v = s[id] / 4; else if (q) v = q.k || (q.v < 100 && !/اوم|أوم|ohm|Ω/i.test(rest)) ? q.v * 1000 : q.v; if (v) { const set = { [id]: snap(clamp(v, 1, 1e6)), sel: id, step: LAST }; return { set, say: this.say({ ...s, ...set }) }; } }
    return null;
  }
  dress(st) { return { set: { step: LAST, near: null, ...(PAPER[st] ? { height: false } : {}) }, say: { ink: 'هذا الحل بخط اليد.', plan: 'هذي لوحتها بالمقاسات، وتحتها جدول النتائج.', real: 'هذي نفس الدائرة، بنفس القيم.', xray: 'وبالأشعة: داخل كل مقاومة شريط رفيع ملفوف.' }[st] }; }
  describe() { const r = check(this.s); return { about: 'DC circuit: 12 V source from ground to S; R1 from S to node A; R2 from A to ground; R3 from A to node B; R4 from B to ground. Drawn on paper with equations, or as a real board, or with voltage shown as height.', keys: '"style": "ink" (hand-drawn solution) | "plan" (dimensioned board drawing and results table) | "real" (board) | "xray" (inside the parts); "height": boolean (voltage shown as height, needs real or xray); "near": "R1".."R4" or null (close-up); "R1","R2","R3","R4": ohms 1..1000000; "hide": list of "nodes","flow","eq"; "flow": boolean (moving charge); "sel": "R1".."R4" or null; "step": 0..9 (how much of the solution is shown)', facts: `VA=${num(r.V.A)} V, VB=${num(r.V.B)} V, I1=${num(r.I.R1 * 1000)} mA through R1, I2=${num(r.I.R2 * 1000)} mA through R2, I3=${num(r.I.R3 * 1000)} mA through R3 and R4, source power ${num(r.given * 1000)} mW` }; }
  // ---- the lesson, beat by beat ----
  lesson(turn) {
    const { say, heard, ink } = this.app, app = this.app, both = (t, f) => Promise.all([say(t), f]), to = n => this.store.set({ step: Math.max(n, this.s.step), style: 'ink', height: false }), v = () => check(this.s), beat = (t, n, rest = 350) => async () => { await both(typeof t === 'function' ? t() : t, to(n)); await turn.wait(rest); };
    return [
      async () => { await heard('اشرح لي هذي المسألة'); const ring = ink.ring(app.docBox('#fig'), { space: 'doc', group: 'doc', w: 5, pad: 5 }); await both('هذي أحلها لك بجهد العقد.', ring && ink.draw(turn, ring)); await turn.wait(150); ink.erase('doc'); },
      beat('أرسمها عندي. هذا المصدر، 12 فولت.', 1, 60), beat('منه نمشي فوق: أول مقاومة، وبعدها الثالثة.', 2, 60), beat('والثانية والرابعة تنزل للأرضي.', 3),
      beat('العقدة هي كل السلك المتصل ببعضه. هذي A، وهذي B، وتحت الأرضي بصفر.', 4), beat('التيار الأول يدخل A وينقسم: جزء ينزل، وجزء يكمل.', 5), beat('قانون كيرشوف: اللي يدخل A يساوي اللي يطلع منها.', 6, 500), beat('وكل تيار هو فرق الجهد على المقاومة، بالكيلو أوم والملي أمبير.', 7, 600), beat('ونفس الفكرة عند B.', 8, 500),
      beat(() => `نحل المعادلتين، يطلع A ${num(v().V.A)} فولت، و B ${num(v().V.B)}.`, 9, 400),
      async () => { const r = v(), c = app.chip('check', 'تحقّق', 'يوزن القدرة والتيارات'); await turn.wait(420); c.ok(`${num(r.given * 1000)} = ${num(r.used * 1000)} mW`); await say('وراجعتها: قدرة المصدر تساوي اللي تستهلكه المقاومات.'); c.off(); },
      async () => { await both('والحين شفها حقيقية.', this.store.set({ step: LAST, style: 'real', height: false, near: null })); await turn.wait(1500); },
      async () => { this.store.set({ step: LAST, style: 'xray', height: false, near: null }); await turn.wait(900); this.near = 'R1'; this.aim(1.3); await say('وبالأشعة: داخل كل مقاومة شريط رفيع ملفوف، يصعّب الطريق على الشحنة.'); await turn.wait(2200); this.near = null; },
      async () => { this.near = null; await both('والارتفاع هنا هو الجهد: المصدر يرفع الشحنة، وكل مقاومة تنزّلها درجة.', this.store.set({ step: LAST, style: 'real', height: true, near: null })); await turn.wait(600); },
      async () => { await say('غيّر أي مقاومة، أو غيّر الأسلوب من الشريط، وشف وش يصير.'); },
    ];
  }
}
