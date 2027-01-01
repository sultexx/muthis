// Compare the reported gaps with independent callback times on a cold
// opening. One delayed asset keeps the renderer free to paint throughout.
const {app}=require('electron');
const {setTimeout:wait}=require('node:timers/promises');
const recovery=process.argv.includes('--recovery');
if(recovery)process.argv.push('--first');
const {overlay,localOnly}=require('../desktop/window.cjs');
const {stats}=require('./stats.cjs');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');

async function run(){
  await app.whenReady();localOnly();
  fs.mkdirSync(path.join(__dirname,'out'),{recursive:true});
  let seq=0,turn=0,row;
  const log=[],d=await overlay(()=>{},(type,m)=>{
    if(!row)return;
    if(type==='stall')row.stalls.push(m);
    if(type==='visible'&&m.about==='scene.open')row.visible=m.value;
    if(type==='samples'&&m.layer==='model')row.upload={programs:m.programs,bytes:m.bytes};
  },()=>({x:2,y:2}));
  const both=js=>Promise.all([d.pen.wc,d.surface.wc].map(w=>w.executeJavaScript(js)));
  let warming;
  const send=(t,data={})=>d.draw({t,seq:++seq,turn,...data});
  const ready=async()=>{
    for(let i=0;i<200;i++){
      if(await d.surface.wc.executeJavaScript("import('./scene.mjs').then(m=>m.prepared())"))return;
      await wait(100);
    }
    throw Error('preparation timed out');
  };
  await ready();
  if(recovery){
    send('scene.open',{scene:'part',set:{id:'motor_driver',style:'ink'}});
    await wait(1450);
    assert.ok(d.scene.opened);
    const old=d.surface.wc;
    old.forcefullyCrashRenderer();
    for(let i=0;i<100&&(old===d.surface.wc||!d.scene?.opened);i++)await wait(20);
    assert.ok(old!==d.surface.wc&&d.scene?.opened,'restored part did not return');
    // Include preparation itself. A fast first opening is of little use if
    // the restored part stopped responding while the other assets warmed.
    await d.surface.wc.executeJavaScript(`(()=>{
      const times=window.duringWarmup=[];
      let previous=performance.now();
      requestAnimationFrame(function tick(){
        const now=performance.now();
        times.push(now-previous);previous=now;
        if(window.duringWarmup)requestAnimationFrame(tick);
      });
    })()`);
    await ready();
    warming=stats(await d.surface.wc.executeJavaScript('(()=>{const a=duringWarmup;window.duringWarmup=null;return a;})()'));
    console.log('Restored frame gaps during preparation',warming);
    assert.equal(d.scene.set.id,'motor_driver');
    send('scene.open',{scene:'part',set:{id:'ultrasonic',style:'real'}});
    await wait(6000);
  }
  await both(`(()=>{
    const now=()=>performance.timeOrigin+performance.now();
    let data;
    window.reading=()=>data;
    stage.receive(m=>{
      if(m.t!=='turn.start'||!(m.turn%2))return;
      const start=m.received;
      data={dispatch:now()-start,raf:[],timers:[],tasks:[]};
      const capture=data;
      let last=start;
      requestAnimationFrame(function frame(){
        const t=now();capture.raf.push(t-last);last=t;
        if(t-start<700)requestAnimationFrame(frame);
      });
      let beat=now();
      const timer=setInterval(()=>{
        const t=now();capture.timers.push(t-beat);beat=t;
        if(t-start>=700)clearInterval(timer);
      },16);
    });
    new PerformanceObserver(list=>{
      if(data)for(const e of list.getEntries())data.tasks.push(e.duration);
    }).observe({type:'longtask'});
  })()`);
  if(!recovery)await d.surface.wc.executeJavaScript(`import('./part.mjs').then(({Part})=>{
    const create=Part.create;
    Part.create=async function(...args){
      Part.create=create;
      await new Promise(ok=>setTimeout(ok,320));
      return create.apply(this,args);
    };
  })`);
  const ids=recovery?['engine','gears','cpu','circuit']:['dc_motor','breadboard','engine','servo','drone','stepper','cpu','circuit'];
  for(const id of ids){
    await wait(log.length?4100:900);
    row={id,stalls:[]};
    turn++;send('turn.start');
    const scene=['engine','gears','cpu','circuit'].includes(id)?id:'part';
    send('scene.open',{scene,set:scene==='part'?{id,style:'real'}:{style:'real'},span:recovery?700:0});
    if(!recovery)send('turn.cancel');
    turn++;
    if(!recovery)send('turn.start');
    await wait(1050);
    const [pen,model]=await both('reading()');
    for(const data of [pen,model]){
      data.raf=stats(data.raf);data.timers=stats(data.timers);
    }
    log.push({...row,pen,model});
    console.log(id, 'delivery, first visible, longest pen/model frame, longest model timer, reported gaps',
      Math.round(model.dispatch),Math.round(row.visible),pen.raf.max,model.raf.max,model.timers.max,
      row.stalls.map(s=>[s.about,Math.round(s.value)]),row.upload);
    row=null;
  }
  const name=(recovery?'recovery':'wake')+(process.argv.includes('--before')?'-before':'');
  fs.writeFileSync(path.join(__dirname,'out',name+'.json'),JSON.stringify(log,null,2));
  assert.ok(log.every(r=>r.visible>0));
  const delayed=log[0];
  if(!recovery){
    assert.ok(delayed.visible>=320);
    assert.ok(delayed.stalls.every(s=>s.layer!=='model'||s.value<delayed.model.raf.max+50),
      'a queued command must not count the entire asynchronous load as a single missing frame');
  }else{
    assert.equal(delayed.upload.programs,0,'restoring a part must not leave engine programs for first use');
    assert.ok(warming.max<=150,'prepare without freezing the restored part');
  }
  assert.ok(log.every(r=>Math.max(r.pen.raf.max,r.model.raf.max)<=150),'waking after a still interval');
}
run().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
