// Run the real desktop against an in-memory core. No native pointer injection.
const {app}=require('electron');
const assert=require('node:assert/strict');
const {once}=require('node:events');
const {setTimeout:wait}=require('node:timers/promises');
const path=require('node:path');
const fs=require('node:fs');
const {localOnly,overlay}=require('../desktop/window.cjs');
const {Session}=require('../desktop/session.cjs');
const root=path.resolve(__dirname,'../../examples');
const rows=fs.readFileSync(path.join(root,'joint/circuit.jsonl'),'utf8').trim().split(/\r?\n/).map(s=>JSON.parse(s));
const failures=[];
async function check(name,f) {
  try {await f();console.log(name,'passed');}
  catch(e) {failures.push(name);console.error(name,e.message.slice(0,240));}
}
async function until(predicate) {
  for(let n=0;n<120;n++) {if(await predicate()) return;await wait(50);}
  assert.fail('timeout '+predicate);
}
app.on('window-all-closed',()=>{});
app.on('web-contents-created',(_,wc)=>wc.on('console-message',e=>{if(e.level==='error')console.error(e.message);}));
async function run() {
  await app.whenReady();localOnly();
  const messages=[];
  let peer;
  const view=await overlay((...args)=>peer.report(...args));
  peer=new Session(raw=>messages.push(JSON.parse(raw)),view.draw,{voice:1.1});
  const send=i=>peer.read(JSON.stringify(rows[i]));
  const read=js=>view.scene.wc.executeJavaScript(js);
  const state=()=>messages.findLast(m=>m.t==='scene.state');
  peer.start();
  send(0);send(1);
  const panel=view.scene;
  await panel.ready;
  await until(()=>panel.opened);
  await wait(600);
  await check('A9 no focus',()=>assert.equal(view.win.isFocusable(),false));
  await check('A6 values then readable names',()=>{
    const facts=state()?.facts||[];
    assert.match(facts[0]||'',/VA=8 V.*VB=4 V/);
    for(const k of ['Vs','R1','R2','R3','R4']) assert.ok(facts.some(f=>f.startsWith(k+' ')&&/[\u0600-\u06ff]/.test(f)),k);
    assert.ok(facts.length<=20 && facts.join('\n').length<=2000 && facts.every(s=>s.length<=160));
  });
  await check('A4 pointer changes and leaves',async()=>{
    const move=async (x,y)=>read('window.dispatchEvent(new PointerEvent("pointermove",{clientX:'+x+',clientY:'+y+'}))');
    const point=await read(`import('muthis://stage/desktop/scene.mjs').then(m=>{
      for(let y=70;y<gl.clientHeight;y+=12)for(let x=40;x<gl.clientWidth;x+=15)if(m.hit(x,y))return [x,y];
    })`);
    assert.ok(point);
    await move(...point);
    await wait(300);
    assert.ok(state()?.pointing && !state().selected,'no part under mouse');
    const n=messages.length;
    for(let i=0;i<18;i++) await move(...(i%2?point:[10,10]));
    await wait(250);
    assert.ok(messages.length-n<=2);
    await read('window.dispatchEvent(new PointerEvent("pointerleave"))');
    await wait(260);
    assert.equal(state().pointing,null);
  });
  const count=async()=>read('window.count=0;window.requestAnimationFrame=((r)=>cb=>{count++;return r(cb)})(requestAnimationFrame);true');
  await check('A3 stationary circuit sleeps',async()=>{
    await wait(650);await count();await wait(800);
    assert.equal(await read('count'),0);
  });
  await check('A1 four turns through a cut',async()=>{
    send(2);send(3);await wait(120);
    assert.ok(view.scene===panel,'closed on idle');
    send(4);send(5);await until(()=>state()?.state.R2===6);
    assert.deepEqual(state().dropped,['R3: 1000001 -> 1000000']);
    send(6);send(7);send(8);await until(()=>state()?.state.style==='plan');
    await wait(120);send(9);send(10);await wait(120);
    assert.ok(view.scene===panel);
    await count();await wait(400);assert.equal(await read('count'),0,'old scene transition still moving');
    send(11);send(12);send(13);await until(()=>state()?.state.R4===6000);
    assert.equal(state().state.R1,1);
    assert.equal(state().state.R2,6);
    assert.equal(state().state.style,'plan');
    assert.ok(view.scene===panel);
  });
  const draw=(t,fields={})=>view.draw({t,turn:peer.turn,...fields});
  async function open(name,set={}) {
    draw('scene.open',{scene:name,set});
    const item=view.scene;
    await item.ready;await until(()=>item.opened);await wait(400);
  }
  async function close(js) {
    await read('requestAnimationFrame(()=>{'+js+'});true');
    await until(()=>view.scene===null);
  }
  await check('A2 close, break and replace',async()=>{
    if(!view.scene) await open('circuit');
    await close('document.getElementById("close").click()');
    assert.equal(messages.at(-1).t,'scene.close');
    assert.equal(messages.at(-1).scene,'circuit');
    if(process.argv.includes('--record') && !failures.length) {
      const dir=path.join(root,'stage_messages');
      fs.mkdirSync(dir,{recursive:true});
      fs.writeFileSync(path.join(dir,'circuit.jsonl'),messages.map(m=>JSON.stringify(m)).join('\n')+'\n');
    }
    await open('gears');
    const previous=view.surface.wc;
    await read('requestAnimationFrame(()=>gl.dispatchEvent(new Event("webglcontextlost")));true');
    await until(()=>view.surface.wc!==previous&&view.scene?.opened);
    await close('document.getElementById("gl").dispatchEvent(new Event("webglcontextlost"))');
    assert.equal(messages.at(-1).t,'scene.close');
    assert.equal(messages.at(-1).scene,'gears');
    await open('cpu');
    await open('circuit');
    draw('scene.close');
    assert.equal(messages.filter(m=>m.t==='scene.close').length,2,'echoed a core action');
    assert.equal(view.scene,null);
  });
  await check('A13 ground label clears the lower dimension',async()=>{
    await open('circuit');
    await read(`window.labels=[];const proto=CanvasRenderingContext2D.prototype, original=proto.fillText;
      proto.fillText=function(s,x,y,...args){
        if(s==='GND'||s==='32.1') labels.push([s,this.getTransform().f+y,this.measureText(s).actualBoundingBoxDescent]);
        return original.call(this,s,x,y,...args);
      };true`);
    draw('scene.set',{scene:'circuit',set:{style:'plan'}});
    await until(()=>read('labels.length>=2'));
    const labels=await read('labels');
    const [,ground]=labels.find(l=>l[0]==='GND'), [,line]=labels.find(l=>l[0]==='32.1');
    assert.ok(Math.abs(ground-line)>25,JSON.stringify(labels.slice(-2)));
  });
  draw('scene.close');
  await check('A7 three marks, six seconds after the answer',async()=>{
    draw('turn.start');draw('state',{value:'speaking'});
    draw('say',{id:1,text:'example',at_ms:0,dur_ms:300});
    for(let id=1;id<=4;id++) draw('mark',{kind:'point',id,say:1,box:[100*id-4,196,100*id+4,204]});
    await wait(500);draw('state',{value:'idle'});
    const visible=()=>view.pen.wc.executeJavaScript('[1,2,3,4].map(i=>marks.getContext("2d").getImageData(100*i-12,188,24,24).data.some(n=>n))');
    await wait(5000);
    assert.deepEqual(await visible(),[false,true,true,true]);
    await wait(1350);
    assert.deepEqual(await visible(),[false,false,false,false]);
  });
  if(failures.length)throw Error(failures.join(', '));
}
run().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
