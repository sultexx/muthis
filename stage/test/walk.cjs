const {app}=require('electron');
const {overlay,localOnly}=require('../desktop/window.cjs');
const {Session}=require('../desktop/session.cjs');
const fs=require('node:fs'),path=require('node:path');
const assert=require('node:assert/strict');
const {setTimeout:wait}=require('node:timers/promises');
const rows=fs.readFileSync(path.join(__dirname,'../../examples/walk/walk.jsonl'),'utf8').trim().split(/\r?\n/).map(JSON.parse);
const errors=[],out=path.join(__dirname,'out');
app.on('web-contents-created',(_,wc)=>wc.on('console-message',e=>{
  if(e.level==='error'){errors.push(e.message);console.error(e.message);}
}));
async function run(){
  await app.whenReady();localOnly();
  fs.mkdirSync(out,{recursive:true});
  const d=await overlay(()=>{},()=>{},()=>({x:1,y:1})),s=new Session(()=>{},d.draw);
  const scene=js=>d.surface.wc.executeJavaScript(js),pen=js=>d.pen.wc.executeJavaScript(js);
  for(let i=0;i<160&&!await scene("import('./scene.mjs').then(m=>m.prepared())");i++)await wait(100);
  let seq=0,turn=0;
  const send=m=>s.read(JSON.stringify({...m,seq:++seq,v:1,turn}));
  const begin=()=>{turn++;send({t:'turn.start'})};
  const replay=n=>{begin();for(const m of rows.filter(p=>p.turn===n&&p.t!=='turn.start'&&p.value!=='idle'))send(m)};
  const shot=async (wc,name)=>fs.writeFileSync(path.join(out,name+'.png'),(await wc.capturePage()).resize({width:1152}).toPNG());
  const input=(kind,x,y,delta)=>d.draw({t:'input',kind,x,y,delta});
  const cut=async()=>{
    const start=performance.now();send({t:'turn.cancel'});
    await Promise.all([pen('new Promise(ok=>requestAnimationFrame(()=>ok(true)))'),scene('new Promise(ok=>requestAnimationFrame(()=>ok(true)))')]);
    const ms=performance.now()-start;
    assert.equal(await pen('caption.textContent||+pen.dataset.steps'),0);
    assert.equal(await scene("!!papers.querySelector('.live')"),false);
    console.log('Cut, ms',ms);assert.ok(ms<100);
  };
  replay(1);
  for(const [gap,count] of [[1900,1],[2400,2],[1850,3]]){
    await wait(gap);
    assert.equal(await pen('+pen.dataset.steps'),count);
    await shot(d.pen.wc,'node'+count);
  }
  await cut();
  replay(2);await wait(1850);
  const line=()=>scene("+papers.querySelector('.current .number')?.textContent");
  assert.equal(await line(),3);
  assert.equal(await pen('caption.textContent'),rows.find(m=>m.turn===2&&m.t==='say'&&m.id===2).text);
  await shot(d.surface.wc,'program');
  await wait(3300);send({t:'state',value:'idle'});
  assert.equal(await line(),4);
  assert.equal(await scene("papers.querySelector('.output').textContent.trim()"),'6');
  const at=await scene("(()=>{const r=papers.querySelector('code').getBoundingClientRect();return [r.x+5,r.y+5]})()");
  input('wheel',...at,-90);await wait(65);assert.equal(await line(),2);
  input('wheel',...at,90);await wait(65);assert.equal(await line(),4);
  for(const [button,expected] of [['prev',2],['next',4]]){
    const coords=await scene(`(()=>{const b=papers.querySelector('.${button}');
      if(getComputedStyle(b).visibility!=='visible')throw Error('Hidden step');
      const r=b.getBoundingClientRect();return [r.left+6,r.top+6]})()`);
    input('pointerdown',...coords);input('pointerup',...coords);await wait(70);
    assert.equal(await line(),expected);
  }
  begin();send(rows.find(m=>m.open));await wait(130);await cut();
  assert.equal(await line(),4);
  replay(3);await wait(480);
  assert.equal(await scene("papers.querySelector('[data-id=\\\"2\\\"] .source').children.length"),5);
  send({t:'result.close',all:true});
  replay(4);await wait(250);
  assert.equal(await scene("papers.querySelectorAll('.guide li').length"),8);
  await shot(d.surface.wc,'guide');
  send({t:'result.close',all:true});
  replay(6);await wait(1780);
  async function alignment(){
    const point=await scene(`(()=>{const f=papers.querySelector('figure').getBoundingClientRect();
      return [f.x+200*f.width/640,f.y+200*f.height/360]})()`);
    assert.ok(await pen(`(()=>{const [x,y]=${JSON.stringify(point)}.map(v=>Math.round(v*devicePixelRatio));
      return marks.getContext('2d').getImageData(x-2,y-2,5,5).data.some((v,i)=>i%4===3&&v>80)})()`));
    return point;
  }
  const first=await alignment();
  input('pointerdown',...first);input('pointermove',first[0]+230,first[1]+55);input('pointerup',first[0]+230,first[1]+55);
  await wait(120);const second=await alignment();
  assert.ok(second[0]-first[0]>220);
  input('dblclick',...second);await wait(150);const third=await alignment();
  assert.ok(Math.abs(third[0]-second[0])>10);
  input('wheel',...third,28);await wait(130);const last=await alignment();
  assert.ok(last[1]<third[1]-18);
  await cut();assert.equal(await scene("!!papers.querySelector('img')"),true);
  assert.deepEqual(errors,[]);console.log('Walk, trace, code, live, guide, page passed');
}
run().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
