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
  wc.setBackgroundThrottling(false);
  const read = js=>wc.executeJavaScript(js);
  const click = selector=>read('document.querySelector('+JSON.stringify(selector)+').click()');
  const choose = (list,key)=>click('#'+list+' [data-key="'+key+'"]');
  async function shot(name) {
    if (!process.argv.includes('--shots')) return;
    fs.mkdirSync(path.join(__dirname,'out'),{recursive:true});
    fs.writeFileSync(path.join(__dirname,'out','studio-'+name+'.png'),(await wc.capturePage()).toPNG());
  }
  const until = async js=>{
    for (let i=0;i<460;i++) { if (await read(js)) return; await wait(70); }
    assert.fail(js);
  };
  const surface='document.getElementById("surface").contentWindow';
  async function elapsed(ms) {
    const start=await read(surface+'.previewClock.time');
    await until(surface+'.previewClock.time>='+ (start+ms));
  }
  await until(surface+'.previewClock?.time>950');
  await shot('start');
  await until(surface+'.previewClock.time>=1590');
  assert.ok(await read(surface+'.document.querySelector("[data-body]").getCTM().e > '+
    'document.querySelector("#formula").getBoundingClientRect().right-document.querySelector("#desk").getBoundingClientRect().left+25'));
  const pixels = surface+'.document.querySelector("#marks").getContext("2d")';
  const hasInk = () => read('((g)=>g.getImageData(0,0,g.canvas.width,g.canvas.height).data.some(x=>x))('+pixels+')');
  const advance = ms => read(surface+'.previewClock.tick('+ms+')');
  assert.ok(await hasInk());
  await advance(3500);
  assert.ok(await hasInk());
  await advance(1400);
  await advance(250);
  assert.equal(await hasInk(),false,'a pointer survived six seconds and its fade');
  const send=m=>read(surface+'.previewMessage('+JSON.stringify(m)+')');
  await send({t:'state',value:'idle'});
  await advance(60001);
  assert.equal(await read(surface+'.document.getElementById("pen").style.display'),'none');
  await send({t:'turn.start'});
  await send({t:'state',value:'listening'});
  const outline=()=>read(surface+'.document.querySelector("[data-body] path").getAttribute("d")');
  for (let i=0;i<45;i++) await advance(34);
  const calm=await outline();
  await advance(30);
  assert.equal(await outline(),calm,'a silent microphone caused ripples');
  await send({t:'state',value:'listening',level:.95});
  await advance(34);
  assert.notEqual(await outline(),calm);
  console.log('doze, calm microphone and reported level passed');
  await choose('tabs','marks');
  for (const kind of ['circle','arrow','underline','point','box','bracket','correct','number']) {
    await choose('items',kind); await elapsed(kind==='number'?2450:1100);
    assert.ok(await hasInk(),kind);
    if (kind==='number') {
      const clear=await read(`((doc)=>{
        const {e:x,f:y}=doc.querySelector('[data-body]').getCTM();
        return [...doc.querySelectorAll('mask g rect')].every(rect=>{
          const r=rect.getBBox();
          return x<r.x-25 || y<r.y-28 || x>r.x+r.width+25 || y>r.y+r.height+28;
        });
      })(${surface}.document)`);
      assert.ok(clear,'resting body intersects a numbered line');
    }
    if (['box','bracket','correct','number'].includes(kind)) await shot(kind);
  }
  await advance(6500); await advance(250);
  assert.equal(await hasInk(),false);
  await click('#redraw');
  assert.ok(await hasInk());
  await send({t:'turn.start'});
  await send({t:'state',value:'speaking'});
  await send({t:'mark',id:8,kind:'point',box:[400,350,440,390],say:5});
  await send({t:'say',id:5,text:'example',at_ms:0,dur_ms:4800});
  await advance(3400);
  assert.ok(await hasInk());
  await advance(1500);
  assert.ok(await hasInk());
  await send({t:'state',value:'idle'});
  await advance(5000);
  assert.ok(await hasInk());
  await advance(1300);
  assert.equal(await hasInk(),false,'an explanation outlived its grace period');
  await choose('tabs','tools');
  await choose('items','pair');
  await elapsed(900);
  await shot('pair');
  assert.equal(await read(surface+'.document.querySelectorAll("[data-tool]").length'),2);
  await choose('items','failed');
  await elapsed(2850);
  await shot('failure');
  assert.ok(await read(surface+'.document.querySelector("[data-state=failed]").textContent.includes("ما")'));
  await choose('items','open_page');
  await elapsed(880);
  await shot('page');
  if (process.argv.includes('--full')) {
    for (const key of ['search','read_file','ask_document','run_code','look','build','unknown']) {
      await choose('items',key);
      await elapsed(875);
      assert.equal(await read(surface+'.document.querySelector("[data-tool]").dataset.tool'),key);
      await shot(key);
    }
  }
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
  if (process.argv.includes('--full')) {
    for (const key of ['course','editor','route','interrupt','engine']) {
      await choose('items',key);
      await until('document.querySelector("progress").value===1');
      assert.equal(await hasInk(),false);
      assert.equal(await read(surface+'.document.querySelector("#caption").textContent'),'');
      assert.equal(await read('!!document.querySelector("#model")'),false);
      console.log('played',key);
    }
  }
  await choose('tabs','scenes');
  for (const name of ['engine','gears','circuit','rc','cpu','search']) {
    if (name!=='engine') await choose('items',name);
    for (const style of ['ink','real','plan','xray']) {
      await choose('styles',style);
      await until('document.querySelector("#model")?.dataset.style==="'+style+'"');
      await elapsed(process.argv.includes('--full')?2300:340);
      assert.equal(await read('document.getElementById("model").contentDocument.body.dataset.style'),style);
      if (name==='search' || name==='engine' || process.argv.includes('--full')) await shot(name+'-'+style);
    }
    console.log(name,'4 styles');
  }
  await choose('tabs','states');
  assert.ok(!win.isDestroyed());
  assert.deepEqual(errors,[]);
  console.log('studio playback and scenes passed');
}
test().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
