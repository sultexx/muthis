const { app }=require('electron');
const { localOnly, studio }=require('../desktop/window.cjs');
const {setTimeout:wait}=require('node:timers/promises');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const out=path.join(__dirname,'out'), errors=[];
app.on('web-contents-created',(_,wc)=>wc.on('console-message',e=>{
  if(e.level==='error'){ errors.push(e.message);console.error(e.message,e.sourceId,e.lineNumber); }
}));
async function check(){
  await app.whenReady();localOnly();
  const win=await studio(true);
  const wc=win.webContents, read=code=>wc.executeJavaScript(code);
  const until=async code=>{
    for(let n=0;n<300;n++){if(await read(code))return;await wait(75);}
    throw Error('timeout '+code);
  };
  await until('document.querySelector("#model")?.dataset.name==="part" && document.querySelector("#reference")?.dataset.name==="engine"');
  fs.mkdirSync(out,{recursive:true});
  for(const style of ['real','ink','plan','xray']){
    if(style!=='real') await read('document.querySelector("#styles [data-key='+style+']").click()');
    await until('["model","reference"].every(id=>document.getElementById(id)?.dataset.style==="'+style+'")');
    const time=await read('model.contentWindow.previewClock.time');
    await until('model.contentWindow.previewClock.time>'+ (time+(style==='real'?850:3250)));
    fs.writeFileSync(path.join(out,'pair-'+style+'.png'),(await wc.capturePage()).toPNG());
    console.log('side by side',style);
    if (process.argv.includes('--quick'))break;
  }
  if(!process.argv.includes('--quick')){
    await read('document.querySelector("#tabs [data-key=library]").click()');
    const ids=await read('[...document.querySelectorAll("#items button")].map(b=>b.dataset.key)');
    assert.deepEqual(ids.slice().sort(),fs.readdirSync(path.join(__dirname,'../parts'),{withFileTypes:true})
      .filter(f=>f.isDirectory()).map(f=>f.name).sort());
    const filter=q=>read('(()=>{const box=document.getElementById("filter"); box.value='+JSON.stringify(q)+
      '; box.dispatchEvent(new Event("input"));return [...document.querySelectorAll("#items button:not([hidden])")].map(b=>b.dataset.key)})()');
    assert.deepEqual(await filter('رولمان'),['ball_bearing']);
    assert.deepEqual(await filter('sG-90'),['servo']);
    assert.deepEqual(await filter('لا يوجد'),[]);
    assert.equal(await read('document.getElementById("empty").hidden'),false);
    assert.deepEqual(await filter(''),ids);
    await read('document.querySelector("#styles [data-key=real]").click()');
    await read('document.querySelector("#items [data-key=drone]").click()');
    await until('document.querySelector("#model")?.dataset.id==="drone"');
    await wait(800);
    fs.writeFileSync(path.join(out,'library-view.png'),(await wc.capturePage()).toPNG());
    await read('document.getElementById("versus").click()');
    for(const id of ['drone',...ids.filter(x=>x!=='drone')]){
      if(id!=='drone')await read('document.querySelector("#items [data-key='+id+']").click()');
      await until('document.querySelector("#model")?.dataset.id==="'+id+'" && document.querySelector("#reference")?.dataset.name==="engine"');
      for(const style of ['real','ink','plan','xray']){
        await read('document.querySelector("#styles [data-key='+style+']").click()');
        await until('["model","reference"].every(id=>document.getElementById(id)?.dataset.style==="'+style+'")');
        // Settle the complete sketch and the travelling seam in both documents.
        await read('["model","reference"].forEach(id=>document.getElementById(id).contentWindow.previewMessage({t:"turn.cancel"}))');
        const t=await read('model.contentWindow.previewClock.time');
        await until('model.contentWindow.previewClock.time>'+(t+520));
        fs.writeFileSync(path.join(out,id+'-pair-'+style+'.png'),(await wc.capturePage()).toPNG());
      }
      console.log(id,'beside the reference in all four styles');
    }
    await read('document.getElementById("versus").click()');
    assert.equal(await read('!!document.getElementById("reference")'),false);
  }
  assert.deepEqual(errors,[]);
}
check().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
