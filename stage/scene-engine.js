// Scene: a four-stroke engine. Drawn by hand, measured, cast in metal, seen through: one model, four styles, and it runs in all of them.
import { T, looks, softShadow, clamp, mix } from './kit.js';
import { Store, Turn, STOP, glide, settle, ease, calm, animate } from './core.js';
import { buildEngine, ROD } from './engine.js';
import { probe, clean, creaseLines } from './sketch.js';
import { STYLES, PAPER, BLUE, bluesheet, whiteboard, block, dim, center, write, styleIn } from './styles.js';
import { Model } from './model.js';
import { norm, number } from './talk.js';
const LOW = -2.9, HIGH = 8.0, BODY = ['case', 'cylinder', 'head'], num = (x, d = 1) => String(Number(x.toFixed(d)));
const NAMES = { piston: /(مكبس|بستم|بستن|بستون|بيستون)/, crank: /(كرنك|عمود)/, rod: /(ذراع|بيل)/, cylinder: /(اسطوانه|سلندر|اسطوانته)/, head: /(راس المحرك|الراس|راسه)/, plug: /(شمعه|بوجي|بواجي)/, valveIn: /(صمام الدخول|بلف الدخول|صمام السحب)/, valveOut: /(صمام العادم|بلف العادم|صمام الخروج)/, belt: /(سير)/, case: /(علبه|كرتير)/, intake: /(مدخل الهوا|ماسوره الهوا)/, exhaust: /(ماسوره العادم|شكمان|اكزوز)/, camIn: /(كامه|كامات|كام )/, stand: /(قاعده)/ };
const SIDE = [['plug', [0, 6.3, 0.12], 'right', '#f2380a'], ['valveIn', [-0.05, 5.8, 0.19], 'left', '#2f9fd0'], ['piston', [-0.55, -0.1, 0.8], 'left', '#0f9c92'], ['rod', [0.06, 2.3, 0.17], 'right', '#ffb300'], ['crank', [-0.3, -1.05, 0.52], 'left', '#8b5cf6']];
const LIST = [['plug', 'right', [0, 6.3, 0.15]], ['camIn', 'left', [-0.2, 0.1, 0.2]], ['valveIn', 'left', [0, 5.85, 0.2]], ['valveOut', 'right', [0, 5.85, 0.2]], ['cylinder', 'right', [1.5, 3.5, 0.02]], ['piston', 'left', [-0.6, 0, 0.8]], ['rod', 'right', [0.08, 1.9, 0.17]], ['crank', 'left', [-0.5, -1.0, 0.52]]];
const ANCHOR = { stand: [1.6, -2.35, 1.6], case: [1.55, -0.9, 0], crank: [-0.3, -1.05, 0.52], rod: [0.06, 2.3, 0.17], piston: [0, 0, 0.98], cylinder: [1.1, 3.6, 0.02], head: [1.2, 5.3, 0.02], intake: [-2.4, 5.8, 0.27], exhaust: [2.4, 4.6, 0.27], valveIn: [0, 5.8, 0.2], valveOut: [0, 5.8, 0.2], camIn: [0, 0, 0.2], camOut: [0, 0, 0.2], plug: [0, 6.3, 0.15], belt: [-0.3, 7.6, -1.9] };
const CAMS = { iso: [-0.5, 0.17], front: [0, 0.06], side: [-1.25, 0.12], back: [2.7, 0.2], top: [-0.4, 1.25], close: [-0.32, 0.14] };
const MARKER = { case: '#ffd98f', cylinder: '#bfe0fa', head: '#ffc9b3' }, FILL = { case: '#e2f3f0', cylinder: '#f1f6fa', head: '#fdf1ea', piston: '#cdeee8', rod: '#ffe9ae', crank: '#e0d4fa', plug: '#ffd9c9', valveIn: '#cfe8f8', valveOut: '#f3d7c6', intake: '#cfe8f8', exhaust: '#f3d7c6', camIn: '#eef3f4', camOut: '#eef3f4', stand: '#f3ede1', belt: '#dfe6e8' };

export class Engine extends Model {
  constructor(app) {
    super(); this.app = app; this.name = 'engine'; this.title = 'محرك رباعي الأشواط'; this.styles = STYLES; this.p = { e: 0, phi: 0.7, v: 0, dims: 0 }; const ids = Object.keys(ANCHOR);
    this.store = new Store('engine', { style: { one: STYLES }, explode: { num: [0, 1] }, speed: { num: [0, 1] }, look: { map: ids, one: ['ink', 'line', 'real', 'xray', 'off'] }, iso: { ids }, sel: { ids, single: true }, stroke: { num: [52, 73] }, pv: { flag: true }, tune: { flag: true }, cam: { one: ['auto', ...Object.keys(CAMS)] } }, { style: 'ink', explode: 0, speed: 0, look: {}, iso: [], sel: null, stroke: 68, pv: false, tune: false, cam: 'auto' }, (a, b, j) => this.sync(a, b, j));
  }
  page() { return { title: 'محرك الاحتراق الداخلي', html: '<div class="web"><h3>المحرك رباعي الأشواط</h3><p>يحوّل حرارة الاحتراق إلى دوران، ويكمل دورته في أربع حركات للمكبس.</p><figure>صورة توضيحية</figure><div class="bar"></div><div class="bar" style="width:92%"></div><div class="bar" style="width:74%"></div><p style="margin-top:18px">كل حركة تاخذ نص لفة من عمود الكرنك.</p><div class="bar"></div><div class="bar" style="width:86%"></div><div class="bar" style="width:95%"></div><div class="bar" style="width:58%"></div></div>' }; }
  build() {
    if (this.E) return; const t = performance.now(), E = this.E = buildEngine(T); this.parts = E.parts;
    // The combustion pulse always occupies the same light slot.
    const light=E.extras.find(m=>m.isLight);
    if(this.app.space.flash){
      light.removeFromParent();
      this.app.space.flash.position.copy(light.position);
    }
     for (const k of ['plug', 'crank', 'camIn', 'camOut', 'belt', 'valveIn', 'valveOut']) E.parts[k].traverse(o => { if (o.isMesh && (o.geometry.index ? o.geometry.index.count : o.geometry.attributes.position.count) > 5200 && (k === 'plug' || o.geometry.type === 'ExtrudeGeometry' || o.name.endsWith('_spring'))) o.userData.fine = true; }); E.extras.forEach(m => { m.userData.skip = true; m.traverse(o => { o.userData.skip = true; }); }); this.root = new T.Group(); this.root.add(E.root); this.L = looks(E.parts, { piston: 0x8ff5df, crank: 0xb79bff, rod: 0xffcf5e, plug: 0xff9a6b, valveIn: 0x9fdcff, valveOut: 0xffa97e, camIn: 0xd6e6ee, camOut: 0xd6e6ee, belt: 0x86a8b8 }, { marker: MARKER, fill: FILL, dense: { belt: 1, rod: 0.6, case: 0.62, cylinder: 0.34, head: 0.4, intake: 0.5, exhaust: 0.5, stand: 0.34, crank: 0.3, piston: 0.62, camIn: 0.4, camOut: 0.45, plug: 0.5, valveIn: 0.7, valveOut: 0.7 } });
    this.floor = new T.Mesh(new T.PlaneGeometry(9.4, 9.4), new T.MeshBasicMaterial({ map: softShadow(), transparent: true, depthWrite: false, opacity: 0.75 })); this.floor.rotation.x = -Math.PI / 2; this.floor.userData.skip = true; this.root.add(this.floor); this.app.space.add('engine', this.root); this.L.size.value.set(this.app.W, this.app.H); this.ms = Math.round(performance.now() - t);
  }
  sheets() { // the two papers this scene stands on
    const { sheet } = this.app, f = this.E.facts(); sheet.place(this.rect()); sheet.paint('ink', 'w', whiteboard);
    sheet.paint('plan', `${this.mm}|${this.legend}`, (x, w, h, u) => {
      bluesheet(x, w, h, u); const wide = this.legend, W = (wide ? 236 : Math.min(300, w / u - 60)) * u, tall = wide ? 25 : 22, rows = wide ? [[['محرك رباعي الأشواط', 1, { weight: 700, size: 15 }]], [['مقطع أمامي', 1], ['المقاسات mm', 1]], [[num(f.ratio) + ' : 1', 1], ['نسبة الانضغاط', 1]], [[num(f.litres, 0) + ' cc', 1], ['السعة', 1]], [['مطحس', 1, { weight: 700 }], ['رسم', 1]]] : [[[num(f.ratio) + ' : 1', 0.8], ['الانضغاط', 1], [num(f.litres, 0) + ' cc', 0.9], ['السعة', 0.8]]];
      const Y = h - (rows.length * tall + 17) * u; block(x, w - W - 17 * u, Y, W, rows, u, { tall, size: 13 }); if (wide) block(x, w - 187 * u, 17 * u, 170 * u, LIST.map(([k], i) => [[this.E.parts[k].info.ar, 3], [String(i + 1), 0.8, { weight: 700 }]]), u, { tall: 25, size: 13, head: [['القطعة', 3, { weight: 700 }], ['#', 0.8, { weight: 700 }]] });
    });
  }
  enter() { this.build(); const { space } = this.app; this.root.visible = true; this.store.reset(); this.setStroke(68); this.sheets(); this.app.sheet.hide(); Object.assign(this.p, { e: 0, phi: 0.7, v: 0, live: false, names: false, dims: 0 }); this.turned = false; for (const k in this.L.parts) { this.L.parts[k].pen?.draw(1); this.L.parts[k].set('off'); } if (!this.L.hook.seen) { this.E.pose(0.7, 0); this.root.updateMatrixWorld(true); for (const k in this.L.parts) this.L.parts[k].set('real'); this.floor.visible = false; this.E.extras.forEach(m => { m.visible = false; }); this.L.hook.seen = probe(space, { min: { x: -3, y: -3, z: -2.6 }, max: { x: 3, y: 8.2, z: 2.6 } }); for (const k in this.L.parts) this.L.parts[k].set('off'); } space.box([0, 2.4, 0], 7.6); this.pvCard(false); this.four(false); this.lamps = false; this.app.far(false, true); }
  leave() { super.leave(); this.pvCard(false); this.four(false); }
  get low() { return LOW - 2 * this.p.e; } get high() { return HIGH + 5 * this.p.e; }
  aim(time = 0.9, jump) {
    const { space, R } = this.app, s = this.s, far = s.explode > 0.5, paper = PAPER[s.style], flat = paper && s.cam === 'auto', [yaw, pitch] = CAMS[s.cam === 'auto' ? 'iso' : s.cam], small = flat && s.style === 'plan' && !this.legend, g = { x: 0, z: 0, yaw, pitch, fov: 26, cx: R.x + R.w / 2 - (s.style === 'plan' && this.legend ? 100 : 0), cy: R.y + R.h / 2, y: far ? 4.15 : 2.45, scale: Math.min(R.h / (far ? paper ? 20.4 : 18.4 : 12.4), R.w / (far ? 9.4 : 7.6)) };
    if (flat) Object.assign(g, { yaw: 0, pitch: 0, fov: 7, y: far ? 4.15 : small ? 2.35 : 2.62, scale: far ? g.scale : Math.min(R.h / (s.style === 'plan' ? small ? 13.6 : 13.2 : 12.2), R.w / 8.2) });
    if (s.cam === 'close') { g.y = 4.7; g.scale = Math.min(R.h / 6.2, R.w / 5.6); } if (s.iso.length && !far) { const b = this.frameOf(s.iso); g.y = b.y; g.x = b.x; g.scale = Math.min(R.h / (b.h + 3), R.w / (b.w + 4.4), g.scale * 2.6); } this.mid = g.cx; this.reach = g.scale * (far ? 4.2 : 2.7); jump ? space.rig.jump(g) : space.rig.to(g, time);
  }
  // ---- what changed? ----
  sync(a, b, jump) {
    if (a.stroke !== b.stroke) this.setStroke(b.stroke); const jobs = [this.dressUp(a, b, jump)];
    if (a.explode !== b.explode) { const e0 = this.p.e; jobs.push(glide('e.x', jump ? 600 : 1300, t => { this.p.e = mix(e0, b.explode, ease(t)); })); } if (a.pv !== b.pv) this.pvCard(b.pv); if (a.style === b.style && (a.cam !== b.cam || a.explode !== b.explode || a.iso.join() !== b.iso.join())) { this.turned = false; animate(() => this.aim(1)); }
    if (a.sel !== b.sel) this.flash(b.sel); this.sizes(); this.app.panel(); return Promise.all(jobs);
  }
  sizes() { const s = this.s; this.dimension(s.style === 'plan' && s.explode < 0.5 && !s.iso.length && s.cam === 'auto' ? 1 : 0); }
  setStroke(mm) { if (this.mm === mm) return; this.mm = mm; const c = this.L.parts.crank, now = c.now; this.E.setStroke(mm); this.reline?.(); c.strip(); this.refresh(); c.set(now); this.drawPV(); if (this.app.sheet.r) this.sheets(); }
  refresh() { const again = o => { if (!o.isMesh || o.userData.skip) return; for (const c of o.children) if (c.userData.skip && c.geometry !== o.geometry) { if (c.isLineSegments) c.geometry = o.strokes?.line??creaseLines(o.geometry, 24); else c.geometry = c.userData.hull ? o.strokes?.hull??clean(o.geometry) : o.geometry; } }; this.E.parts.crank.traverse(again); }
  frame(dt) {
    if (!this.E) return false; const p = this.p, s = this.s, E = this.E, now = performance.now(), paper = PAPER[s.style]; this.L.width.value = clamp(this.app.space.rig.scale * 0.05, 1.5, 3.4); p.v += ((p.demo ?? s.speed) * 3.4 - p.v) * Math.min(1, dt * 5); if (Math.abs(p.v) < 0.002) p.v = 0; p.phi += p.v * dt; const alive = !s.iso.length && p.e < 0.02 && !!p.live;
    E.root.userData.running = alive; const st = E.pose(p.phi, p.e); for(const m of E.extras){
      if(m.isLight){
        if(!alive)m.intensity=0;
        m.visible=true;
        if(this.app.space.flash)this.app.space.flash.intensity=m.intensity;
      }else if(!alive)m.visible=false;
    }
    if(paper)E.extras[1].visible=false; this.floor.position.y = E.parts.stand.position.y - 2.64; this.floor.visible = !paper && this.lookOf(s, 'stand') !== 'off';
    if (!calm && p.v > 0.05) this.L.beat.value = Math.floor(now / 190) % 50; this.L.scan.value = s.style === 'xray' && !calm ? mix(LOW, HIGH + 5 * p.e, 0.5 - 0.5 * Math.cos(now / 1500)) : -1e4;
    if (this.lamps !== alive) { this.lamps = alive; this.four(alive); } if (st.stroke !== this.at4) { this.at4 = st.stroke; this.app.four?.children && [...this.app.four.children].forEach((f, i) => f.classList.toggle('on', i === st.stroke)); } if (s.pv) this.dotPV(); if (p.v && !this.turned && !paper && !this.app.space.rig.held && p.live && !calm && !s.iso.length) this.app.space.rig.g.yaw += dt * 0.05 * Math.sin(now / 5200); return true;
  }
  tidy() { this.p.live = true; this.p.demo = undefined; this.settleLooks(); if (this.E) this.sizes(); this.p.names = true; }
  // ---- labels ----
  spot(k, q = ANCHOR[k]) { return super.spot(k, q); }
  tags() {
    const L = [], s = this.s, p = this.p, R = this.app.R; if (!this.E) return L; const note = (k, place, tone) => { const i = this.E.parts[k].info; return { id: 'n' + k, note: true, tone, html: `${i.ar}<small>${i.note}</small>`, place, at: () => this.spot(k) }; };
    if (s.iso.length === 2) return [note(s.iso[0], 'left', '#0f9c92'), note(s.iso[1], 'right', '#f2380a')]; if (s.sel && this.lookOf(s, s.sel) !== 'off') { const q = this.spot(s.sel); return [note(s.sel, q[0] < R.x + R.w / 2 ? 'left' : 'right', '#f2380a')]; } if (s.iso.length === 1) return [note(s.iso[0], 'right', '#0f9c92')];
    if (!p.names || s.pv) return L; if (s.style === 'plan' && this.legend) { if (!/back|close/.test(s.cam) && (s.explode > 0.5 ? p.e > 0.96 : s.cam !== 'auto' || p.dims > 0.5)) LIST.forEach(([k, place, q], i) => L.push({ id: 'b' + k, num: true, html: String(i + 1), place, at: () => this.spot(k, q) })); return L; }
    for (const [k, q, place, tone] of SIDE) if (this.lookOf(s, k) !== 'off') L.push({ id: s.style + k, note: true, hand: s.style === 'ink', thin: s.style === 'plan', tone: s.style === 'ink' && k === 'rod' ? '#c07d00' : tone, html: this.E.parts[k].info.ar, place, at: () => this.spot(k, q) }); return L;
  }
  drawDims(g) { // the numbers that follow the parts: bore, stroke, rod, crank angle
    const a = this.p.dims, E = this.E, sp = this.app.space; if (!(a > 0.01) || !E) return; const turned = Math.abs(sp.rig.v.yaw) + Math.abs(sp.rig.v.pitch); if (turned > 0.12) return; const at = (x, y) => sp.at(x, y, 0), k = sp.rig.scale, r = E.throw, top = r + ROD + 0.5, f = E.facts(), pin = [r * Math.sin(this.p.phi), r * Math.cos(this.p.phi)], py = E.pinY(this.p.phi), small = !this.legend, size = small ? 12 : 14; g.save(); g.globalAlpha = Math.min(1, a * 1.5) * (1 - turned / 0.12);
    center(g, at(0, 8.1), at(0, -2.2)); center(g, at(-2.15, 0), at(2.15, 0)); dim(g, at(-1, 4.6), at(1, 4.6), -3.65 * k, 'Ø ' + num(f.bore, 0), 1, { grow: a, size, bg: '#114a83' }); dim(g, at(-1, top - 2 * r), at(-1, top), -(small ? 1.75 : 2.0) * k, num(f.stroke, 0), 1, { grow: a, size });
    dim(g, at(...pin), at(0, py), (small ? 1.75 : 2.05) * k, num(f.rod, 1), 1, { grow: a, size }); const c = at(0, 0), q = at(...pin); g.strokeStyle = g.fillStyle = BLUE.hot; g.lineWidth = 1.6; g.beginPath(); g.moveTo(...c); g.lineTo(...q); g.stroke(); const deg = ((this.p.phi * 180 / Math.PI) % 360 + 360) % 360; g.beginPath(); g.arc(c[0], c[1], 0.42 * k, -Math.PI / 2, -Math.PI / 2 + deg * Math.PI / 180); g.stroke(); const m = -Math.PI / 2 + deg * Math.PI / 360, d = 0.86 * k; write(g, Math.round(deg) + '°', c[0] + Math.cos(m) * d, c[1] + Math.sin(m) * d, size, { color: BLUE.hot, align: 'center', weight: 700 }); g.restore();
  }
  four(on) { const f = this.app.four; if (f) f.hidden = !on; }
  // ---- the pressure card ----
  pvCard(on) { const c = this.app.card; if (!c) return; c.hidden = !on; if (on) { this.old = null; this.drawPV(true); } }
  curve() { const E = this.E, pts = []; for (let i = 0; i <= 240; i++) { const c = E.chamber(i / 240 * 4 * Math.PI - 1e-6); pts.push([c.v, c.p]); } return { pts, f: E.facts() }; }
  drawPV(fresh) { const c = this.app.card; if (!c || c.hidden || !this.E) return; if (!fresh && this.now) this.old ??= this.now; this.now = this.curve(); c.querySelector('b').textContent = `نسبة الانضغاط ${num(this.now.f.ratio)}`; }
  dotPV() {
    const cv = this.app.card.querySelector('canvas'), d = Math.min(devicePixelRatio || 1, 2), w = cv.clientWidth, h = cv.clientHeight; if (!w || !this.now) return; if (cv.width !== Math.round(w * d)) { cv.width = Math.round(w * d); cv.height = Math.round(h * d); } const g = cv.getContext('2d'); g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, w, h); const top = Math.max(...this.now.pts.map(p => p[1]), ...(this.old ? this.old.pts.map(p => p[1]) : [0])), X = v => 20 + v * (w - 34), Y = p => h - 22 - Math.pow(p / top, 0.72) * (h - 36), path = (pts, c, lw) => { g.strokeStyle = c; g.lineWidth = lw; g.lineJoin = g.lineCap = 'round'; g.beginPath(); pts.forEach((p, i) => i ? g.lineTo(X(p[0]), Y(p[1])) : g.moveTo(X(p[0]), Y(p[1]))); g.stroke(); };
    g.strokeStyle = '#12272b'; g.lineWidth = 2; g.beginPath(); g.moveTo(16, 8); g.lineTo(15, h - 17); g.lineTo(w - 6, h - 18); g.stroke(); if (this.old) path(this.old.pts, '#b9c9c8', 2.5); path(this.now.pts, '#f2380a', 3); const c = this.E.chamber(this.p.phi); g.fillStyle = '#0b8f86'; g.strokeStyle = '#fff'; g.lineWidth = 2.5; g.beginPath(); g.arc(X(c.v), Y(c.p), 6.5, 0, 7); g.fill(); g.stroke(); g.fillStyle = '#47605f'; g.font = '500 13px "Readex Pro",sans-serif'; g.textAlign = 'right'; g.fillText('الحجم', w - 8, h - 3); g.textAlign = 'left'; g.fillText('الضغط', 46, 15);
  }
  // ---- controls ----
  panel() {
    const s = this.s, box = document.createElement('div'); if (!this.p.live) return null;
    if (s.tune) { box.className = 'knob'; box.innerHTML = `<button type="button" class="btn">تم</button><input type="range" id="mm" min="52" max="73" step="1" value="${s.stroke}" aria-label="مشوار المكبس"><output dir="ltr">${num(s.stroke, 0)} mm</output>`; box.querySelector('button').onclick = () => this.store.set({ tune: false, pv: false }, { quiet: true, by: 'out' }); const i = box.querySelector('input'); let from = null; i.oninput = () => { from ??= this.s; const prev = this.s; this.store.s = { ...prev, stroke: +i.value }; this.setStroke(+i.value); box.querySelector('output').textContent = i.value + ' mm'; }; i.onchange = () => { if (!from) return; const v = this.s.stroke; this.store.s = from; from = null; this.store.set({ stroke: v }, { by: 'out' }); this.app.saySoft(this.report()); }; return box; }
    const sp = s.speed === 0 ? 'وقفة' : s.speed < 0.5 ? 'بطيء' : 'عادي'; box.className = 'row'; box.innerHTML = `<button type="button" class="btn" data-x aria-pressed="${s.explode > 0.5}">${s.explode > 0.5 ? 'ركّبه' : 'فكّه'}</button><button type="button" class="btn" data-m>المشوار</button><button type="button" class="btn" data-sp aria-label="سرعة الحركة">الحركة: ${sp}</button>`;
    box.querySelector('[data-x]').onclick = () => this.store.set(s.explode > 0.5 ? { explode: 0, iso: [], sel: null, speed: s.speed || 1 } : { explode: 1, look: {}, iso: [], sel: null, speed: 0, pv: false, cam: 'auto' }, { by: 'out' }); box.querySelector('[data-m]').onclick = () => this.store.set({ explode: 0, iso: [], sel: null, tune: true, pv: s.style !== 'plan', speed: s.speed || 1 }, { by: 'out' }); box.querySelector('[data-sp]').onclick = () => this.store.set({ speed: s.speed === 0 ? 1 : s.speed < 0.5 ? 0 : 0.16 }, { by: 'out' }); return box;
  }
  report() { const f = this.E.facts(); return `المشوار ${num(f.stroke, 0)} ملم، فصارت نسبة الانضغاط ${num(f.ratio)} والسعة ${num(f.litres, 0)} سي سي.`; }
  suggest() { const s = this.s; return s.explode > 0.5 ? ['رجعه مثل ما كان', 'خل المكبس لحاله', 'قارن بين الصمامين', 'لف لي من ورا'] : s.style === 'ink' || s.style === 'plan' ? ['فك المجسم', 'شغله بالبطيء', 'لف لي من الجنب', 'وش يصير لو زدنا المشوار؟', 'خل المكبس لحاله'] : ['خل الجسم الخارجي شفاف', 'فك المجسم', 'شغله بالبطيء', 'وش يصير لو زدنا المشوار؟', 'قارن بين الصمامين']; }
  which(t) { const l = Object.keys(NAMES).filter(k => NAMES[k].test(t)); if (/(صمامين|الصمامات|البلوف|البلفين)/.test(t)) return ['valveIn', 'valveOut']; if (l.length) return l; if (/(هذي|هذا|هذه|هذاك|القطعه)/.test(t)) return [this.app.pointed || this.s.sel].filter(Boolean); return []; }
  hear(text) {
    const t = norm(text), s = this.s, P = this.which(t), home = { explode: 0, look: {}, iso: [], sel: null, cam: 'auto', pv: false, tune: false }, solid = PAPER[s.style] ? 'real' : s.style;
    if (/(قارن|الفرق بين)/.test(t) && P.length > 1) { const two = P.slice(0, 2), i = two.map(k => this.E.parts[k].info); return { set: { ...home, style: solid, iso: two, speed: 0.3 }, say: `${i[0].ar}: ${i[0].note} و${i[1].ar}: ${i[1].note}` }; } if (/(قارن)/.test(t)) return { say: 'قل لي أي قطعتين، مثل: قارن بين المكبس والذراع.' };
    if (/(مشوار|الشوط)/.test(t)) { const q = number(t), v = q && q.v >= 40 ? q.v : /(قلل|قصر|صغر|نقص|انقص)/.test(t) ? 58 : 73; const set = { ...home, stroke: clamp(v, 52, 73), pv: true, tune: true, speed: s.speed || 1 }; this.store.set({ pv: true }, { quiet: true }); return { set, say: this.guess(set.stroke) }; }
    if (/(ضغط|منحن|pv|بي في)/.test(t) && !/(اضغط)/.test(t)) return { set: { pv: !/(شيل|اخف|سكر)/.test(t), speed: s.speed || 0.5 }, say: 'هذا الضغط مع الحجم، والنقطة هي اللحظة اللي قدامك.' };
    if (/(من ورا|من خلف)/.test(t)) return { set: { cam: 'back' }, say: 'هذا سير التوقيت من ورا.' }; if (/(من فوق)/.test(t)) return { set: { cam: 'top' }, say: 'من فوق.' }; if (/(من قدام|من الامام)/.test(t)) return { set: { cam: PAPER[s.style] ? 'auto' : 'front' }, say: 'من قدام.' }; if (/(من الجنب|من الجانب)/.test(t)) return { set: { cam: PAPER[s.style] ? 'iso' : 'side' }, say: PAPER[s.style] ? 'حتى الرسم له جنب.' : 'من الجنب.' }; if (/(قرب|كبر الصوره|زوم)/.test(t)) return { set: { cam: 'close' }, say: 'هذي غرفة الاحتراق.' };
    if (/(مثل ما كان|زي ما كان|ركبه|جمعه|لمه|رجع القطع|رجع الباقي|كل القطع|رجعه$)/.test(t)) return { set: { ...home, speed: s.speed || 1 }, say: 'رجعته كامل.' }; if (/(^| )(فك|فكه|فككه|فصص)( |$)/.test(t)) return { set: { ...home, explode: 1, speed: 0 }, say: 'هذي قطعه، كل وحدة على محورها.' };
    if (/(شفاف|اشعه|اكس ري|زجاج)/.test(t)) { if (P.length && !/(خارجي|الجسم|المجسم|كله)/.test(t)) return { set: { style: solid, look: { ...s.look, ...Object.fromEntries(P.map(k => [k, 'xray'])) } }, say: `${this.E.parts[P[0]].info.ar} صار شفاف.` }; if (/(خارجي|الجسم|البره|الغلاف|البدي)/.test(t)) return { set: { style: 'real', look: Object.fromEntries(BODY.map(k => [k, 'xray'])), iso: [] }, say: 'الحين تشوف كل اللي يتحرك جوا.' }; }
    const st = styleIn(t); if (st) return { set: { style: st, look: {}, iso: [], cam: 'auto', speed: s.speed || 1 }, say: { ink: 'هذا هو مرسوم باليد، ويتحرك.', plan: 'هذا مخططه بالمقاسات، ولا زال يشتغل.', real: 'هذا هو معدن.', xray: 'كأنه تحت الأشعة.' }[st] };
    if (/(لحال|لوحد|اعزل|وحدها|وحده)/.test(t)) { if (!P.length) return { say: 'أشّر على القطعة أو قل اسمها.' }; return { set: { iso: P.slice(0, 2), explode: 0, sel: null, cam: 'auto' }, say: `${this.E.parts[P[0]].info.ar}. ${this.E.parts[P[0]].info.note}` }; }
    if (/(بطي|ابطا|شوي شوي|سلو|مهل)/.test(t)) return { set: { speed: 0.16, explode: 0 }, say: 'بالبطيء.' }; if (/^(وقف|اوقف|ثبت|قف)/.test(t)) return { set: { speed: 0 }, say: 'وقفته هنا.' }; if (/^(شغل|حرك|دور|امش|رجع الحركه)/.test(t)) return { set: { speed: 1, explode: 0, iso: [] }, say: 'اشتغل.' };
    if (/(وش|ايش|شنو|اشرح|عرف)/.test(t)) { if (P.length) { const i = this.E.parts[P[0]].info; return { sel: P[0], say: `${i.ar}. ${i.note}` }; } if (/(هذي|هذا|هذه|وظيف)/.test(t)) return { say: 'اضغط القطعة أو أشّر عليها، وأقول لك وش تسوي.' }; if (/(نسبه|انضغاط|سعه)/.test(t)) return { say: this.report() }; } return null;
  }
  guess(mm) { const now = this.mm, f0 = this.E.facts(); this.E.setStroke(mm); const f = this.E.facts(); this.E.setStroke(now); return mm > now ? `المشوار أطول، فالخليط ينضغط أكثر: من ${num(f0.ratio)} إلى ${num(f.ratio)}، والضغط يعلى.` : `المشوار أقصر، فينضغط أقل: من ${num(f0.ratio)} إلى ${num(f.ratio)}.`; }
  describe() { const f = this.E.facts(); return { about: 'A cutaway single-cylinder four-stroke engine that can be hand-drawn, dimensioned, real metal or x-ray, and runs in all four. Part ids: ' + Object.entries(this.E.parts).map(([k, p]) => `${k}=${p.info.ar}`).join(', ') + '. Outer body = case, cylinder, head.', keys: '"style": "ink"|"plan"|"real"|"xray" (whole engine); "look": {partId: "ink"|"line"|"real"|"xray"|"off"} (overrides per part, send the whole map); "iso": [partIds] (show only these; [] shows all); "explode": 0..1; "speed": 0 (stopped), 0.16 (slow), 1; "sel": partId or null; "stroke": piston stroke in mm 52..73; "pv": boolean (pressure chart); "cam": "auto"|"iso"|"front"|"side"|"back"|"top"|"close"', facts: `bore ${num(f.bore, 0)} mm, stroke ${num(f.stroke, 0)} mm, rod ${num(f.rod, 0)} mm, ${num(f.litres, 0)} cc, compression ratio ${num(f.ratio)}. Notes: ` + Object.entries(this.E.parts).map(([k, p]) => `${k}: ${p.info.note}`).join(' ') }; }
  lesson(turn) {
    const { say, heard, ink } = this.app, both = (t, f) => Promise.all([say(t), f]), p = this.p, f = () => this.E.facts(), go = (patch, o) => this.store.set(patch, o);
    return [
      async () => { p.names = false; await go({ style: 'ink', explode: 0, look: {}, iso: [], cam: 'auto', speed: 0 }, { quiet: true }); for (const k in this.L.parts) this.L.parts[k].set('off'); this.aim(0, true); await heard('ورّني كيف يشتغل المحرك'); this.slideIn(); await turn.wait(420); await both('أرسمه لك مقصوص من النص. هذي الأسطوانة، وفوقها الراس، وتحتها علبة الكرنك.', this.pen(turn, ['cylinder', 'head', 'case', 'stand'], 8200)); },
      async () => { await both('جواها مكبس يطلع وينزل، يربطه ذراع بعمود الكرنك.', this.pen(turn, ['piston', 'rod', 'crank'], 6400)); },
      async () => { await both('هذا صمام يدخّل الخليط، وهذي شمعة تولّعه، وهذا صمام يطلّع العادم.', this.pen(turn, ['valveIn', 'plug', 'valveOut', 'camIn', 'camOut', 'intake', 'exhaust', 'belt'], 7600)); },
      async () => { ink.rest(); p.live = true; p.names = true; p.demo = 0.34; await say('ويتحرك وهو حبر: سحب، ضغط، اشتعال، عادم.'); await turn.wait(3600); },
      async () => { p.live = p.names = true; p.demo = 0.12; await both(`وهذا مخططه بالمقاسات: القطر ${num(f().bore, 0)} ملم، والمشوار ${num(f().stroke, 0)}.`, go({ style: 'plan' })); await turn.wait(2600); },
      async () => { p.live = p.names = true; p.demo = 0.5; await both('وهذا هو معدن.', go({ style: 'real' })); await turn.wait(3000); },
      async () => { p.live = p.names = true; p.demo = 0.4; await both('وبالأشعة تشوف كل شي يتحرك جوا.', go({ style: 'xray' })); await turn.wait(3000); },
      async () => { p.live = p.names = true; p.demo = undefined; go({ style: 'real', speed: 1 }); await say('غيّر الأسلوب من الشريط اللي تحت. أو فكّه، أو اضغط أي قطعة وأقول لك وش هي.'); },
    ];
  }
}
