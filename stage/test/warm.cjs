const {app}=require('electron');
const assert=require('node:assert/strict');
const {setTimeout:wait}=require('node:timers/promises');
const {overlay,localOnly}=require('../desktop/window.cjs');
const {memory}=require('./stats.cjs');
const errors=[];
app.on('web-contents-created',(_,wc)=>wc.on('console-message',e=>{
  console.log(e.level,e.message,e.lineNumber);
  if(e.level==='error')errors.push(e.message);
}));
async function test(){
  await app.whenReady();localOnly();
  const footprint=phase=>{
    const processes=app.getAppMetrics().map(p=>[p.type,Math.round(p.memory.workingSetSize/1024)]);
    console.log(phase,memory(app),processes);
  };
  let last,seq=0,ready,turn=1;
  footprint('Electron');
  const display=await overlay((_,fields)=>last=fields,(type,d)=>{
    if(type==='visible'&&d.layer==='model')ready=d.ref;
    if(type==='stall') console.log('stall',d.about,d.value);
  });
  const send=(t,scene,set)=>display.draw({t,scene,set,seq:++seq,turn});
  const wc=display.surface?.wc;
  footprint('Views loaded');
  const evaluate=js=>(wc||display.scene.wc).executeJavaScript(js);
  if(wc) {
    let prepared;
    for(let i=0;i<300;i++){
      const ms=await evaluate("import('muthis://stage/desktop/scene.mjs').then(m=>m.prepared())");
      if(!ms&&i%20===0)console.log(await evaluate("import('muthis://stage/desktop/scene.mjs').then(m=>m.loadingStep())"));
      if(ms){prepared=ms;footprint('Prepared after '+Math.round(ms)+' ms');break;}
      await wait(100);
    }
    assert.ok(prepared<=15000,'idle preparation took more than 15 seconds');
  }else await wait(15000);
  await evaluate(`window.shaders=[];
    {const gl=WebGL2RenderingContext.prototype,source=gl.shaderSource;
    gl.shaderSource=function(shader,text){
      const type=text.match(/#define SHADER_TYPE (\\w+)/)?.[1];
      if(text.includes('gl_Position'))shaders.push([type,text.includes('#define USE_INSTANCING'),text.match(/clippingPlanes\\[ (\\d+) /)?.[1]]);
      return source.call(this,shader,text);
    }};true`);
  send('turn.start');
  const times=[];
  for(const scene of ['engine','gears','cpu','rc','circuit','part','part','engine']){
    const id=scene==='part'?(times.length===5?'servo':'drone'):undefined;
    const start=performance.now();
    send('scene.open',scene,{style:scene==='cpu'?'ink':'real',speed:0,id});
    for(let i=0;i<600&&ready!==seq;i++)await wait(10);
    assert.equal(last?.scene,scene);
    assert.equal(ready,seq);
    const elapsed=performance.now()-start;
    times.push(elapsed);
    console.log('open',id||scene,Math.round(elapsed),memory(app),'shaders',await evaluate("shaders.splice(0)"));
    if(scene==='cpu'){
      send('scene.set',scene,{style:'real'});
      await wait(3000);
      const shaders=await evaluate("shaders.splice(0)");
      assert.deepEqual(shaders,[],'a CPU change rebuilt '+JSON.stringify(shaders));
    }
    if(scene==='engine'){
      await evaluate("window.built=0;{const gl=WebGL2RenderingContext.prototype, fn=gl.createProgram;gl.createProgram=function(){built++;return fn.call(this)}};true");
      send('scene.set',scene,{explode:1});
      await wait(1050);
      assert.equal(await evaluate('built'),0,'the first separation rebuilt a shader');
    }
    send('scene.close');
  }
  assert.deepEqual(errors,[]);
  assert.ok(Math.max(...times)<=600 && times.at(-1)<=150);
}
test().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
