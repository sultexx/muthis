const {app,screen}=require('electron');
const assert=require('node:assert/strict');
const {setTimeout:wait}=require('node:timers/promises');
const fs=require('node:fs'),path=require('node:path');
const {overlay,localOnly}=require('../desktop/window.cjs');
const {Session}=require('../desktop/session.cjs');
const out=path.join(__dirname,'out');
const errors=[];
app.on('web-contents-created',(_,wc)=>wc.on('console-message',e=>{
  if(e.level==='error'){errors.push(e.message);console.error(e.message,e.lineNumber);}
}));
async function until(f,ms=8000){
  const end=performance.now()+ms;
  do{if(await f())return;await wait(12);}while(performance.now()<end);
  throw Error('timeout '+f);
}
async function test(){
  await app.whenReady();localOnly();
  fs.mkdirSync(out,{recursive:true});
  const seen=[],sent=[];
  let seq=0,turn=1;
  const display=await overlay((...args)=>{if(args[1])seen.push(args[1]);link.report(...args);});
  const link=new Session(raw=>sent.push(JSON.parse(raw)),display.draw);
  const send=(t,data)=>link.read(JSON.stringify({v:1,t,turn,seq:++seq,...data}));
  const run=js=>display.surface.wc.executeJavaScript(js);
  const bounds=display.win.getBounds(),wc=display.surface.wc;
  assert.equal(display.win.isFocusable(),false);
  assert.equal(display.win.isContentProtected(),true);
  const box=()=>run('(()=>{const {x,y,width,height}=object.getBoundingClientRect();return {x:Math.round(x),y:Math.round(y),width:Math.floor(width),height:Math.floor(height)}})()');
  await until(()=>run("import('muthis://stage/desktop/scene.mjs').then(m=>m.prepared())"),20000);
  send('turn.start');
  for(const cut of [false,true]){
    send('scene.open',{scene:'part',set:{id:'drone'}});
    if(cut){send('turn.cancel');turn++;send('turn.start');}
    send('scene.open',{scene:'part',set:{id:'servo'}});
    await until(()=>display.scene?.opened&&seen.at(-1)?.state.id==='servo');
    await wait(250);
    assert.ok(!seen.some(f=>f.state.id==='drone'));
  }
  send('scene.open',{scene:'engine',set:{style:'real',speed:0}});
  await until(()=>seen.at(-1)?.scene==='engine'&&display.hits.length>0);
  await wait(400);
  assert.equal(display.surface.wc,wc);
  const b=await box();
  assert.ok(b.width<=bounds.width*.45);
  assert.equal(await run("getComputedStyle(handle).display"),'none');
  console.log('object',b,'targets',display.hits.length);
  const [l,t,r,d]=display.hits.reduce((a,b)=>(a[2]-a[0])*(a[3]-a[1])>(b[2]-b[0])*(b[3]-b[1])?a:b);
  const x=(l+r)/2,y=(t+d)/2;
  const gesture=(kind,dx,dy,button=0)=>display.draw({t:'input',kind,x:x+dx,y:y+dy,button});
  display.draw({t:'cursor',x,y});
  await wait(210);
  assert.ok(await run('!controls.hidden'));
  gesture('pointerdown',0,0,2);gesture('pointermove',28,35,2);gesture('pointerup',28,35,2);
  await wait(100);const moved=await box();
  assert.ok(Math.abs(moved.x-b.x)>5&&Math.abs(moved.y-b.y)>5);
  assert.deepEqual(display.win.getBounds(),bounds);
  assert.equal(display.win.isFocused(),false);
  display.draw({t:'cursor',x:0,y:0});
  if(process.argv.includes('--shots')){
    for(const style of ['real','xray','plan','ink']){
      send('scene.set',{scene:'engine',set:{style}});
      await wait(2600);
      for(const [name,color] of [['white','#ffffff'],['dark','#15191f']]){
        await run('document.documentElement.style.backgroundColor='+JSON.stringify(color));
        await wait(120);
        const image=await wc.capturePage(await box());
        fs.writeFileSync(path.join(out,'float-'+name+'-'+style+'.png'),image.resize({width:480}).toPNG());
      }
    }
    await run("document.documentElement.style.backgroundColor=''");
  }
  send('scene.set',{scene:'engine',set:{sel:'piston',style:'real'}});
  await wait(250);
  // A late worker result must not change a cancelled turn.
  send('scene.set',{scene:'engine',set:{stroke:62}});
  send('turn.cancel');turn++;send('turn.start');
  await wait(2600);
  assert.equal(seen.at(-1).state.stroke,68);
  send('scene.open',{scene:'gears',set:{style:'ink',z1:20}});
  await until(()=>seen.at(-1)?.state.z1===20);
  send('scene.open',{scene:'gears',set:{style:'plan'}});
  await until(()=>seen.at(-1)?.state.z1===16);
  assert.equal(display.surface.wc,wc);
  send('scene.open',{scene:'engine',set:{sel:'piston',style:'real'}});
  await until(()=>seen.at(-1)?.scene==='engine');
  const start=performance.now();
  wc.forcefullyCrashRenderer();
  await until(()=>display.surface.wc!==wc&&display.scene?.opened);
  const recovered=performance.now()-start;
  console.log('recovered ms',recovered);
  assert.equal(seen.at(-1).state.sel,'piston');
  await run("setTimeout(()=>gl.dispatchEvent(new Event('webglcontextlost')),30);true");
  await until(()=>sent.at(-1)?.t==='scene.close');
  assert.ok(!display.pen.wc.isDestroyed());
  assert.equal(display.scene,null);
  assert.ok(recovered<=2000);
  assert.deepEqual(errors.filter(e=>!e.includes('Scene failed')),[]);
}
test().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
