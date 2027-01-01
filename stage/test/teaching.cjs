const {app,screen}=require('electron');
const {localOnly,overlay}=require('../desktop/window.cjs');
const {setTimeout:wait}=require('node:timers/promises');
const {stats,memory}=require('./stats.cjs');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const errors=[];
app.on('web-contents-created',(_,wc)=>wc.on('console-message',e=>{
  if(e.level==='error'){errors.push(e.message);console.error(e.message);}
}));
async function run(){
  await app.whenReady();localOnly();
  fs.mkdirSync(path.join(__dirname,'out'),{recursive:true});
  const {size,scaleFactor,displayFrequency}=screen.getPrimaryDisplay();
  const timings=[],due=new Map(),cancel=[],laps=[];
  const d=await overlay(()=>{},(type,row)=>{
    if(type!=='visible')return;
    if(row.about==='mark'&&due.has(row.ref))timings.push(row.value-due.get(row.ref));
    if(row.about==='turn.cancel'){
      cancel.push(row.value);
      if(row.value>70)console.log('Slow cut, turn and ms',row.turn,row.value);
    }
  },()=>({x:1,y:1}));
  let seq=0,turn=0;
  const send=(t,data={})=>{d.draw({t,turn,seq:++seq,...data});return seq};
  const pen=js=>d.pen.wc.executeJavaScript(js);
  const surface=js=>d.surface.wc.executeJavaScript(js);
  for(let i=0;i<160&&!await surface("import('./scene.mjs').then(m=>m.prepared())");i++)await wait(100);
  const rest=memory(app);
  console.log({size,scaleFactor,displayFrequency,rest});
  const now=()=>performance.timeOrigin+performance.now();
  const step=(i,n)=>({id:i,step:i,kind:i%2?'circle':'underline',
    box:[180+260*(n%6),110+170*Math.floor(n/6),260+260*(n%6),142+170*Math.floor(n/6)]});
  const thirty=()=>{
    turn++;send('turn.start');send('state',{value:'speaking'});
    for(let i=1;i<=30;i++)send('mark',{...step(i,i-1),note:'الخطوة '+i,kind:'point'});
  };
  if(process.argv.includes('--burst')){
    // Stress the frame immediately following F9 with the maximum set of
    // new numbered marks. Count full canvas clears in one display frame.
    await pen(`(()=>{
      let count=0;
      window.peak=0;
      const ctx=marks.getContext('2d'),clear=ctx.clearRect.bind(ctx);
      ctx.clearRect=(...args)=>{window.peak=Math.max(peak,++count);clear(...args)};
      requestAnimationFrame(function tick(){count=0;requestAnimationFrame(tick)});
    })()`);
    thirty();
    for(let i=0;i<10;i++){
      await wait(330);
      assert.equal(await pen('+pen.dataset.steps'),30);
      send('turn.cancel');
      thirty();
    }
    await wait(400);
    const peak=await pen('peak');
    console.log('Peak clears, cut ms',peak,stats(cancel));
    assert.equal(cancel.length,10);
    assert.ok(Math.max(...cancel)<100,'cut with immediate teaching burst');
    assert.ok(peak<=5,'avoid repainting a growing list for each incoming step');
    assert.deepEqual(errors,[]);
    return;
  }
  const batch=process.argv.includes('--quick')?1:10;
  for(let j=0;j<batch;j++){
    turn++;send('turn.start');
    send('state',{value:'thinking'});
    await pen(`window.gaps=[];window.sampleId=requestAnimationFrame(function sample(t){
      if(window.prev)gaps.push(t-prev);window.prev=t;window.sampleId=requestAnimationFrame(sample);
    });true`);
    const origin=now()+120;
    for(let i=1;i<=10;i++){
      const at_ms=(i-1)*1100,received=now();
      const seq=send('mark',{...step(i,(i*7+j)%30),say:i,received});
      due.set(seq,origin+at_ms-received);
      send('say',{id:i,at_ms,dur_ms:1100,text:'هنا الخطوة '+i});
    }
    await wait(Math.max(0,origin-now()));
    send('state',{value:'speaking',received:origin});
    await wait(11000);
    send('state',{value:'idle'});
    // A new batch can start before the previous callback wakes. Retire its
    // handle so a single display tick cannot be sampled by two loops.
    laps.push(...await pen('cancelAnimationFrame(window.sampleId);window.prev=null;gaps'));
    assert.equal(await pen('+pen.dataset.steps'),10);
    send('turn.cancel');
    console.log('Batch',j+1,stats(timings));
  }
  thirty();
  const visiblePoints=()=>pen(`(()=>{
    const g=marks.getContext('2d');
    let count=0;
    for(let i=0;i<30;i++){
      const x=220+260*(i%6),y=126+170*Math.floor(i/6);
      if(g.getImageData(x,y,1,1).data[3]>0)count++;
    }
    return count;
  })()`);
  await wait(500);
  assert.equal(await pen('+pen.dataset.steps'),30);
  assert.equal(await visiblePoints(),30);
  send('state',{value:'idle'});
  await wait(5300);assert.equal(await pen('+pen.dataset.steps'),30);
  assert.equal(await visiblePoints(),30);
  await wait(1100);assert.equal(await pen('+pen.dataset.steps'),0);
  assert.equal(await visiblePoints(),0);
  const report={size,scaleFactor,displayFrequency,rest,frames:stats(laps),touch:stats(timings),
    within:timings.filter(t=>t>=-400&&t<=150).length,cancel:stats(cancel),errors};
  console.log(report);
  fs.writeFileSync(path.join(__dirname,'out',batch===1?'teaching-short.json':'teaching.json'),JSON.stringify(report,null,2));
  assert.deepEqual(errors,[]);assert.ok(report.within>=.95*batch*10);
  assert.equal(report.touch.n,batch*10);
  assert.ok(laps.every(t=>t>0),'one sample per displayed frame');
  assert.ok(report.frames.p95<=16.7&&report.frames.max<=100,'drawing frame budget');
  assert.ok(report.cancel.max<100&&report.cancel.n===batch,'cancellation budget');
}
run().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
