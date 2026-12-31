const {app}=require('electron');
const fs=require('node:fs'),path=require('node:path');
const assert=require('node:assert/strict');
const {setTimeout:wait}=require('node:timers/promises');
const {Session}=require('../desktop/session.cjs');
const {localOnly,overlay}=require('../desktop/window.cjs');
const rows=fs.readFileSync(path.join(__dirname,'../../examples/results/results.jsonl'),'utf8').trim().split(/\r?\n/).map(r=>JSON.parse(r));
const samples=rows.filter(m=>m.t==='result');
const errors=[];
app.on('web-contents-created',(_,wc)=>wc.on('console-message',e=>{
  if(e.level==='error'){errors.push(e.message);console.error(e.message);}
}));
async function test(){
  await app.whenReady();localOnly();
  fs.mkdirSync(path.join(__dirname,'out'),{recursive:true});
  const sent=[],times=[],immediate=[],deferred=new Set();
  const d=await overlay(()=>{},(key,m)=>{
    if(key==='visible'&&m.about==='result'){times.push(m.value);if(!deferred.has(m.ref))immediate.push(m.value);}
    if(key==='result.close')sent.push(m.id);
  });
  const wc=d.surface.wc,run=s=>wc.executeJavaScript(s);
  const s=new Session(()=>{},d.draw);
  const send=m=>{if(m.say)deferred.add(m.seq);s.read(JSON.stringify(m));};
  for(let i=0;i<160&&!await run("import('muthis://stage/desktop/scene.mjs').then(m=>m.prepared())");i++)await wait(100);
  for(const m of rows){
    send(m);
    if(m.t==='result')await wait(220);
    if(m.id===2&&m.t==='result'){
      assert.ok(await run(`papers.querySelectorAll('.paper').length===2&&
        [...papers.children].every(p=>p.querySelector('.row.changed .number').textContent==='3'&&p.querySelector('.output .changed')&&p.querySelector('.token')&&p.querySelector('.success'))`));
      assert.ok(await run('Math.abs(papers.children[0].offsetLeft-papers.children[1].offsetLeft)>300'));
      const img=await wc.capturePage({x:0,y:75,width:1060,height:454});
      fs.writeFileSync(path.join(__dirname,'out/compare.png'),img.resize({width:900}).toPNG());
    }
    if(m.kind==='image'){
      assert.equal(await run('papers.querySelector("img").naturalWidth'),320);
      assert.ok(await run('!!papers.querySelector(".ring")'));
    }
  }
  await wait(270);
  assert.equal(await run('papers.childElementCount'),0);
  let seq=29,turn=5;
  const next=m=>send({...m,seq:++seq,turn,v:1});
  next({t:'turn.start'});
  const malicious='<img src=x onerror=window.attacked=1>';
  for(const sample of [samples[0],samples[3],samples[4]]){
    const m=structuredClone(sample);delete m.say;
    m.note=m.title=malicious;
    if(m.kind==='code')Object.assign(m.body,{text:malicious,out:malicious,err:malicious,exit:1});
    if(m.kind==='table')Object.assign(m.body,{head:[malicious],rows:[[malicious]]});
    next(m);
  }
  await wait(350);
  assert.equal(await run("papers.querySelectorAll('article img').length"),1);
  assert.ok(await run("!window.attacked&&!papers.querySelector('a,svg,.success')&&papers.textContent.includes('<img src=x')"));
  next({t:'turn.cancel'});turn++;next({t:'turn.start'});
  await wait(100);
  assert.equal(await run('papers.childElementCount'),3);
  next({t:'result.close',all:true});
  next(samples[3]);next({t:'state',value:'speaking'});
  await wait(220);assert.equal(await run('papers.childElementCount'),0);
  next({t:'say',id:1,at_ms:0,text:'test',dur_ms:500});
  await wait(250);assert.equal(await run('papers.querySelectorAll("table").length'),1);
  next(samples[5]);next({t:'say',id:2,at_ms:260,text:'test',dur_ms:500});
  await wait(250);assert.equal(await run('papers.childElementCount'),2);
  // A pin protects the oldest sheet when the fourth result arrives.
  next({t:'result.close',all:true});
  const sample=id=>next({...samples[0],id});
  sample(31);await wait(260);
  const button=async (id,cls)=>{
    const point=await run('(()=>{const b=papers.querySelector(\'[data-id="'+id+'"] .'+cls+'\').getBoundingClientRect();return {x:b.left+b.width/2,y:b.top+b.height/2}})()');
    d.draw({t:'cursor',...point});
    for(const kind of ['pointerdown','pointerup'])d.draw({t:'input',kind,...point});
    await wait(120);
  };
  await button(31,'pin');
  const pinned="papers.querySelector('[data-id=\\\"31\\\"]')";
  const pose="["+pinned+".offsetLeft,"+pinned+".offsetTop]";
  const at=await run(pose);
  sample(32);sample(33);sample(34);
  await wait(280);
  assert.deepEqual(await run('[...papers.children].map(p=>+p.dataset.id)'),[31,33,34]);
  assert.deepEqual(await run(pose),at);
  assert.ok(sent.includes(32));
  await button(34,'remove');
  assert.ok(sent.includes(34));
  assert.deepEqual(errors,[]);
  console.log('paper visible ms',require('./stats.cjs').stats(times),'immediate',require('./stats.cjs').stats(immediate),'closed',sent);
}
test().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
