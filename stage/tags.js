// The web prototype and transparent desktop use the same labels and leader lines.
import { clamp } from './core.js';
import { PAPER } from './styles.js';

export function attachTags(app, host) {
  const { ink, space } = app;
  const T = new Map(); let columns = [];
  function clearTags() { T.forEach(d => d.el.remove()); T.clear(); columns = []; }
  function tagLayer() {
    const scene = app.scene;
    const L = scene.tags(), seen = new Set(), R = app.R, edge = !app.wide && PAPER[scene.store.s.style] ? 14 : 4; columns = [];
    for (const t of L) {
      if (t.place) { const [x, y] = t.at(); if (x < R.x - 4 || x > R.x + R.w + 4 || y < R.y - 4 || y > R.y + R.h + 4) continue; } let d = T.get(t.id); seen.add(t.id); if (!d) { const el = document.createElement('div'); host.append(el); T.set(t.id, d = { el, html: '' }); requestAnimationFrame(() => el.classList.add('on')); }
      const cls = `tag${t.big ? ' big' : ''}${t.bare ? ' bare' : ''}${t.note ? ' note' : ''}${t.num ? ' num' : ''}${t.hand ? ' hand' : ''}${t.thin ? ' thin' : ''}${t.val ? ' val' : ''}${t.on ? ' sel' : ''}`; if (d.cls !== cls) { const on = d.el.classList.contains('on'); d.el.className = cls + (on ? ' on' : ''); d.cls = cls; d.html = ''; } if (d.tone !== t.tone) { d.tone = t.tone; d.el.style.setProperty('--c', t.tone || ''); } if (d.html !== t.html) { d.html = t.html; d.el.innerHTML = t.html; d.w = d.el.offsetWidth; d.h = d.el.offsetHeight; }
      const p = t.at(); if (t.place) { columns.push({ t, d, p }); continue; }
      let x = t.side ? p[0] + (t.side > 0 ? 16 : -16 - d.w) + (t.dx || 0) : p[0] - d.w / 2 + (t.dx || 0), y = p[1] - d.h / 2 + (t.dy || 0); if (!t.free) { x = clamp(x, R.x + edge, R.x + R.w - d.w - edge); y = clamp(y, R.y + 4, R.y + R.h - d.h - 4); } d.el.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`;
    }
    for (const [id, d] of T) if (!seen.has(id)) { d.el.classList.remove('on'); T.delete(id); setTimeout(() => d.el.remove(), 260); }
    const C = scene.columns?.() || { l: R.x + R.w / 2 - 330, r: R.x + R.w / 2 + 330 }, lid = R.y + (scene.store.s.style === 'plan' ? 28 : 8);
    for (const side of ['left', 'right']) { // notes stand in a column at the side, each with a line to its part
      const c = columns.filter(k => k.t.place === side); for (const k of c) { const target=k.t.labelY ?? k.p[1]; k.d.top ??= target; k.d.top += (target - k.d.top) * (Math.abs(target - k.d.top) > 70 ? 0.1 : 0.008); } c.sort((a, b) => a.d.top - b.d.top); let floor = lid + 6;
      for (const k of c) { const y = clamp(Math.max(floor, k.d.top - k.d.h / 2), lid, R.y + R.h - k.d.h - 8); floor = y + k.d.h + 7; const x = side === 'left' ? Math.max(R.x + 10, C.l - k.d.w) : Math.min(R.x + R.w - k.d.w - 10, C.r); k.x = x; k.y = y; k.d.el.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`; }
    }
  }
  ink.over.add(g => { const scene = app.scene; space.line(g); scene?.drawDims?.(g); for (const { t, d, p, x, y } of columns) { if (x === undefined) continue; const fine = t.num || t.thin, a = [t.place === 'left' ? x + d.w + (t.hand ? 5 : 0) : x - (t.hand ? 5 : 0), y + d.h / 2]; g.strokeStyle = t.hand ? t.tone : '#fff'; g.lineWidth = t.hand ? 3 : fine ? 1.3 : 2; g.lineCap = 'round'; g.beginPath(); g.moveTo(...a); t.hand ? g.quadraticCurveTo((a[0] + p[0]) / 2, (a[1] + p[1]) / 2 - Math.min(16, Math.abs(a[0] - p[0]) * 0.14), ...p) : g.lineTo(...p); g.stroke(); g.fillStyle = fine ? '#fff' : t.tone || '#0f9c92'; g.beginPath(); g.arc(p[0], p[1], fine ? 3 : 4.5, 0, 7); g.fill(); if (!fine && !t.hand) g.stroke(); } });
  return { clearTags, tagLayer };
}
