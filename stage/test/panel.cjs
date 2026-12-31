const { app, screen } = require('electron');
const assert = require('node:assert/strict');
const {execFileSync}=require('node:child_process');
const path=require('node:path');
const {setTimeout:wait}=require('node:timers/promises');
const {localOnly,overlay}=require('../desktop/window.cjs');
async function test(){
  await app.whenReady();localOnly();
  const pos={x:12,y:12};
  const display=await overlay(()=>{},()=>{},()=>({...pos}));
  const {win}=display;
  const {scaleFactor:d}=screen.getPrimaryDisplay();
  const check=async(x,y,active)=>{
    Object.assign(pos,{x,y});await wait(100);
    assert.equal(win.isFocusable(),false);
    assert.equal(win.isFocused(),false);
    if(process.platform==='win32'){
      const handle=win.getNativeWindowHandle().readBigUInt64LE().toString();
      execFileSync('python',[path.join(__dirname,'native.py'),handle,active?'1':'0',Math.round(x*d),Math.round(y*d),'0'],{stdio:'inherit'});
    }
  };
  display.draw({t:'scene.open',scene:'engine',set:{style:'real'},turn:1});
  for(let i=0;i<300&&!display.hits.length;i++)await wait(50);
  await wait(300);
  const [x,y,r,b]=display.hits[0];
  await check(Math.round((x+r)/2),Math.round((y+b)/2),true);
  await check(15,15,false);
  const run=js=>display.surface.wc.executeJavaScript(js);
  const picked=await run(`import('muthis://stage/desktop/scene.mjs').then(m=>{
    const before=m.view();
    m.orbit(20,15);m.zoom(-70);
    for(let y=60;y<gl.clientHeight;y+=16)for(let x=30;x<gl.clientWidth;x+=12){
      const id=m.hit(x,y);
      if(id)return {before,after:m.view(),id:m.pickAt(x,y)};
    }
  })`);
  assert.ok(picked.id);
  assert.notEqual(picked.before.yaw,picked.after.yaw);
  assert.notEqual(picked.before.zoom,picked.after.zoom);
  console.log('Native gate, orbit, zoom and pick passed');
}
test().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
