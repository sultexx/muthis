// Over his real screen: when this page is installed as an app from the Claude desktop app, its window turns
// transparent, stays on top, and lets the mouse through everywhere except over Mut'his himself.
import { have, ready } from './talk.js';
const OPTIONS = { frame: false, transparent: true, alwaysOnTop: true, hasShadow: false, dragHeight: 0, resizable: true, width: 1280, height: 760, minWidth: 700, minHeight: 480 };
export const overlay = {
  async start(app) {
    const d = await ready.desktop; if (!d?.window) return; const icon = () => { const c = document.createElement('canvas'); c.width = c.height = 256; const x = c.getContext('2d'); x.fillStyle = '#0b4a49'; x.beginPath(); x.roundRect(8, 8, 240, 240, 56); x.fill(); const g = x.createRadialGradient(110, 130, 8, 128, 150, 80); g.addColorStop(0, '#ffb48a'); g.addColorStop(0.4, '#ff6a33'); g.addColorStop(1, '#b82303'); x.beginPath(); x.moveTo(128, 34); x.bezierCurveTo(146, 80, 196, 104, 196, 152); x.arc(128, 152, 68, 0, Math.PI); x.bezierCurveTo(60, 104, 110, 80, 128, 34); x.lineWidth = 16; x.strokeStyle = '#fff'; x.stroke(); x.fillStyle = g; x.fill(); return c.toDataURL('image/png'); };
    d.app.dock.setIcon(icon()).catch(() => 0);
    try {
      const { applied } = await d.window.setOptions(OPTIONS); if (applied !== 'now') return; app.over = true; document.body.classList.add('over'); const s = (await d.screen.getAllDisplays())[0]?.workAreaSize; if (s) await d.window.place({ anchor: 'center', width: s.width, height: s.height });
      let through = null; const set = v => { if (through === v) return; through = v; d.window.setIgnoreMouseEvents(v, { forward: true }).catch(() => 0); };
      addEventListener('mousemove', e => { const x = e.clientX, y = e.clientY, el = document.elementFromPoint(x, y), w = document.querySelector('#win').getBoundingClientRect(), mine = el?.closest('#tabs,#dock,#styles,aside') || (!app.solid && x > w.left && x < w.right && y > w.top && y < w.bottom); set(!(mine || e.buttons || app.scene?.hit(x, y))); });
      if (await d.globalShortcut.register('Alt+Shift+M', () => { d.window.show(); document.querySelector('#q').focus(); }).catch(() => false)) this.keys = 'Alt+Shift+M';
    } catch (e) { console.warn('overlay', e.message); }
  },
  async offer(box) { // a button, only where installing is possible
    const d = await ready.desktop, st = await d?.install?.state().catch(() => null); if (st !== 'available' && st !== 'installed') return; const h = document.createElement('h3'), p = document.createElement('p'), b = document.createElement('button'); h.textContent = 'فوق شاشتك الحقيقية'; p.textContent = 'ينحط كتطبيق شفاف فوق برامجك. هذي التجربة ما انفحصت على جهازك بعد.'; b.className = 'btn'; b.style.cssText = 'background:#0b4a49;color:#fff'; b.textContent = st === 'installed' ? 'افتحه' : 'ثبّته'; b.onclick = () => (st === 'installed' && d.install.open ? d.install.open() : d.install.request()).catch(() => 0); box.append(h, p, b);
  },
};
