const {app}=require('electron');
const {overlay,localOnly,catalog}=require('../desktop/window.cjs');
const {Session}=require('../desktop/session.cjs');
const {setTimeout:wait}=require('node:timers/promises');
const {stats}=require('./stats.cjs');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const out=path.join(__dirname,'out');
const sample=fs.readFileSync(path.join(__dirname,'../../examples/walk/walk.jsonl'),'utf8').trim().split(/\r?\n/).map(JSON.parse).filter(m=>m.turn===5);
const lines=sample.filter(m=>m.line),start=sample.find(m=>m.t==='build.start'),end=sample.find(m=>m.t==='build.end');
const errors=[];
app.on('web-contents-created',(_,wc)=>wc.on('console-message',e=>{
  if(e.level==='error'){errors.push(e.message);console.error(e.message);}
}));
async function until(fn){
  for(let i=0;i<520;i++){if(await fn())return;await wait(15);}
  throw Error('timeout');
}
async function test(){
  await app.whenReady();localOnly();
  const first=[],whole=[],timings=[],states=[],sent=[];
  let seq=0,turn=0,t,part,problem,link;
  const d=await overlay((_,fields)=>{if(fields){states.push(fields);if(fields.state.id===part&&t){timings.push(performance.now()-t);t=0;}}},(type,row)=>{
    if(t&&type==='build.state'&&[1,27].includes(row.parts))console.log('main',row.parts,row.state,Math.round(performance.now()-t));
    if(type==='visible'&&row.about==='build.line'&&row.ref===firstRef)first.push(row.value);
    if(type==='build.state'){
      if(row.state==='ready')part=row.part;
      if(row.problem)console.log('Recipe',problem=row.problem);
    }
    if(type==='saved')link.saved(row);
  });
  link=new Session(raw=>sent.push(JSON.parse(raw)),d.draw);
  const scene=js=>d.surface.wc.executeJavaScript(js);
  const send=m=>{link.read(JSON.stringify({...m,turn,v:1,seq:++seq}));return seq;};
  let firstRef;
  const shot=async name=>fs.writeFileSync(path.join(out,name+'.png'),(await d.surface.wc.capturePage()).resize({width:1100}).toPNG());
  await until(()=>scene("import('./scene.mjs').then(m=>m.prepared())"));
  turn++;send({t:'turn.start'});send({t:'scene.open',scene:'engine',set:{style:'real'}});
  await until(()=>states.at(-1)?.scene==='engine');
  send(start);send(lines[0]);send(lines[1]);
  await until(()=>scene("!!document.querySelector('.assembly canvas')"));
  await wait(320);
  const cut=performance.now();send({t:'turn.cancel'});
  await until(async()=>!await scene("!!document.querySelector('.assembly')"));
  console.log('Cut ms',performance.now()-cut);
  assert.ok(performance.now()-cut<100);
  assert.equal(d.scene.name,'engine');
  for(const delay of [...(process.argv.includes('--quick')?[0]:[0,0,0]),500]){
    turn++;send({t:'turn.start'});send({t:'scene.close'});
    part=null;timings.length=0;problem=null;
    const begin=performance.now();
    send(start);
    for(const [i,m] of lines.entries()){
      if(i===1)t=performance.now();
      const ref=send(m);if(i===1)firstRef=ref;
      if(delay)await wait(delay);
      if(i===3&&delay)await shot('building');
    }
    send(end);
    await until(()=>timings.length||problem);
    assert.equal(problem,null);
    if(!delay)whole.push(performance.now()-begin);
    assert.ok(sent.at(-1).parts.some(m=>m.id===part));
    assert.ok((await catalog()).some(m=>m.id===part));
    const meta=await scene("import('./scene.mjs').then(m=>m.partMetrics())");
    assert.equal(meta.names.length,27);
    const folder=path.join(out,'private',part);
    assert.equal(fs.readFileSync(path.join(folder,'recipe.jsonl'),'utf8').split('\n').length,19);
    assert.ok(fs.statSync(path.join(folder,'preview.png')).size>1000);
    console.log('Delay',delay,'first ms',first.at(-1),'jet ms',timings[0],meta.phases);
    if(process.argv.includes('--timing'))continue;
    if(delay){
      await wait(500);await shot('jet');
      for(const style of ['xray','plan','ink','real']){
        send({t:'scene.set',scene:'part',set:{style,explode:1,sel:'fan_right'}});
        await wait(2150);
        assert.equal(states.at(-1).state.style,style);
        await shot('jet-'+style);
      }
      send({t:'scene.set',scene:'part',set:{iso:['fan_right'],explode:0}});
      await wait(1400);assert.deepEqual(states.at(-1).state.iso,['fan_right']);
    }
  }
  console.log({first:stats(first),whole:stats(whole),errors});
  assert.deepEqual(errors,[]);
  assert.equal(first.length,whole.length+1);
  assert.ok(Math.max(...first)<300&&Math.max(...whole)<1500);
}
test().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
