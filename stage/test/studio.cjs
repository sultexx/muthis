const { app } = require('electron');
const { studio, localOnly } = require('../desktop/window.cjs');
const { setTimeout: wait } = require('node:timers/promises');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const errors = [];
app.on('web-contents-created',(_,wc)=>wc.on('console-message',e=>{
  if (e.level==='error') { errors.push(e.message); console.error(e.message,e.sourceId,e.lineNumber); }
}));
async function test() {
  await app.whenReady(); localOnly();
  const win = await studio(), wc = win.webContents;
  const read = js=>wc.executeJavaScript(js);
  const click = selector=>read('document.querySelector('+JSON.stringify(selector)+').click()');
  const choose = (list,key)=>click('#'+list+' [data-key="'+key+'"]');
  async function shot(name) {
    if (!process.argv.includes('--shots')) return;
    fs.mkdirSync(path.join(__dirname,'out'),{recursive:true});
    fs.writeFileSync(path.join(__dirname,'out','studio-'+name+'.png'),(await wc.capturePage()).toPNG());
  }
  const until = async js=>{
    for (let i=0;i<120;i++) { if (await read(js)) return; await wait(70); }
    assert.fail(js);
  };
  const surface='document.getElementById("surface").contentWindow';
  await until(surface+'.previewClock?.time>950');
  await shot('start');
  const pixels = surface+'.document.querySelector("#marks").getContext("2d")';
  const hasInk = () => read('((g)=>g.getImageData(0,0,g.canvas.width,g.canvas.height).data.some(x=>x))('+pixels+')');
  const advance = ms => read(surface+'.previewClock.tick('+ms+')');
  assert.ok(await hasInk());
  await advance(3100);
  await advance(250);
  assert.equal(await hasInk(),false,'a pointer survived three seconds and its fade');
  await choose('tabs','marks');
  for (const kind of ['circle','arrow','underline','point','box','bracket','correct','number']) {
    await choose('items',kind); await wait(kind==='number'?2200:1000);
    assert.ok(await hasInk(),kind);
    if (['box','bracket','correct','number'].includes(kind)) await shot(kind);
  }
  await advance(4000); await advance(250);
  assert.equal(await hasInk(),false);
  await click('#redraw');
  assert.ok(await hasInk());
  const send=m=>read(surface+'.previewMessage('+JSON.stringify(m)+')');
  await send({t:'turn.start'});
  await send({t:'state',value:'speaking'});
  await send({t:'mark',id:8,kind:'point',box:[400,350,440,390],say:5});
  await send({t:'say',id:5,text:'example',at_ms:0,dur_ms:4800});
  await advance(3400);
  assert.ok(await hasInk());
  await advance(1500);
  assert.equal(await hasInk(),false,'an explanation outlived its sentence');
  await choose('tabs','tools');
  await choose('items','pair');
  await wait(900);
  await shot('pair');
  assert.equal(await read(surface+'.document.querySelectorAll("[data-tool]").length'),2);
  await choose('items','failed');
  await wait(2900);
  await shot('failure');
  assert.ok(await read(surface+'.document.querySelector("[data-state=failed]").textContent.includes("ما")'));
  await choose('items','open_page');
  await wait(880);
  await shot('page');
  await choose('tabs','windows');
  for (const key of ['welcome','settings','status','demo']) {
    await choose('items',key);
    await until('document.querySelector("#quiet")?.contentDocument?.title.length > 5');
    await wait(160);
    await shot(key);
  }
  await click('#theme');
  await choose('tabs','turns');
  await wait(350);
  await click('#play');
  const time=await read(surface+'.previewClock.time');
  await wait(140);
  assert.equal(await read(surface+'.previewClock.time'),time);
  await click('#step');
  assert.ok(await read(surface+'.previewClock.time')>time);
  await click('#slow'); await click('#repeat'); await click('#slow');
  await wait(2900);
  await shot('replay');
  await choose('tabs','scenes');
  for (const name of ['engine','gears','circuit','rc','cpu']) {
    if (name!=='engine') await choose('items',name);
    for (const style of ['ink','real','plan','xray']) {
      await choose('styles',style);
      await until('document.querySelector("#model")?.dataset.style==="'+style+'"');
      await wait(process.argv.includes('--full')?2300:340);
      if (name==='engine' || process.argv.includes('--full')) await shot(name+'-'+style);
    }
    console.log(name,'4 styles');
  }
  await choose('tabs','states');
  assert.ok(!win.isDestroyed());
  assert.deepEqual(errors,[]);
  console.log('studio playback and scenes passed');
}
test().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
