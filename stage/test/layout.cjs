const {app}=require('electron');
const {localOnly,overlay}=require('../desktop/window.cjs');
const {setTimeout:wait}=require('node:timers/promises');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const rows=[];
for(const dir of ['tests/v6/messages','examples/v6_messages','examples/walk']){
  const folder=path.resolve(__dirname,'../..',dir);
  for(const file of fs.readdirSync(folder).filter(f=>f.endsWith('.jsonl'))){
    const messages=fs.readFileSync(path.join(folder,file),'utf8').trim().split(/\r?\n/).map(JSON.parse);
    for(const m of messages)if(m.t==='mark'&&!m.on){
      const say=messages.find(p=>p.turn===m.turn&&p.t==='say'&&p.id===m.say);
      if(say)rows.push([m,say.text]);
    }
  }
}
async function test(){
  await app.whenReady();localOnly();
  const d=await overlay(()=>{},()=>{},()=>({x:1,y:1}));
  const read=q=>d.pen.wc.executeJavaScript(q);
  const errors=[];
  for(const [m,text] of rows){
    d.draw({t:'turn.start'});d.draw({...m,step:1,say:1});
    d.draw({t:'say',id:1,at_ms:0,dur_ms:5000,text});d.draw({t:'state',value:'speaking'});
    await wait(1080);
    const {rects,body,caption}=await read(`(()=>{
      const box=r=>[r.left,r.top,r.right,r.bottom];
      return {rects:[...pen.querySelectorAll('mask g rect')].map(r=>['x','y','width','height'].map(k=>+r.getAttribute(k))).map(([l,t,w,h])=>[l,t,l+w,t+h]),
      body:box(pen.querySelector('[data-body]>path').getBoundingClientRect()),caption:box(caption.getBoundingClientRect())};
    })()`);
    const rect=(a,b)=>a[0]<b[2]&&a[2]>b[0]&&a[1]<b[3]&&a[3]>b[1];
    if(rects.length<3||rects.some((r,i)=>rect(r,body)||rects.slice(i+1).some(b=>rect(b,r)))||caption[2]<=caption[0])
      errors.push({m:m.box,rects,body,caption});
  }
  console.log(rows.length,'recorded placements',errors.length,'collisions');
  assert.ok(rows.length>=10);assert.deepEqual(errors.slice(0,1),[]);
}
test().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
