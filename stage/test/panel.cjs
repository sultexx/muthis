const { app, screen } = require('electron');
const assert = require('node:assert/strict');
const { once } = require('node:events');
const { execFileSync } = require('node:child_process');
const path = require('node:path');
const { setTimeout: wait } = require('node:timers/promises');
const { localOnly, overlay } = require('../desktop/window.cjs');
app.on('window-all-closed',()=>{});
app.on('web-contents-created',(_,wc)=>wc.on('console-message',e=>console.log(e.message,e.sourceId,e.lineNumber)));
// Return from the evaluation before the action destroys its own renderer.
async function expectClose({win,wc}, action) {
  const closed=once(win,'closed',{signal:AbortSignal.timeout(4000)});
  await wc.executeJavaScript(`requestAnimationFrame(()=>{ ${action} }); true`);
  await closed;
  assert.ok(win.isDestroyed());
}
async function test() {
  await app.whenReady(); localOnly();
  let state;
  const desktop=await overlay((_turn,m)=>{state=m;});
  const draw=(t,m={})=>desktop.draw({t,turn:1,...m});
  draw('turn.start');
  draw('scene.open',{scene:'engine',set:{style:'real'}});
  const panel=desktop.scene;
  await panel.ready;
  for(let i=0; i<80 && !state; i++) await wait(100);
  await wait(500);
  assert.ok(panel.win,'no interactive window');
  const run=js=>panel.wc.executeJavaScript(js);
  const r=panel.win.getBounds();
  console.log('bounds',r,'visible',panel.win.isVisible(),'protected',panel.win.isContentProtected());
  assert.equal(state?.scene,'engine');
  const primary=screen.getPrimaryDisplay();
  assert.ok(r.width<primary.size.width && r.height<primary.size.height);
  if (process.platform==='win32') {
    const handle=panel.win.getNativeWindowHandle().readBigUInt64LE().toString();
    const python=path.join(__dirname,'../.venv/Scripts/python.exe');
    execFileSync(python,[path.join(__dirname,'native.py'),handle,'1',
      Math.round((r.x+r.width/2)*primary.scaleFactor),Math.round((r.y+r.height/2)*primary.scaleFactor),'0'],{stdio:'inherit'});
  }
  const part=await run(`(async()=>{
    const {pickAt,orbit,zoom,view}=await import('muthis://stage/desktop/scene.mjs');
    const before=view();
    let id;
    for(let y=100;!id && y<innerHeight-40;y+=25)
      for(let x=100;!id && x<innerWidth-40;x+=25) id=pickAt(x,y);
    orbit(20,30); zoom(-70);
    return {id,name:document.querySelector('#part').textContent,before,after:view()};
  })()`);
  assert.ok(part.id && part.name);
  assert.equal(state.selected,part.id);
  assert.notEqual(part.before.yaw,part.after.yaw);
  assert.notEqual(part.before.zoom,part.after.zoom);
  await run('window.stage.action("bounds",'+JSON.stringify({x:r.x+68,y:r.y+40,width:r.width-80,height:r.height-74})+')');
  await wait(220);
  const moved=panel.win.getBounds();
  assert.ok(moved.x>r.x+60 && moved.y>r.y+30 && moved.width<r.width-60 && moved.height<r.height-65);
  await run('document.querySelector("#pin").click()');
  await wait(100);
  draw('state',{value:'idle'});
  assert.ok(desktop.scene?.pinned);
  await expectClose(panel,'document.querySelector("#close").click()');
  assert.equal(desktop.scene,null);
  assert.ok(!desktop.win.isDestroyed());
  draw('scene.open',{scene:'gears',set:{style:'ink'}});
  await desktop.scene.ready;
  for (let i=0;i<80 && !state;i++) await wait(100);
  assert.equal(state?.scene,'gears');
  await expectClose(desktop.scene,'document.querySelector("#gl").dispatchEvent(new Event("webglcontextlost"))');
  assert.ok(!desktop.win.isDestroyed() && desktop.scene===null,'broken scene retained');
  draw('scene.open',{scene:'cpu'});
  await desktop.scene.ready;
  for (let i=0;i<80 && !state;i++) await wait(100);
  assert.equal(state?.scene,'cpu');
  draw('turn.cancel');
  console.log('scene failure contained, replacement opened');
  console.log('picked',part.id,'orbit, zoom, move, resize, pin, close passed');
}
test().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
