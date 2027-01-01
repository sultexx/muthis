// Separate renderer event-loop freezes from a stopped frame clock. Sample
// both views and the main loop at the same wall time, including idle memory.
const {app,screen}=require('electron');
const {localOnly,overlay}=require('../desktop/window.cjs');
const {setTimeout:wait}=require('node:timers/promises');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {stats,memory}=require('./stats.cjs');
async function run(){
  await app.whenReady();localOnly();
  fs.mkdirSync(path.join(__dirname,'out'),{recursive:true});
  const stalls=[],acks=[],beats=[],changes=[];
  let count=0,seq=0;
  const d=await overlay(()=>count++,(type,m)=>{
    if(type==='stall')stalls.push(m);
    if(type==='visible'&&m.about==='scene.set')acks.push(m.value);
  },()=>({x:0,y:0}));
  const {size,scaleFactor,displayFrequency}=screen.getPrimaryDisplay();
  const send=(t,data)=>{changes.push([Date.now(),data.set?.id||data.set?.style||t]);d.draw({t,seq:++seq,turn:1,...data})};
  const views=[d.pen.wc,d.surface.wc];
  const both=js=>Promise.all(views.map(w=>w.executeJavaScript(js)));
  const snapshot=()=>({...memory(app),byProcess:app.getAppMetrics().map(p=>[
    p.pid===views[0].getOSProcessId()?'pen':p.pid===views[1].getOSProcessId()?'model':p.type,Math.round(p.memory.workingSetSize/102.4)/10])});
  const start=snapshot();
  await wait(15000);
  const rest=snapshot();
  console.log({size,scaleFactor,displayFrequency,start,rest});
  await both(`(()=>{
    const data=window.profile={raf:[],tasks:[],loop:[],long:[]};
    let a=performance.now(),b=a;
    function tick(t){
      data.raf.push(t-a);if(t-a>65)data.long.push([Date.now(),t-a]);a=t;
      requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
    setInterval(()=>{const now=performance.now();data.loop.push(now-b);b=now},16);
    new PerformanceObserver(records=>{for(const e of records.getEntries())data.tasks.push([performance.timeOrigin+e.startTime,e.duration])}).observe({type:'longtask'});
  })()`);
  let last=performance.now();
  const timer=setInterval(()=>{const now=performance.now();beats.push(now-last);last=now;},16);
  send('turn.start',{});send('state',{value:'thinking'});
  for(const id of ['engine','dc_motor','servo','drone','ball_bearing','stepper']){
    send('scene.open',{scene:'part',set:{id,style:'real'}});
    await wait(850);
    for(const style of ['xray','plan','real']){
      send('scene.set',{scene:'part',set:{style}});await wait(2210);
    }
  }
  clearInterval(timer);
  const [pen,model]=(await both('profile')).map(p=>({...p,raf:stats(p.raf),loop:stats(p.loop)}));
  const results={rest,start,end:snapshot(),acks:stats(acks),stalls,pen,model,main:stats(beats),changes,count};
  fs.writeFileSync(path.join(__dirname,'out',process.argv.includes('--before')?'plan-before.json':'plan.json'),JSON.stringify(results,null,2));
  console.log({acks:results.acks,pen:pen.raf,model:model.raf,main:results.main,stalls});
  assert.equal(acks.length,18);
  assert.ok(Math.max(model.raf.max,pen.raf.max)<150);
  assert.ok(stalls.every(s=>s.value<=150),'blocked frames including startup');
}
run().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
