const { app }=require('electron');
const assert=require('node:assert/strict');
const { setTimeout: wait }=require('node:timers/promises');
const { localOnly }=require('../desktop/window.cjs');
const { quiet }=require('../desktop/quiet.cjs');
app.on('window-all-closed',()=>{});
async function test() {
  await app.whenReady(); localOnly();
  const sent=[], views=[];
  const ui=quiet({draw:m=>views.push(m),send:(t,m)=>sent.push({t,...m}),save:false});
  const run=js=>ui.panel.webContents.executeJavaScript(js);
  await ui.first();
  await wait(100);
  const steps=new Set();
  for (let i=0;i<3;i++) {
    steps.add(await run('document.querySelector("h2").textContent'));
    await run('document.getElementById("next").click()');
    await wait(80);
  }
  assert.equal(steps.size,3);
  assert.equal(ui.first(),null);
  await ui.open('status');
  await wait(100);
  assert.equal(await run('document.querySelectorAll("article:not([data-ok])").length'),6);
  const stamp=Date.now();
  for (const row of require('../dev/status.json')) ui.receive({t:'health',...row,checked_ms:stamp});
  ui.receive({t:'health',service:'mic',ok:false,hint:'late',checked_ms:stamp-1});
  await wait(100);
  assert.equal(await run('document.querySelectorAll("article[data-ok=true]").length'),4);
  assert.equal(await run('document.querySelectorAll("article[data-ok=false]").length'),2);
  ui.receive({t:'setting',key:'answers',value:'short'});
  await ui.open('settings');
  await wait(100);
  const prefs={mood:'playful',voice:1.2,pace:.8,size:1,corner:'top-left',answers:'full'};
  for (const [key,value] of Object.entries(prefs)) {
    await run('(()=>{const f=document.getElementById("'+key+'");f.value="'+value+'";f.dispatchEvent(new Event("change"));})()');
  }
  await wait(120);
  assert.deepEqual(views.at(-1).values,prefs);
  assert.deepEqual(sent,[{t:'setting',key:'voice',value:1.2}]);
  assert.equal(views.at(-1).values.pace,.8);
  console.log('three steps, six unknown checks, simulated checks and six controls passed');
}
test().then(()=>app.quit(),e=>{console.error(e);app.exit(1);});
