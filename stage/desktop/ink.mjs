import { Ink } from '../ink.js';
import { clamp, calm } from '../core.js';
import { drop } from './drop.mjs';

const ink = new Ink(document.querySelector('#marks'));
const pen = document.querySelector('#pen'), caption = document.querySelector('#caption');
const chip = document.querySelector('#chip'), marks = new Map();
const timers = new Set();
let design = 'pearl', mood, frame, speech, waiting, dpr, latestTool, clearCaption, expire;

function later(ms, f) {
  const id = setTimeout(() => { timers.delete(id); f(); }, ms);
  timers.add(id);
  return id;
}
function size() {
  dpr = devicePixelRatio;
  ink.size(innerWidth, innerHeight, dpr);
  pen.width = pen.height = Math.round(110 * dpr);
  for (const mark of marks.values()) mark.parts = path(mark.message);
  paint();
}
function path({ kind, box, note }) {
  // Core boxes are monitor-local physical edges. Only the drawing coordinates are in DIPs.
  const [x, y, r, b] = box.map(v => v / dpr), cx = (x + r) / 2, cy = (y + b) / 2;
  const style = { w: 4, halo: '#ffffffef', taper: 0.35 };
  let parts, labelX = cx, labelY = y > 74 ? y - 30 : b + 47;
  if (kind === 'circle') {
    const rx = Math.max(10, (r - x) * 0.55 + 6), ry = Math.max(9, (b - y) * 0.65 + 5);
    const points = Array.from({ length: 55 }, (_, i) => {
      const angle = i * Math.PI / 26 - 2.1, k = 1 + 0.017 * Math.sin(4 * angle);
      return [cx + rx * k * Math.cos(angle), cy + ry * k * Math.sin(angle)];
    });
    parts = [ink.stroke(points, style)];
  } else if (kind === 'underline') {
    parts = [ink.stroke([[x,b+1],[cx,b+1.5],[r,b+1]], style)];
  } else if (kind === 'point') {
    // The pen winds in towards the centre of the target.
    parts = [ink.stroke(Array.from({ length: 36 }, (_, i) => {
      const a = i * 0.46, radius = 8 * (1 - i / 35);
      return [cx + Math.cos(a) * radius, cy + Math.sin(a) * radius];
    }), { ...style, w: 5, taper: 0 })];
  } else {
    const dir = innerHeight - b > y ? 1 : -1, side = cx > innerWidth / 2 ? -1 : 1;
    const end = dir > 0 ? b : y;
    const distance = Math.min(105, Math.max(30, (dir > 0 ? innerHeight - b : y) - 62));
    labelX = cx + side * 96;
    const start = end + dir * distance;
    parts = ink.arrow([[labelX, start], [cx + side * 34, start - dir * distance * 0.31], [cx, end]], { ...style, head: 17 });
    labelY = start + (dir > 0 ? 33 : -15);
  }
  if (note) {
    const it = ink.text(note, labelX, clamp(labelY, 34, innerHeight - 20),
      { size: 23, align: 'mid', color: '#12272b' });
    it.size *= Math.min(1, (innerWidth - 36) / Math.max(1, ink.measure(it)));
    const half = ink.measure(it) / 2 + 14;
    it.x = clamp(labelX, half, innerWidth - half);
    parts.push(it);
  }
  ink.items = []; // marks owns the strokes, keyed by contract id
  return parts;
}

function drawPen(state, x, y, time) {
  pen.hidden = !state;
  if (!state) return;
  pen.style.transform = 'translate(' + (x - 55) + 'px,' + (y - 55) + 'px)';
  const g = pen.getContext('2d');
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, 110, 110);
  drop(g, design, state, 55, 55, 0.94, calm ? 0 : time);
}

function paint(now = performance.now()) {
  cancelAnimationFrame(frame);
  const g = ink.x;
  let tip, moving = false;
  if (ink.dirty) {
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, ink.w, ink.h);
    ink.dirty = false;
    for (const { parts, start } of marks.values()) {
      // Begin with a visible short stroke on receipt, even if other marks are still in flight.
      let elapsed = calm ? Infinity : Math.max(12, now - start + 12);
      for (const part of parts) {
        const length = clamp(part.len * (part.kind === 'text' ? 3 : 1.35), 90, 660);
        part.p = clamp(elapsed / length, 0, 1);
        if (part.p > 0 && part.kind === 'text') {
          const w = ink.measure(part);
          g.fillStyle = '#ffffffef';
          g.beginPath(); g.roundRect(part.x - w/2 - 9, part.y - 26, w + 18, 38, 9); g.fill();
        }
        ink.paint(part);
        if (part.p < 1 && elapsed >= 0) {
          tip = ink.point(part, part.p);
          moving = true;
        }
        elapsed -= length;
      }
    }
  }
  ink.dirty = moving;
  if (tip) drawPen('pointing', ...tip, now);
  else if (caption.textContent) {
    const r = caption.getBoundingClientRect();
    drawPen(mood, Math.min(innerWidth - 42, r.right + 52), r.top + r.height/2, now);
  } else drawPen(mood, innerWidth * 0.5, innerHeight * 0.92 - 32, now);
  if (moving || (!calm && mood && mood !== 'idle')) frame = requestAnimationFrame(paint);
}

function reset() {
  for (const id of timers) clearTimeout(id);
  timers.clear();
  waiting = [];
  speech = mood = latestTool = null;
  chip.hidden = true;
  caption.textContent = '';
  marks.clear();
  ink.dirty = true;
  paint();
}

function say(m) {
  if (m.id && speech == null) { waiting.push(m); return; }
  const delay = m.id ? Math.max(0, speech + m.at_ms - performance.now()) : 0;
  later(delay, () => {
    clearTimeout(clearCaption);
    caption.textContent = m.text;
    paint();
    clearCaption = later(m.dur_ms || 4000, () => { caption.textContent = ''; paint(); });
  });
}

function receive(m) {
  switch (m.t) {
    case 'design': design = m.design; break;
    case 'turn.cancel':
    case 'turn.start': reset(); return;
    case 'state':
      mood = m.value;
      clearTimeout(expire);
      if (mood === 'speaking' && speech == null) {
        speech = performance.now();
        waiting.splice(0).forEach(say);
      }
      if (mood === 'idle') {
        chip.hidden = true;
        expire = later(8000, reset);
      }
      break;
    case 'heard': caption.textContent = m.text; break;
    case 'say': say(m); return;
    case 'tool':
      latestTool = m;
      chip.dataset.state = m.state;
      chip.querySelector('bdi').textContent = ({ read_file: 'قراءة ملف', search: 'بحث', look: 'الشاشة' })[m.name] || m.name;
      chip.querySelector('span').textContent = [m.detail, m.state === 'failed' ? 'تعذّر' : null,
        Number.isFinite(m.ms) ? (m.ms / 1000).toFixed(1) + ' ث' : null].filter(Boolean).join(' · ');
      chip.hidden = false;
      if (m.state !== 'started') later(2500, () => { if (latestTool === m) chip.hidden = true; });
      break;
    case 'mark':
      marks.set(m.id, { message: m, start: performance.now(), parts: path(m) });
      ink.dirty = true;
      break;
    case 'mark.clear':
      if (m.all) marks.clear();
      else for (const id of m.ids || []) marks.delete(id);
      ink.dirty = true;
      break;
  }
  paint();
}

size();
reset();
addEventListener('resize', size);
document.fonts.load('700 23px "Playpen Sans Arabic"', 'عربي ABC').then(size);
window.stage.receive(receive);
