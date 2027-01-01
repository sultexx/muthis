const assert = require('node:assert/strict');
const { app } = require('electron');
const { setTimeout: wait } = require('node:timers/promises');
const { localOnly, overlay } = require('../desktop/window.cjs');
app.on('window-all-closed', () => {});
async function test() {
  await app.whenReady();
  localOnly();
  const { pen, draw } = await overlay(() => {});
  const read = js => pen.wc.executeJavaScript(js);
  draw({ t: 'turn.start' });
  draw({ t: 'state', value: 'speaking' });
  draw({ t: 'say', id: 0, text: 'هنا', dur_ms: 1800 });
  await wait(600);
  await read(`window.samples=[]; requestAnimationFrame(function track(t) {
    const r = pen.getBoundingClientRect(), body = pen.querySelector('[data-body]');
    const p = body?.getCTM();
    samples.push([t, p?.e ?? r.x+r.width/2, p?.f ?? r.y+r.height/2, performance.now()]);
    if (samples.length < 800) requestAnimationFrame(track);
  }); true`);
  await wait(60);
  draw({ t: 'mark', id: 1, kind: 'circle', box: [150,160,380,205] });
  await wait(1300);
  draw({ t: 'turn.cancel' });
  draw({ t: 'turn.start' });
  draw({ t: 'state', value: 'listening' });
  await wait(1100);
  const samples = await read('samples');
  let max = 0;
  for (let i = 1; i < samples.length; i++) {
    const [t,x,y] = samples[i], [before,a,b] = samples[i-1];
    const distance = Math.hypot(x-a,y-b);
    max = Math.max(max, distance);
    // One frame of sampling skew between two independent RAF callbacks.
    assert.ok(distance <= 4.2 * Math.min(34, t-before+10) + 1, 'jump of ' + distance.toFixed(1) + ' DIP in ' + (t-before).toFixed(1) + ' ms at frame '+i+' '+JSON.stringify(samples.slice(Math.max(0,i-3),i+2)));
  }
  console.log('frames', samples.length, 'max step DIP', max.toFixed(2));
  assert.ok(Math.max(...samples.map(p=>p[1]))-Math.min(...samples.map(p=>p[1])) > 400);
  assert.equal(await read('marks.getContext("2d").getImageData(0,0,marks.width,marks.height).data.some(v=>v)'), false);
  assert.equal(await read('caption.textContent'), '');
  const position=()=>read("(()=>{const t=pen.querySelector('[data-body]').getCTM();return [t.e,t.f]})()");
  for(const action of ['turn.cancel','offline']){
    draw({t:'turn.start'});
    draw({t:'state',value:'speaking'});
    draw({t:'mark',id:2,kind:'trace',step:1,box:[220,220,850,330],paths:[[[220,220],[850,220],[850,330]]]});
    await wait(680);
    draw({t:action});
    await wait(55);
    const [x,y]=await position();
    await wait(1250);
    const [u,v]=await position();
    const distance=Math.hypot(x-u,y-v);
    console.log(action,'travel after stopping, DIP',distance.toFixed(2));
    assert.ok(distance<=3,action+' should stop at the interruption');
  }
}
test().then(()=>app.exit(0), e=>{console.error(e); app.exit(1);});
