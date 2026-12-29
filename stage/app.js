// The stage: his screen behind, ink and 3D over it, and one place that hears a phrase and changes the scene.
import { Space, clamp, mix } from './kit.js';
import { Ink } from './ink.js';
import { Turn, STOP, log, onLog, calm, pace, glide, settle } from './core.js';
import { have, ready, voice, ears, think, hush, norm } from './talk.js';
import { Circuit } from './scene-circuit.js';
import { Rc } from './scene-rc.js';
import { Engine } from './scene-engine.js';
import { Gears } from './scene-gears.js';
import { Cpu } from './scene-cpu.js';
import { Search } from './scene-search.js';
import { overlay } from './overlay.js';
import { Sheets, STYLES, PAPER, NAME, ICON as LOOK, styleIn } from './styles.js';

const $ = s => document.querySelector(s), body = document.body, doc = $('#doc'), win = $('#win'), dock = $('#dock'), cap = $('#cap'), panelBox = $('#panel'), sug = $('#sug'), q = $('#q'), talk = $('#talk'), touch = $('#touch');
const open3d = () => { try { return new Space($('#gl')); } catch (e) { globalThis.lost?.('هذي النافذة ما تدعم الرسم ثلاثي الأبعاد. افتح الصفحة في Chrome أو Edge.'); throw e; } };
const space = open3d(), ink = new Ink($('#ink')), app = { space, ink, W: 1, H: 1, R: { x: 0, y: 0, w: 1, h: 1 }, wide: false, win: { right: 0 }, pointed: null, over: false, four: $('#four'), card: $('#card'), sheet: new Sheets($('#sheet')) };
let scene = null, lesson = false, speaking = false;

// ---- where things go ----
function fit() {
  const W = app.W = innerWidth, H = app.H = innerHeight, wide = app.wide = W >= 980 && W > H * 1.1, bar = scene?.styles ? 56 : 0; body.classList.toggle('wide', wide); const set = (k, v) => body.style.setProperty(k, v + 'px');
  if (wide) { const w = clamp(W * 0.37, 380, 560); set('--ww', w); set('--wx', 18); const dh = dock.offsetHeight, y = 76, h = H - y - dh - 58 - 14; set('--wy', y); set('--wh', Math.max(120, h)); app.win = { left: 18, right: 18 + w, top: y, bottom: y + h }; app.R = { x: w + 34, y: 14, w: W - w - 52, h: H - 44 - 26 - bar }; }
  else { const dh = dock.offsetHeight, x = W > 700 ? 16 : 6; set('--wx', x); set('--wy', 54); set('--ww', W - x * 2); set('--wh', H - 54 - dh - 6); app.win = { left: x, right: W - x, top: 54, bottom: H - dh - 6 }; app.R = { x: 0, y: 48, w: W, h: H - 48 - dh - bar }; }
  set('--sx', app.R.x); set('--sy', app.R.y); set('--sw', app.R.w); set('--sh', app.R.h); space.size(W, H); ink.size(W, H, Math.min(devicePixelRatio || 1, 2)); ink.penSize = clamp(app.R.w / 900, 0.5, 0.8); scene?.resize?.(W, H); scene?.aim(0.4); still = 0;
}
app.far = (on, solid = on) => { body.classList.toggle('far', on); touch.classList.toggle('on', true); app.solid = solid; };
// the light in the room: dusk behind solid things, darker for the x-ray. Back to paper, it comes on when the paper does, not before.
app.room = k => { app.hold = null; body.dataset.room = k; };
app.lights = (a, b, wait, solid) => { const on = !PAPER[b], go = () => { app.far(on, solid ?? on); app.room(b); }; app.hold = null; settle('room'); if (on || PAPER[a]) return go(); app.hold = b; glide('room', wait, () => 0).then(() => { if (app.hold === b) go(); }); };
app.docBox = sel => { const e = typeof sel === 'string' ? doc.querySelector(sel) : sel; if (!e) return null; const a = e.getBoundingClientRect(), d = doc.getBoundingClientRect(); return { x: a.left - d.left + doc.scrollLeft, y: a.top - d.top + doc.scrollTop, w: a.width, h: a.height }; };
ink.space('doc', { get a() { return app.solid ? 0 : 1; }, map: ([x, y]) => { const d = doc.getBoundingClientRect(); return [d.left + x - doc.scrollLeft, d.top + y - doc.scrollTop]; }, k: () => 1, clip: () => { const d = doc.getBoundingClientRect(); return [[d.left, d.top - 6], [d.right, d.top - 6], [d.right, d.bottom], [d.left, d.bottom]]; } });
doc.addEventListener('scroll', () => { ink.dirty = true; });

// ---- what he hears and reads ----
app.say = async text => {
  const turn = Turn.now; turn.check(); speaking = true; cap.replaceChildren(...text.split(' ').flatMap((w, i) => { const s = document.createElement('span'); s.textContent = w; return i ? [' ', s] : [s]; })); cap.classList.add('on'); panelBox.classList.add('off'); log('in', 'say', { text });
  const spoken = voice.on && !turn.fast ? voice.speak(text) : null; let off = null; const cut = new Promise((_, no) => { off = turn.onStop(() => no(STOP)); }); cut.catch(() => 0);
  try { for (const s of cap.querySelectorAll('span')) { s.classList.add('on'); await turn.wait(150 + s.textContent.length * 56); } if (spoken) await Promise.race([spoken, cut]); await turn.wait(240); } finally { off?.(); }
};
const quiet = () => { speaking = false; cap.classList.remove('on'); panelBox.classList.remove('off'); };
app.heard = async text => { const h = $('#heard'), s = h.querySelector('p>span'); s.textContent = ''; h.classList.add('on'); log('in', 'heard', { text }); clearTimeout(app.ht); app.ht = setTimeout(() => h.classList.remove('on'), 4200); for (const w of text.split(' ')) { s.textContent += (s.textContent ? ' ' : '') + w; await Turn.now.wait(85); } await Turn.now.wait(220); };
const ICON = { search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5"/>', box: '<path d="M12 3 4 7.500v9L12 21l8-4.500v-9zM4 7.500l8 4.500 8-4.500M12 12v9"/>', check: '<path d="M4 12.500 9.500 18 20 6.500"/>', brain: '<path d="M12 4v16M8 6.500a3 3 0 0 0-2 5.500 3 3 0 0 0 2 5.500M16 6.500a3 3 0 0 1 2 5.500 3 3 0 0 1-2 5.500"/>' };
app.chip = (icon, name, doing) => { const id = 'a' + Math.random().toString(36).slice(2, 5), d = document.createElement('div'); d.className = 'chip'; d.innerHTML = `<i><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.200" stroke-linecap="round" stroke-linejoin="round">${ICON[icon]}</svg></i><strong></strong><span></span><em></em>`; d.children[1].textContent = name; d.children[2].textContent = doing; $('#chips').append(d); requestAnimationFrame(() => requestAnimationFrame(() => d.classList.add('on'))); const t0 = performance.now(); log('in', 'tool', { id, name, state: 'started' }); const off = () => { d.classList.remove('on'); setTimeout(() => d.remove(), 350); }; return { ok(t, time) { d.classList.add('ok'); d.children[2].textContent = t; const ms = performance.now() - t0; d.children[3].textContent = time ?? (ms < 50 ? 'فوري' : (ms / 1000).toFixed(1) + ' ث'); log('in', 'tool', { id, name, state: 'finished', ms: Math.round(performance.now() - t0) }); }, off: () => setTimeout(off, 1400) }; };
app.panel = () => { if (!scene) return; const p = scene.panel(); panelBox.replaceChildren(...(p ? [p] : [])); chipsRow(); styleBar(); };
// ---- the four styles: one bar for every scene ----
const bar = $('#styles div'); bar.replaceChildren(...STYLES.map(k => { const b = document.createElement('button'); b.type = 'button'; b.dataset.st = k; b.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${LOOK[k]}</svg>${NAME[k]}`; b.onclick = () => dress(k); return b; }));
const dress = k => run(() => { const extra = scene.dress?.(k) || {}; return Promise.all([scene.store.set({ ...extra.set, style: k }, { by: 'out' }), extra.say ? app.say(extra.say) : 0]); });
function styleBar() { const on = scene?.styles, now = on ? scene.store.s.style : ''; $('#styles').hidden = !on; body.dataset.style = now; if (!app.hold) app.room(now); for (const b of bar.children) { b.setAttribute('aria-pressed', b.dataset.st === now); b.hidden = !on?.includes(b.dataset.st); } }
app.saySoft = text => { if (lesson) return; run(() => app.say(text)); };

// ---- one turn at a time ----
async function run(f, { teach = false } = {}) {
  hush(); const turn = new Turn(); scene?.live && scene.tidy(); lesson = teach; if (teach) chipsRow();
  try { await f(turn); } catch (e) { if (e !== STOP) console.error(e); }
  if (Turn.now === turn) { quiet(); ink.rest(); ink.pen.mood = 'rest'; lesson = false; app.panel(); chipsRow(); }
}
let shownChips = '';
function chipsRow() {
  const more = !lesson && scene?.left > 0; const key = lesson + '|' + more + '|' + scene?.name + '|' + (scene?.suggest() || []).join(); if (key === shownChips) return; shownChips = key;
  sug.replaceChildren(...(lesson ? [button('تخطّ الشرح', skip, 'skip'), button('أبطأ', () => slower(), 'pace'), button('أسرع', () => faster(), 'pace')] : more ? [button('كمّل الشرح', resume, 'skip')] : []), ...(scene ? scene.suggest() : []).map(t => button(t, () => tell(t)))); sug.scrollLeft = 0; if (app.wide) fitDock();
}
const button = (t, f, c) => { const b = document.createElement('button'); b.type = 'button'; b.textContent = t; if (c) b.className = c; b.onclick = f; return b; };
let dockH = 0; const fitDock = () => { const h = dock.offsetHeight; if (Math.abs(h - dockH) > 2) { dockH = h; fit(); } };
const say2 = t => { const d = $('#rate'); d.textContent = t; d.classList.add('on'); clearTimeout(say2.t); say2.t = setTimeout(() => d.classList.remove('on'), 1300); }, keep = () => { try { localStorage.setItem('pace', pace.v); } catch { /* private window */ } say2('السرعة ' + Math.round(pace.v * 100) + '%'); log('out', 'pace', { value: Number(pace.v.toFixed(2)) }); };
const slower = () => { pace.set(pace.v / 1.3); keep(); }, faster = () => { pace.set(pace.v * 1.3); keep(); }; try { const v = parseFloat(localStorage.getItem('pace')); if (v) pace.set(v); } catch { /* private window */ }
const resume = () => scene?.left > 0 && run(turn => teach(turn, scene.left), { teach: true });
async function teach(turn, from = 0) { if (!scene.lesson) return scene.script(turn); const L = scene.lesson(turn); for (let i = from; i < L.length; i++) { scene.left = i; await L[i](); turn.check(); } scene.left = null; } // a lesson is a list of beats, so it can go on from where it was cut
const skip = () => { const t = Turn.now; if (!t) return; t.fast = true; t.rate = 40; voice.stop(); };
export const SCENES = { circuit: new Circuit(app), rc: new Rc(app), engine: new Engine(app), gears: new Gears(app), cpu: new Cpu(app), search: new Search(app) };
app.open = (name, { teach: lessonToo = true } = {}) => run(async turn => {
  if (scene?.live) { scene.leave(); scene.live = false; } ink.clear(); clearTags(); app.sheet.hide(); $('#chips').replaceChildren(); app.hold = null; app.far(false); app.pointed = null; scene = SCENES[name]; app.scene = scene; document.querySelectorAll('#tabs [data-s]').forEach(b => { const on = b.dataset.s === name; b.setAttribute('aria-pressed', on); if (on) { const r = b.getBoundingClientRect(), p = b.parentElement, q = p.getBoundingClientRect(); p.scrollBy({ left: r.left + r.width / 2 - q.left - q.width / 2, behavior: 'smooth' }); } });
  const p = scene.page(); $('#wt').textContent = p.title; doc.innerHTML = p.html; doc.scrollTop = 0; win.classList.toggle('dark', !!p.dark); log('in', 'scene.open', { scene: name }); body.classList.toggle('cards', name === 'search'); fit(); scene.left = null; scene.enter(); scene.aim(0, true); scene.live = true; app.panel(); chipsRow(); still = 0; if (lessonToo) await teach(turn);
}, { teach: lessonToo });

// ---- a phrase, typed, tapped or spoken ----
async function tell(text) {
  text = text.trim(); if (!text || !scene?.live) return; q.value = ''; q.blur(); const t = norm(text);
  if (/^(تخط|تخطي|كمل بسرعه)/.test(t) && lesson) return skip(); if (/^(كمل|كمل الشرح|كمل شرحك|كمل من وين وقفت|وين وقفنا)$/.test(t) && scene.left > 0) return resume();
  const slow = /(ابطا|بشويش|على مهلك|شوي شوي|خفف السرعه|هد السرعه)/.test(t), quickly = /(اسرع|استعجل|زد السرعه)/.test(t); if ((slow || quickly) && !/(محرك|حركه|لفه)/.test(t)) { slow ? slower() : faster(); if (!lesson) run(() => app.say(slow ? 'تمام، أمشي أبطأ.' : 'تمام، أمشي أسرع.')); return; }
  await run(async turn => {
    await Promise.race([app.heard(text), turn.wait(350)]); const go = async (out, how) => {
      if (out.open && out.open !== scene.name) { app.open(out.open); return; } if (out.undo) return back(); if (out.sel) scene.store.set({ sel: out.sel }, { quiet: true }); const before = scene.store.s, jobs = [out.set ? scene.store.set(out.set) : 0]; if (out.do) jobs.push(out.do(turn)); if (out.say) jobs.push(app.say(out.say)); await Promise.all(jobs); if (how === 'claude' && out.set) { const r = scene.report?.(before); if (r) await app.say(r); }
    };
    if (!/(مثل ما كان|زي ما كان|الباقي|القطع|الرسم|رجعها)/.test(t) && /^(ارجع|رجع|تراجع|الغ|الغها)( لي)?( خطوه)?( ورا)?$/.test(t)) return back(); if (/^(قدم|كمل اللي رجعته|اعد الخطوه|خطوه قدام)$/.test(t)) return forth();
    const known = scene.hear(text); if (known?.done) return; if (known) { log('in', 'brain', { by: 'local', ms: 0 }); return go(known); }
    for (const [k, r] of [['engine', /(محرك|موتور|مكينه)/], ['gears', /(ترس|تروس|جير)/], ['rc', /(مكثف)/], ['circuit', /(دائره|مقاوم|مساله)/], ['cpu', /(معالج|بروسيسور|سي بي يو|cpu)/]]) if (r.test(t) && scene.name !== k && /^(ورني|افتح|اشرح|شغل|ابي|روح)/.test(t)) return app.open(k);
    const st = scene.styles && styleIn(t); if (st) { const extra = scene.dress?.(st) || {}; return go({ set: { ...extra.set, style: st }, say: extra.say }); }
    if (/(وش تقدر|وش تعرف|مساعده)/.test(t)) return app.say('جرّب الجمل اللي تحت، أو قل اللي تبي بكلامك.');
    if (have.sample) { ink.pen.mood = 'think'; ink.at(...perch()); const c = app.chip('brain', 'Claude', 'يفكر'), out = await Promise.race([think(text, scene, scene.name && app.pointed ? scene.name_of?.(app.pointed) || app.pointed : null), new Promise((_, no) => turn.onStop(() => no(STOP)))]); ink.pen.mood = 'rest'; if (out && !out.error) { c.ok('فهمها وغيّر المشهد'); c.off(); return go({ ...out, set: out.set || undefined }, 'claude'); } c.off(); return app.say(out?.error === 'rate_limited' ? 'وصلت حد الاستخدام، جرّب بعد شوي.' : 'ما قدرت أوصل لـ Claude، جرّب جملة من اللي تحت.'); }
    return app.say('هذي ما أعرفها بدون Claude. جرّب جملة من اللي تحت.');
  });
}
const perch = () => [app.R.x + app.R.w * 0.5, app.R.y + 74];
const back = () => { const s = scene.store.undo(); app.panel(); return app.say(s ? 'رجعنا خطوة.' : 'ما فيه خطوة قبلها.'); }, forth = () => { const s = scene.store.redo(); app.panel(); return app.say(s ? 'قدّمنا خطوة.' : 'ما فيه خطوة بعدها.'); };
app.tell = tell; app.run = run;

// ---- labels over the scene ----
const T = new Map(); let columns = [];
function clearTags() { T.forEach(d => d.el.remove()); T.clear(); columns = []; }
function tagLayer() {
  const L = scene.tags(), seen = new Set(), R = app.R, edge = !app.wide && PAPER[scene.store.s.style] ? 14 : 4; columns = [];
  for (const t of L) {
    if (t.place) { const [x, y] = t.at(); if (x < R.x - 4 || x > R.x + R.w + 4 || y < R.y - 4 || y > R.y + R.h + 4) continue; } let d = T.get(t.id); seen.add(t.id); if (!d) { const el = document.createElement('div'); $('#tags').append(el); T.set(t.id, d = { el, html: '' }); requestAnimationFrame(() => el.classList.add('on')); }
    const cls = `tag${t.big ? ' big' : ''}${t.bare ? ' bare' : ''}${t.note ? ' note' : ''}${t.num ? ' num' : ''}${t.hand ? ' hand' : ''}${t.thin ? ' thin' : ''}${t.val ? ' val' : ''}${t.on ? ' sel' : ''}`; if (d.cls !== cls) { const on = d.el.classList.contains('on'); d.el.className = cls + (on ? ' on' : ''); d.cls = cls; d.html = ''; } if (d.tone !== t.tone) { d.tone = t.tone; d.el.style.setProperty('--c', t.tone || ''); } if (d.html !== t.html) { d.html = t.html; d.el.innerHTML = t.html; d.w = d.el.offsetWidth; d.h = d.el.offsetHeight; }
    const p = t.at(); if (t.place) { columns.push({ t, d, p }); continue; }
    let x = t.side ? p[0] + (t.side > 0 ? 16 : -16 - d.w) + (t.dx || 0) : p[0] - d.w / 2 + (t.dx || 0), y = p[1] - d.h / 2 + (t.dy || 0); if (!t.free) { x = clamp(x, R.x + edge, R.x + R.w - d.w - edge); y = clamp(y, R.y + 4, R.y + R.h - d.h - 4); } d.el.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`;
  }
  for (const [id, d] of T) if (!seen.has(id)) { d.el.classList.remove('on'); T.delete(id); setTimeout(() => d.el.remove(), 260); }
  const C = scene.columns?.() || { l: R.x + R.w / 2 - 330, r: R.x + R.w / 2 + 330 }, lid = R.y + (scene.store.s.style === 'plan' ? 28 : 8);
  for (const side of ['left', 'right']) { // notes stand in a column at the side, each with a line to its part
    const c = columns.filter(k => k.t.place === side); for (const k of c) { k.d.top ??= k.p[1]; k.d.top += (k.p[1] - k.d.top) * (Math.abs(k.p[1] - k.d.top) > 70 ? 0.1 : 0.008); } c.sort((a, b) => a.d.top - b.d.top); let floor = lid + 6;
    for (const k of c) { const y = clamp(Math.max(floor, k.d.top - k.d.h / 2), lid, R.y + R.h - k.d.h - 8); floor = y + k.d.h + 7; const x = side === 'left' ? Math.max(R.x + 10, C.l - k.d.w) : Math.min(R.x + R.w - k.d.w - 10, C.r); k.x = x; k.y = y; k.d.el.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`; }
  }
}
ink.over.add(g => { space.line(g); scene?.drawDims?.(g); for (const { t, d, p, x, y } of columns) { if (x === undefined) continue; const fine = t.num || t.thin, a = [t.place === 'left' ? x + d.w + (t.hand ? 5 : 0) : x - (t.hand ? 5 : 0), y + d.h / 2]; g.strokeStyle = t.hand ? t.tone : '#fff'; g.lineWidth = t.hand ? 3 : fine ? 1.3 : 2; g.lineCap = 'round'; g.beginPath(); g.moveTo(...a); t.hand ? g.quadraticCurveTo((a[0] + p[0]) / 2, (a[1] + p[1]) / 2 - Math.min(16, Math.abs(a[0] - p[0]) * 0.14), ...p) : g.lineTo(...p); g.stroke(); g.fillStyle = fine ? '#fff' : t.tone || '#0f9c92'; g.beginPath(); g.arc(p[0], p[1], fine ? 3 : 4.5, 0, 7); g.fill(); if (!fine && !t.hand) g.stroke(); } });

// ---- hands: turn, zoom, point, tap ----
const down = new Map(); let moved = 0, spread = 0, inertia = 0;
touch.addEventListener('pointerdown', e => { down.set(e.pointerId, [e.clientX, e.clientY]); touch.setPointerCapture(e.pointerId); if (scene?.grab && !lesson && scene.grab(e.clientX, e.clientY)) { app.held = true; } moved = down.size > 1 ? 99 : 0; spread = 0; inertia = 0; });
touch.addEventListener('pointermove', e => {
  if (!down.has(e.pointerId)) { if (scene && !lesson) { const id = scene.hit(e.clientX, e.clientY); if (id !== app.pointed) { app.pointed = id; scene.hover?.(id); touch.style.cursor = id ? 'pointer' : ''; } } return; }
  const p = down.get(e.pointerId), dx = e.clientX - p[0], dy = e.clientY - p[1]; down.set(e.pointerId, [e.clientX, e.clientY]); if (app.held) { scene.slide(e.clientX, e.clientY); moved += Math.abs(dx) + Math.abs(dy); return; } if (!app.solid) { moved += Math.abs(dx) + Math.abs(dy); if (!scene?.free) doc.scrollTop -= dy; return; } const g = space.rig.g;
  if (down.size > 1) { const [a, b] = [...down.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]); if (spread) { g.zoom = clamp(g.zoom + Math.log(d / spread), Math.log(12), Math.log(320)); space.rig.time = 0.12; } spread = d; return; }
  moved += Math.abs(dx) + Math.abs(dy); if (moved > 5) { space.rig.time = 0.16; g.yaw -= dx * 0.008; g.pitch = clamp(g.pitch + dy * 0.006, -0.12, Math.PI / 2); inertia = -dx * 0.008; scene.turned = true; }
});
const up = e => { if (!down.delete(e.pointerId)) return; if (app.held) { app.held = false; scene.letGo(); } if (e.type === 'pointerup' && moved < 7 && scene && !lesson) { const id = scene.hit(e.clientX, e.clientY); app.pointed = id; ink.pen.x < 0 && ink.hold(...perch()); if (id) { ink.at(e.clientX, e.clientY); ink.tap(e.clientX, e.clientY); } else if (!app.solid) document.elementsFromPoint(e.clientX, e.clientY).find(k => doc.contains(k) && k !== doc)?.closest('[data-l]')?.click(); scene.pick(id, [e.clientX, e.clientY]); } if (app.solid && Math.abs(inertia) > 0.01) space.rig.to({ yaw: space.rig.g.yaw + inertia * 9 }, 0.5); };
touch.addEventListener('pointerup', up); touch.addEventListener('pointercancel', up);
touch.addEventListener('wheel', e => { e.preventDefault(); if (!app.solid) { doc.scrollTop += e.deltaY; return; } const g = space.rig.g; g.zoom = clamp(g.zoom - e.deltaY * 0.0012, Math.log(12), Math.log(320)); space.rig.time = 0.18; }, { passive: false });

// ---- the dock ----
document.querySelectorAll('#tabs [data-s]').forEach(b => { b.onclick = () => app.open(b.dataset.s); });
$('#ask').addEventListener('submit', e => { e.preventDefault(); tell(q.value); }); $('#undo').onclick = () => run(() => back());
const live = t => { q.value = t; }; let held = false;
async function press() { if (held) return; held = true; hush(); Turn.now?.cancel(); scene?.live && scene.tidy(); quiet(); if (!have.dictation) { held = false; q.focus(); return; } ink.pen.mood = 'listen'; ink.at(...perch()); talk.classList.add('live'); log('in', 'state', { value: 'listening' }); const ok = await ears.start(live); if (!ok) { held = false; talk.classList.remove('live'); ink.pen.mood = 'rest'; ink.rest(); q.focus(); } }
async function release() { if (!held) return; held = false; talk.classList.remove('live'); ink.pen.mood = 'rest'; const t = await ears.stop(); if (t) tell(t); else ink.rest(); }
talk.addEventListener('pointerdown', e => { e.preventDefault(); press(); }); addEventListener('pointerup', release); talk.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); if (!e.repeat) press(); } }); talk.addEventListener('keyup', release);
addEventListener('keydown', e => { if (e.key === 'F9') { e.preventDefault(); if (!e.repeat) press(); } if (e.key === 'Escape') { document.querySelectorAll('aside').forEach(a => { a.hidden = true; }); Turn.now?.cancel(); hush(); scene?.tidy(); quiet(); ink.rest(); lesson = false; app.panel(); chipsRow(); } if ((e.ctrlKey || e.metaKey) && e.key === 'z' && document.activeElement !== q) { e.preventDefault(); run(() => e.shiftKey ? forth() : back()); } }); addEventListener('keyup', e => { if (e.key === 'F9') release(); });
const snd = $('#snd'), sound = () => { snd.setAttribute('aria-pressed', voice.on); snd.querySelector('.w').style.display = voice.on ? '' : 'none'; snd.querySelector('.x').style.display = voice.on ? 'none' : ''; };
snd.onclick = async () => { voice.on = !voice.on; if (!voice.on) voice.stop(); else if (!await voice.kind()) { voice.on = false; app.saySoft('ما فيه صوت عربي متاح في هذي النافذة.'); } sound(); }; sound();

// ---- the log, and what is real ----
const paint = l => { const d = document.createElement('div'); d.className = l.way; const { way, t, ...rest } = l, e = document.createElement('em'); e.textContent = (way === 'in' ? '→ ' : '← ') + t; d.append(e, ' ' + JSON.stringify(rest)); return d; };
const past = onLog(l => { if (!$('#logp').hidden) { $('#lines').prepend(paint(l)); } });
$('#logb').onclick = () => { const p = $('#logp'); $('#infp').hidden = true; p.hidden = !p.hidden; if (!p.hidden) $('#lines').replaceChildren(...[...past].reverse().map(paint)); };
$('#inf').onclick = async () => {
  const p = $('#infp'); $('#logp').hidden = true; p.hidden = !p.hidden; if (p.hidden) return; const v = await voice.kind();
  $('#infb').innerHTML = `<h3>يشتغل فعلًا</h3><ul><li>الحسابات: الدائرة والمكثف لأي قيم تحطها، والمعالج ينفذ أوامره ويحسب ترميزها، ومنحنى ضغط المحرك (نموذج دراسي مبسّط).</li><li>التروس تنبني من عدد الأسنان: الشكل والنسبة ونقطة التماس.</li><li>الأساليب الأربعة. في المحرك والتروس يطلع الحبر والمخطط من المجسم نفسه، بدون رسم مسبق.</li><li>التراجع، والتحديد باللمس أو الماوس، وفهم الجمل المعروفة على الجهاز نفسه.</li><li>أبطأ وأسرع وقت الشرح، والسرعة تنحفظ. وإذا قاطعته تقدر تقول: كمّل الشرح.</li><li>${have.sample ? 'أي جملة ثانية تروح لـ Claude، ويرد بتغيير المشهد. تنحسب من استخدامك.' : 'Claude غير متاح في هذي النافذة، فتشتغل الجمل المعروفة فقط.'}</li><li>${have.dictation ? 'الكلام: اضغط القطرة أو F9 باستمرار وتكلم.' : 'الكلام بالمايك غير متاح هنا، فاكتب أو اختر جملة. يشتغل من متصفح Chrome أو تطبيق Claude على اللابتوب.'}</li><li>${v === 'claude' ? 'الصوت: صوت Claude، من زر السماعة.' : v ? 'الصوت: صوت جهازك، من زر السماعة.' : 'ما فيه صوت عربي متاح هنا.'}</li></ul><h3>تمثيل</h3><ul><li>الشاشة والملفات اللي ورا المشهد.</li><li>سؤال البداية في كل مشهد.</li><li>بطاقات مشهد البحث: نتيجتها وأوقاتها مكتوبة من قبل.</li><li>صوت مطحس الحقيقي (ElevenLabs) مو موجود هنا.</li></ul>`; overlay.offer($('#infb'));
};
document.querySelectorAll('aside header button').forEach(b => { b.onclick = () => { b.closest('aside').hidden = true; }; });

// ---- run ----
let last = 0, still = 0; app.wake = () => { still = 0; }; onLog(app.wake);
function loop(now) {
  requestAnimationFrame(loop); const dt = Math.min(0.05, (now - last) / 1000 || 0.016); last = now; if (document.hidden || !scene?.live) return;
  space.rig.step(dt); const busy = scene.frame(dt) || space.rig.far() > 0.0015; still = busy ? 0 : still + 1; if (still < 4) { space.draw(); ink.dirty = true; } tagLayer(); ink.frame();
}
new ResizeObserver(() => { if (dock.offsetHeight !== dockH) { dockH = dock.offsetHeight; fit(); } }).observe(dock); addEventListener('resize', fit);
const clock = () => { $('#clock').textContent = new Date().toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' }); }; clock(); setInterval(clock, 20000);
document.fonts.load('700 30px "Readex Pro"', 'مطحس V'); document.fonts.load('700 30px "Playpen Sans Arabic"', 'مطحس');
Promise.race([document.fonts.ready.then(() => Promise.all([document.fonts.load('700 30px "Readex Pro"', 'مطحس V'), document.fonts.load('500 30px "Readex Pro"', 'مطحس V')])), new Promise(ok => setTimeout(ok, 2500))]).then(async () => {
  fit(); requestAnimationFrame(loop); globalThis.stage = { app, SCENES, tell, voice, have, Turn }; overlay.start(app); const h = location.hash.slice(1); await app.open(h in SCENES ? h : 'circuit');
});
