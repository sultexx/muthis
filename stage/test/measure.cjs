// Run with Electron. Only capturePage of our own synthetic renderers can be saved.
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const { setTimeout: wait } = require('node:timers/promises');
const { app, BrowserWindow, screen } = require('electron');
const { overlay, localOnly } = require('../desktop/window.cjs');
const { Session } = require('../desktop/session.cjs');
const short = process.argv.includes('--positions');
const errors = [];
const cpuTimes=()=>require('node:os').cpus().reduce(([idle,total],{times})=>
  [idle+times.idle,total+Object.values(times).reduce((a,b)=>a+b,0)],[0,0]);
function loadSince([idle,total]) {
  const [i,t]=cpuTimes();
  return (100*(1-(i-idle)/(t-total))).toFixed(1);
}
app.on('window-all-closed', () => {});
app.on('web-contents-created', (_, wc) => {
  wc.on('console-message', e => {
    if (e.level === 'error') { errors.push(e.message); console.error(e.message); }
  });
});
const out = path.join(__dirname, 'out');
fs.mkdirSync(out, { recursive: true });
async function shot(wc, name) {
  const image = await wc.capturePage();
  if (process.argv.includes('--shots')) fs.writeFileSync(path.join(out, name + '.png'), image.toPNG());
  return image;
}
function native(win, panel, x, y, below) {
  if (process.platform !== 'win32') return;
  const python = path.join(__dirname, '../.venv/Scripts/python.exe');
  const handle = win.getNativeWindowHandle().readBigUInt64LE().toString();
  execFileSync(fs.existsSync(python) ? python : 'python', [path.join(__dirname, 'native.py'),
    handle, panel ? '1' : '0', x, y, below ? below.getNativeWindowHandle().readBigUInt64LE().toString() : '0'], { stdio: 'inherit' });
}

async function test() {
  await app.whenReady();
  localOnly();
  const { size, scaleFactor: d } = screen.getPrimaryDisplay();
  const w = Math.round(size.width * d), h = Math.round(size.height * d);
  const scale = Number(process.argv.find(s => s.startsWith('--scale='))?.split('=')[1] || d);
  console.log('physical', w, h, 'native', d, 'renderer', scale);
  // Keep the controlled colour sample away from the notification area.
  const x = Math.round(w * 0.65), y = Math.round(h * 0.24);
  // Under the test point only. Use a known colour to prove that GDI sees through the overlay.
  const below = new BrowserWindow({ show: false, x: Math.round(x/d)-40, y: Math.round(y/d)-40,
    width: 80, height: 80, frame: false, focusable: false, skipTaskbar: true,
    hasShadow: false, backgroundColor: '#117799' });
  below.setAlwaysOnTop(true, 'screen-saver');
  below.showInactive();
  let report;
  // A moving desktop cursor wakes the eyes. Keep this probe stationary
  // while react.cjs and panel.cjs test movement and the native gate.
  const display = await overlay((_, fields) => { report = fields; },undefined,()=>({x:12,y:12}));
  const { win, pen } = display, evaluate = js => pen.wc.executeJavaScript(js);
  pen.wc.setZoomFactor(scale/d);
  let seq = 0, turn = 0;
  const link = new Session(() => {}, display.draw);
  const send = (t, fields = {}) => {
    if (t === 'turn.start') turn++;
    link.read(JSON.stringify({ v: 1, t, turn, seq: ++seq, ...fields }));
  };
  link.start();
  await wait(500);
  console.log('window', win.getBounds(), 'backing', await evaluate('[marks.width,marks.height,devicePixelRatio]'));
  assert.deepEqual(win.getContentBounds(), screen.getPrimaryDisplay().bounds);
  assert.ok(Math.abs(await evaluate('devicePixelRatio') - scale) < 0.001);
  assert.deepEqual(await evaluate('[marks.width,marks.height]'), [w, h]);
  assert.equal(await evaluate("typeof require"), 'undefined');
  assert.equal(await evaluate("document.fonts.check('700 23px \"Playpen Sans Arabic\"', 'مطحس')"), true);
  const readMark = 'Array.from(marks.getContext("2d").getImageData(' + (x - 20) + ',' + (y - 20) + ',40,40).data)';
  const painted = async () => (await evaluate(readMark)).some((v, i) => i % 4 === 3 && v > 0);
  const twoFrames = () => evaluate('new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok(true))))');
  const swatch = async () => {
    const image = await pen.wc.capturePage({ x: Math.round(x/d)-18, y: Math.round(y/d)-18, width: 36, height: 36 });
    const pixels = image.toBitmap();
    return pixels.some((v, i) => i % 4 === 2 && v > pixels[i-1] + 60);
  };
  const point = { id: 1, kind: 'point', box: [x-11,y-13,x+11,y+13] };
  send('turn.start');
  send('scene.open', { scene: 'engine', set: { style: 'real', speed: 0 } });
  const scene = display.scene;
  await scene.ready;
  const run = js => scene.wc.executeJavaScript(js);
  for (let i=0; i<100 && !report; i++) await wait(100);
  await wait(1100);
  assert.ok(scene.opened && win.isVisible());
  console.log('surface',win.getBounds(), 'focusable',win.isFocusable());
  let start = performance.now();
  send('mark', point);
  await twoFrames();
  const frameMs=performance.now()-start;
  assert.ok(await swatch(), 'no coral stroke in the composited frame');
  const markMs = performance.now() - start;
  assert.ok(await painted());
  await wait(400);
  const rgba = await evaluate(readMark);
  let weight = 0, xx = 0, yy = 0;
  for (let i = 0; i < rgba.length; i += 4) {
    const k = Math.max(0, rgba[i] - rgba[i+1]) * rgba[i+3];
    weight += k;
    xx += (i/4 % 40 - 19.5) * k;
    yy += (Math.floor(i/160) - 19.5) * k;
  }
  const error = Math.hypot(xx, yy) / weight;
  console.log('mark incl. readback ms',markMs.toFixed(1),'two frames',frameMs.toFixed(1),
    'readback',(markMs-frameMs).toFixed(1),'point centre error px',error.toFixed(2));
  assert.ok(error <= 3);
  // Restore only the two test surfaces to the top before testing the swatch.
  below.moveTop();
  win.moveTop();
  await wait(80);
  native(win, false, x, y, below);
  below.destroy();
  if (short) {
    assert.ok(markMs<100,'mark exceeded 100 ms at scale '+scale);
    return;
  }
  send('state', { value: 'speaking' });
  send('say', { id: 1, text: 'التشغيل من هنا', at_ms: 0, dur_ms: 4000 });
  send('say', { id: 2, text: 'late', at_ms: 2000, dur_ms: 4000 });
  send('tool', { id: 1, name: 'read_file', state: 'started', detail: 'مثال' });
  send('mark', { id: 2, kind: 'arrow', box: [490,280,735,350], note: 'التشغيل · Run' });
  send('mark', { id: 3, kind: 'underline', box: [300,680,640,740] });
  send('mark', { id: 4, kind: 'circle', box: [1030,245,1290,330] });
  await wait(1300);
  await shot(pen.wc, 'marks');
  send('mark.clear', { ids: [1] });
  assert.equal(await painted(), false);
  send('mark', point);
  await wait(45);
  start = performance.now();
  send('turn.cancel');
  await twoFrames();
  assert.equal(await swatch(), false);
  assert.ok(await evaluate("chip.hidden && !caption.textContent"));
  const cancelMs = performance.now() - start;
  console.log('cancel incl. readback ms', cancelMs.toFixed(1));
  send('mark', point);
  await wait(800);
  assert.equal(await painted(), false);
  assert.ok(await evaluate("!marks.getContext('2d').getImageData(0,0,marks.width,marks.height).data.some(n=>n)"));
  assert.ok(await evaluate("chip.hidden && !caption.textContent && pen.querySelector('[data-body]').previousElementSibling.childElementCount === 0"));
  await evaluate(`(() => {
    window.draws = 0;
    const clear = CanvasRenderingContext2D.prototype.clearRect;
    CanvasRenderingContext2D.prototype.clearRect = function(...args) { window.draws++; return clear.apply(this,args); };
    const raf = window.requestAnimationFrame;
    window.framesRequested = 0;
    window.requestAnimationFrame = cb => { window.framesRequested++; return raf(cb); };
  })()`);
  assert.equal(display.scene,scene);
  await run(`window.calls=0;window.rafCount=0;
    const proto=WebGL2RenderingContext.prototype;
    for(const k of ['clear','drawElements','drawArrays']){
      const original=proto[k];proto[k]=function(...args){calls++;return original.apply(this,args);};
    }
    const raf=requestAnimationFrame;
    window.requestAnimationFrame=fn=>{rafCount++;return raf(fn)};
    true`);
  const idleSample=cpuTimes();
  app.getAppMetrics();
  await wait(4000);
  const cpu = app.getAppMetrics().reduce((s,m)=>s+m.cpu.percentCPUUsage,0);
  const draws = await evaluate('draws');
  const frames = await evaluate('framesRequested');
  console.log('idle for 4 s, app CPU %', cpu.toFixed(3), 'canvas clears', draws, 'frame requests', frames);
  assert.equal(draws, 0);
  assert.equal(frames, 0);
  send('turn.start');
  const still=await run('[calls,rafCount]');
  console.log('stationary panel GL calls/frames',still,'system CPU %',loadSince(idleSample));
  assert.deepEqual(still,[0,0]);
  send('scene.set',{scene:'engine',set:{speed:.65}});
  await wait(2500);
  console.log('GL', await run("(()=>{const g=gl.getContext('webgl2');return [g.getParameter(g.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL),gl.width,gl.height]})()"));
  assert.equal(report?.scene, 'engine');
  assert.ok(report.facts.some(text=>text.startsWith('piston ') && text.includes('المكبس')));
  assert.ok(report.facts.length<=20 && report.facts.join('\n').length<=2000);
  await shot(scene.wc, 'real');
  const busySample=cpuTimes();
  const times = await run('new Promise(ok=>{const samples=[];function frame(){samples.push(performance.now());if(samples.at(-1)-samples[0]<5000)requestAnimationFrame(frame);else ok(samples)}requestAnimationFrame(frame)})');
  console.log('system CPU % during engine',loadSince(busySample));
  const deltas = times.slice(1).map((v,i)=>v-times[i]).sort((a,b)=>a-b);
  const fast = deltas.filter(t=>t<=20).length;
  console.log('engine, 5 s', fast, '/', deltas.length, 'within 20 ms', (100*fast/deltas.length).toFixed(2)+'%', 'p95 ms', deltas[Math.ceil(.95*deltas.length)-1].toFixed(1));
  for (const style of ['plan','xray','ink']) {
    send('scene.set', { scene: 'engine', set: { style } });
    await wait(2800);
    assert.equal(report.state.style, style);
    await shot(scene.wc, style);
  }
  send('undo');
  await wait(100);
  assert.equal(report.state.style, 'xray');
  send('redo');
  await wait(100);
  assert.equal(report.state.style, 'ink');
  start = performance.now();
  send('turn.cancel');
  await twoFrames();
  const sceneMs = performance.now()-start;
  console.log('cancel during style change ms', sceneMs.toFixed(1));
  assert.ok(display.scene===scene && report.state.style==='ink');
  // Cut a cold load before did-finish-load, then inject a late operation from that turn.
  send('turn.start');
  send('scene.open', { scene: 'engine' });
  send('turn.cancel');
  send('scene.open', { scene: 'gears' });
  await wait(250);
  assert.equal(display.scene?.name,'engine');
  await display.scene.ready;
  for (const name of ['gears','rc','cpu','circuit']) {
    send('turn.start');
    send('scene.open', { scene: name, set: { style: 'ink' } });
    await display.scene.ready;
    for (let i=0; i<100 && !report; i++) await wait(100);
    await wait(1600);
    assert.equal(report?.scene, name);
    assert.ok(report.facts.length>1 && report.facts.length<=20 && report.facts.join('\n').length<=2000);
    assert.ok(report.facts.every(text=>text.length<=160));
    await shot(display.scene.wc, name);
    send('scene.close');
  }
  assert.deepEqual(errors, []);
  assert.ok(markMs < 100 && cancelMs < 100 && sceneMs < 100 && cpu < 1 && fast/deltas.length >= .95);
}
test().then(() => app.exit(0), e => { console.error(e); app.exit(1); });
