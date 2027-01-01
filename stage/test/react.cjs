const {app}=require('electron');
const {setTimeout:wait}=require('node:timers/promises');
const {overlay,localOnly}=require('../desktop/window.cjs');
const {stats,memory}=require('./stats.cjs');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const results=fs.readFileSync(path.resolve(__dirname,'../../examples/results/results.jsonl'),'utf8').trim()
  .split(/\r?\n/).map(s=>JSON.parse(s)).filter(m=>m.t==='result');
async function main(){
  await app.whenReady();localOnly();
  let cursor={x:960,y:380};
  const d=await overlay(()=>{},()=>{},()=>cursor);
  const pen=js=>d.pen.wc.executeJavaScript(js),model=js=>d.surface.wc.executeJavaScript(js);
  for(let i=0;i<200&&!await model("import('muthis://stage/desktop/scene.mjs').then(m=>m.prepared())");i++)await wait(90);
  d.draw({t:'scene.open',scene:'engine',set:{style:'real'},turn:1});
  for(let i=0;i<200&&!d.scene.opened;i++)await wait(50);
  assert.ok(d.scene.opened);
  for(const result of [results[0],results[1],results[4]])d.draw(result);
  d.draw({t:'state',value:'idle'});
  await wait(1800);
  assert.equal(await model("papers.childElementCount"),3);
  const doze=process.argv.includes('--doze');
  const size="(()=>{const m=pen.querySelector('[data-body]').getCTM();return Math.hypot(m.a,m.b)})()";
  if(doze){
    const before=await pen(size);
    await wait(61000);
    const after=await pen(size);
    assert.ok(after>before*.5&&after<before*.7,'the sleeping character is still present at reduced scale');
    console.log('Sleeping scale relative to awake',after/before);
  }
  const counter="window.framesSeen=0; window.requestAnimationFrame=((base)=>fn=>{framesSeen++;return base(fn)})(requestAnimationFrame);true";
  await pen(counter);await model(counter);
  // Sample separate intervals so a process waking once is visible in the report.
  app.getAppMetrics();
  const intervals=[];
  for(let i=0;i<3;i++){
    // Stay between intentional breaths when awake. Sleep is continuous.
    await wait(doze?4500:3000);
    const loads=app.getAppMetrics().map(p=>[p.type,p.cpu.percentCPUUsage]);
    console.log('idle CPU by process',loads.map(([type,p])=>[type,p.toFixed(3)]));
    intervals.push(loads.reduce((sum,[,p])=>sum+p,0));
  }
  const cpu=intervals.reduce((a,b)=>a+b)/intervals.length;
  const frames=[await pen("framesSeen"),await model("framesSeen")];
  const idle={cpu,intervals,frames,...memory(app)};
  console.log('Still with three sheets',idle);
  if(doze){
    const sleeping=await pen(size);
    cursor={x:100,y:100};
    await wait(250);
    assert.equal(await pen('framesSeen'),0,'moving the pointer cannot wake the sleeping pen');
    d.draw({t:'turn.start',turn:2});
    await wait(850);
    assert.ok(await pen(size)>sleeping*1.5,'F9 wakes the pen');
  }
  const eye=[],drag=[];
  await pen(`window.eyes=pen.querySelector('rect[width="9.2"]').parentNode;true`);
  for(let i=0;i<16;i++){
    await wait(i%3===0?510:95);
    await pen(`window.observed=new Promise(ok=>{
      const old=eyes.getAttribute('transform');
      const observer=new MutationObserver(()=>{
        if(eyes.getAttribute('transform')!==old){
          observer.disconnect();requestAnimationFrame(()=>ok(performance.now()+performance.timeOrigin));
        }
      });
      observer.observe(eyes,{attributes:true});
      setTimeout(()=>{observer.disconnect();ok(null)},800);
    });true`);
    const start=performance.now()+performance.timeOrigin;
    cursor=i%2?{x:70,y:770}:{x:1460,y:40};
    const changed=await pen('observed');
    assert.ok(changed);
    eye.push(changed-start);
  }
  const [l,t,r,b]=d.hits.slice(3).reduce((a,b)=>(a[2]-a[0])*(a[3]-a[1])>(b[2]-b[0])*(b[3]-b[1])?a:b);
  const initial=await model("import('muthis://stage/desktop/scene.mjs').then(m=>m.view().yaw)");
  const input=(kind,x)=>d.draw({t:'input',kind,x,y:(t+b)/2,button:0});
  const x=(l+r)/2;
  input('pointerdown',x);
  for(let i=1;i<=16;i++){
    const t=performance.now();
    input('pointermove',x+i*2);
    await model('new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok(true))))');
    drag.push(performance.now()-t);
  }
  input('pointerup',x+32);
  const turned=await model("import('muthis://stage/desktop/scene.mjs').then(m=>m.view().yaw)");
  console.log('yaw',turned);
  assert.ok(Math.abs(turned-initial+.256)<1e-5);
  const counts={idle,eye:stats(eye),drag:stats(drag)};
  fs.mkdirSync(path.join(__dirname,'out'),{recursive:true});
  fs.writeFileSync(path.join(__dirname,'out/react.json'),JSON.stringify(counts));
  console.log(counts);
  assert.deepEqual(frames,[0,0]);assert.ok(cpu<1);
}
main().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
