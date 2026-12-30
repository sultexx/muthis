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
  assert.deepEqual(errors,[]);
}
check().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
