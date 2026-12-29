// A rounded bead with a face, or a split calligraphic nib. When pointing, (x,y)
// is the exact point touching the paper. For the other states it is the centre.
export function drop(g, design, state, x, y, scale = 1, time = 0) {
  const pearl = design === 'pearl', pointing = state === 'pointing', listen = state === 'listening';
  const coral = '#f2380a', ink = '#12272b', teal = '#097e75';
  const dot = (x, y, r, color, h = r) => {
    g.fillStyle = color; g.beginPath(); g.ellipse(x, y, r, h, 0, 0, Math.PI * 2); g.fill();
  };
  const stroke = (d, color, width) => {
    g.strokeStyle = color; g.lineWidth = width; g.stroke(new Path2D(d));
  };
  g.save();
  g.translate(x, y);
  g.scale(scale, scale);
  g.lineJoin = g.lineCap = 'round';
  if (pointing) { g.rotate(0.78); g.translate(0, -29); }
  else if (state === 'thinking') { g.translate(-4, 4); g.rotate(-0.22); }
  else if (listen) g.scale(1.1, 0.93);
  else if (state === 'speaking') g.scale(0.94, 1.03 + 0.03 * Math.sin(time / 95));
  const shape = new Path2D(pointing
    ? 'M0 29 C-2 17 -16 7 -16 -4 A16 16 0 1 1 16 -4 C16 8 3 15 0 29Z'
    : pearl ? 'M-1 -24 C-6 -12 -18 -8 -18 4 A18 17 0 0 0 18 4 Q18 -5 8 -14 L2 -24 Q0 -27 -1 -24Z'
    : 'M9 -23 C6 -17 -18 -9 -17 5 Q-16 21 0 21 C14 21 20 8 15 -2 Q8 -13 11 -22 Q11 -26 9 -23Z');
  g.save();
  g.shadowColor = '#061c2455'; g.shadowBlur = 5 * scale; g.shadowOffsetY = 2 * scale;
  g.lineWidth = 4; g.strokeStyle = '#fff'; g.stroke(shape);
  g.restore();
  const fill = g.createRadialGradient(-7, -9, 1, 2, 3, 24);
  fill.addColorStop(0, '#ff9660'); fill.addColorStop(0.55, coral); fill.addColorStop(1, '#b12507');
  g.fillStyle = pearl ? fill : coral; g.fill(shape);
  if (pearl) {
    if (pointing) {
      dot(-6, -6, 3.2, '#ffbb97', 5); dot(0, 16, 2, 'white');
    } else {
      dot(-7, -7, 2.6, '#ffc6a6', 3.8);
      if (state === 'idle') stroke('M-10 5 Q-7 8 -4 5 M4 5 Q7 8 10 5', ink, 2.6);
      else for (const s of [-1, 1]) dot(s * 6, state === 'thinking' ? 1 : 4, 2.3, ink, 3.6);
      if (state === 'speaking') dot(0, 12, 3, ink, 2.5 + Math.sin(time / 90));
    }
  } else if (pointing) {
    dot(0, -3, 4.5, '#fff'); stroke('M0 -3 V23', '#fff', 2.1);
  } else {
    stroke('M-9 6 Q-8 -2 5 -10 Q1 -2 9 5', '#fff', 3);
    dot(0, 10, 3, '#fff');
  }
  if (listen || state === 'speaking') {
    for (const side of [-1, 1]) {
      g.save(); g.scale(side, 1);
      for (let i = 0; i < (listen ? 2 : 3); i++) {
        const a = 23 + i * 6, level = 2 * Math.sin(time / 110 + i * 1.4);
        const h = listen ? 6 + i * 5 + level : [5, 10, 3][i] + level;
        const d = listen ? 'M' + a + ' ' + (3-h) + ' q' + (pearl ? 7 : 5) + ' ' + h + ' 0 ' + 2*h
          : 'M' + a + ' ' + (3-h) + ' v' + 2*h;
        stroke(d, 'white', 6); stroke(d, listen ? teal : coral, 3.3);
      }
      g.restore();
    }
  } else if (state === 'thinking') {
    for (let i = 0; i < 3; i++) {
      const x = 18 + i * 8, y = -7 - i * 4 - Math.sin(time / 175 - i) * 2;
      dot(x, y, 4.5, 'white'); dot(x, y, 2.8, i === 2 ? coral : teal);
    }
  }
  g.restore();
}
