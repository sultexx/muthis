import { drop } from './drop.mjs';
const states = { idle: 'هادي', listening: 'يسمع', thinking: 'يفكّر', speaking: 'يتكلّم', pointing: 'يأشّر' };
for (const label of Object.values(states)) {
  const row = document.createElement('div');
  row.textContent = label;
  document.querySelector('#labels').append(row);
}
for (const button of document.querySelectorAll('[data-design]')) {
  const design = button.dataset.design;
  for (const state of Object.keys(states)) {
    const c = document.createElement('canvas');
    c.width = 200;
    c.height = 110;
    button.insertBefore(c, button.lastElementChild);
    const g = c.getContext('2d');
    g.scale(2, 2);
    if (state === 'pointing') {
      g.strokeStyle = '#f2380a';
      g.lineCap = 'round';
      g.lineWidth = 3;
      g.beginPath();
      g.moveTo(68, 46);
      g.quadraticCurveTo(52, 50, 36, 42);
      g.stroke();
      drop(g, design, state, 36, 42, 0.86);
    } else drop(g, design, state, 50, 29, 0.85);
  }
  button.onclick = () => window.pick(design);
}
document.querySelector('#exit').onclick = () => window.pick('exit');
addEventListener('keydown', e => { if (e.key === 'Escape') window.pick('exit'); });
