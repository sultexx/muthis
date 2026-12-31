// This exercises the live desktop renderer and its message boundary.
const {app,nativeImage}=require('electron');
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const {setTimeout:wait}=require('node:timers/promises');
const {overlay,localOnly}=require('../desktop/window.cjs');
const {Session}=require('../desktop/session.cjs');
const parts=path.resolve(__dirname,'../parts'), out=path.resolve(__dirname,'out');
const errors=[];
app.on('window-all-closed',()=>{});
app.on('web-contents-created',(_,wc)=>wc.on('console-message',e=>{
  if (e.level==='error') {errors.push(e.message);console.log(e.message,e.sourceId,e.lineNumber);}
}));
async function until(fn) {
  for(let i=0;i<200;i++){if(await fn())return;await wait(40);}
  throw Error('timeout '+fn);
}
// Compose only captures of the protected synthetic model, never the desktop.
function sheet(pictures,file) {
  const {width:w,height:h}=pictures[0].getSize();
  const pixels=Buffer.alloc(w*2*h*4*4);
  for(const [i,image] of pictures.entries()) {
    const data=image.toBitmap();
    assert.equal(data.length,w*h*4);
    for(let y=0;y<h;y++) data.copy(pixels,((Math.floor(i/2)*h+y)*2+i%2)*4*w,y*4*w,(y+1)*4*w);
  }
  fs.writeFileSync(file,nativeImage.createFromBitmap(pixels,{width:w*2,height:h*4}).toPNG());
}
async function test(){
  await app.whenReady();localOnly();
  const messages=[];
  const display=await overlay((...args)=>peer.report(...args));
  const peer=new Session(raw=>messages.push(JSON.parse(raw)),display.draw);
  peer.start();
  assert.equal(messages[0].scenes.filter(s=>s.name==='part').length,1);
  let seq=0;
  const send=(t,set)=>peer.read(JSON.stringify({v:1,t,turn:1,seq:++seq,scene:'part',set}));
  send('turn.start');
  const recent=()=>messages.at(-1);
  fs.mkdirSync(out,{recursive:true});
  const ids=fs.readdirSync(parts,{withFileTypes:true}).filter(e=>e.isDirectory()).map(e=>e.name);
  const selected=process.argv.slice(2).filter(id=>ids.includes(id));
  const sheets=[],late=[];
  for (const id of selected.length?selected:ids) {
    const meta=JSON.parse(fs.readFileSync(path.join(parts,id,'part.json')));
    const bytes=fs.statSync(path.join(parts,id,id+'.glb')).size;
    assert.ok(bytes<3000000);
    assert.equal(meta.id,id);
    assert.ok(meta.license && meta.author && meta.facts.every(f=>f.page && f.url.startsWith('https://')));
    const start=performance.now();
    send('scene.open',{id,style:'real'});
    const item=display.scene;
    await item.ready;
    await until(()=>recent().state?.id===id);
    const ms=performance.now()-start;
    const run=js=>item.wc.executeJavaScript(js);
    const snapshotOfObject=async()=>item.wc.capturePage(await run(
      '(()=>{const {x,y,width,height}=object.getBoundingClientRect();return {x:Math.round(x),y:Math.round(y),width:Math.floor(width),height:Math.floor(height)}})()'));
    const stats=await run('import("muthis://stage/desktop/scene.mjs").then(mod=>mod.partMetrics())');
    console.log(id,bytes,'bytes',stats.triangles,'triangles',stats.ms,'ms asset to first draw,',Math.round(ms),'ms incl. delivery');
    console.log('receive, parse, construct, draw (ms)',stats.phases);
    assert.ok(stats.triangles>0 && stats.triangles<150000);
    assert.deepEqual(stats.names.sort(),meta.parts.map(p=>p.id).sort());
    for(const p of meta.parts) {
      assert.ok(p.note && p.material && p.offset.length===3 && Number.isFinite(p.ratio));
      assert.ok(recent().facts.some(f=>f.startsWith(p.id+' ') && f.includes(p.ar)),p.id);
    }
    assert.ok(recent().facts.join('\n').length<=2000 && recent().facts.every(f=>f.length<=160));
    assert.equal(recent().facts.length<=20,true);
    await wait(500);
    const change=async set=>{
      const before=messages.length;
      send('scene.set',set);
      await until(()=>messages.length>before);
      for (const [k,v] of Object.entries(set)) assert.deepEqual(recent().state[k],v,k);
    };
    const click=async (act,key,value)=>{
      await run('document.querySelector("[data-act='+act+']").click()');
      if(key) await until(()=>JSON.stringify(recent().state?.[key])===JSON.stringify(value));
    };
    if(id==='dc_motor') {
      await change({sel:'armature',iso:['armature']});
      await change({iso:[],look:{cover:'xray'}});
      await change({look:{},cut:true,speed:1});
      await wait(500);
      const angles=()=>run('import("muthis://stage/desktop/scene.mjs").then(mod=>mod.partMetrics().angles)');
      const a=await angles();await wait(420);const b=await angles();
      const delta=k=>b[k]-a[k];
      assert.ok(Math.abs(delta('shaft'))>.1);
      assert.ok(Math.abs(delta('shaft')/delta('output')-4.995)<1e-5 && delta('idler')*delta('output')<0);
      await change({speed:.25,cam:'side'});
      await change({speed:0,explode:1});
      send('undo');
      await until(()=>recent().state?.speed===.25);
      await change({cam:'auto',speed:0,cut:false});
      await run('document.querySelector("[data-act=cut]").click()');
      await until(()=>recent().state?.cut);
      await run('document.querySelector("[data-act=undo]").click()');
      await until(()=>recent().state?.cut===false);
      await change({cut:true,speed:.25});
      await wait(1250);
      fs.writeFileSync(path.join(out,id+'-cut.png'),(await snapshotOfObject()).toPNG());
      assert.equal(await run('import("muthis://stage/desktop/scene.mjs").then(mod=>mod.partMetrics().visible)'),meta.parts.length-meta.section.length);
      assert.ok(await run('document.querySelector(".flow").innerText.startsWith("+")'));
      await click('choose');
      await click('idler','sel','idler');
      assert.ok(await run('document.querySelector(".explain").innerText.includes("٢٧")'));
      await click('iso','iso',['idler']);
      await click('iso','iso',[]);
      await click('look','look',{idler:'xray'});
      await click('look','look',{});
      await click('cut','cut',false);
      await click('explode','explode',1);
      await wait(1350);
      await click('explode','explode',0);
      await click('run','speed',1);
      await click('slow','speed',.25);
      await click('side','cam','side');
      await click('undo','cam','auto');
      await click('run','speed',0);
      await click('style','style','xray');
    }
    if (meta.demo) {
      const first=meta.parts.find(p=>!meta.section.includes(p.id)).id;
      await click('choose');
      await click(first,'sel',first);
      await click('iso','iso',[first]);
      await click('iso','iso',[]);
      await click('look','look',{[first]:'xray'});
      await click('look','look',{});
      await click('cut','cut',true);
      await click('run','speed',1);
      await click('slow','speed',.25);
      await click('side','cam','side');
      await click('undo','cam','auto');
      await change({sel:null,speed:1});
      await wait(950);
      fs.writeFileSync(path.join(out,id+'-cut.png'),(await snapshotOfObject()).toPNG());
      await click('explode','explode',1);
      await click('explode','explode',0);
    }
    const pictures=[];
    for (const style of ['real','ink','plan','xray']) {
      for (const explode of [0,1]) {
        await change({style,speed:0,sel:null,cut:false,look:{},iso:[],cam:'auto',explode});
        // Resolve all transitions, including drawing every ink stroke.
        display.draw({t:'turn.cancel',turn:1});
        await wait(600);
        const image=(await snapshotOfObject()).resize({width:600});
        pictures.push(image);
        const snapshot=await run('import("muthis://stage/desktop/scene.mjs").then(mod=>mod.partMetrics())');
        assert.equal(snapshot.visible,meta.parts.length,style+' visible groups');
        if(style==='plan' && meta.projection) {
          const expected=explode?meta.views.apart:meta.views.front;
          assert.ok(expected.every((v,i)=>Math.abs(snapshot.view[i]-v)<.001),id+' plan '+snapshot.view);
        }
      }
    }
    sheet(pictures,path.join(out,id+'-sheet.png'));
    sheets.push(pictures.map(img=>img.resize({width:400})));
    console.log(id,'panel controls, messages and contact sheet passed');
    peer.read(JSON.stringify({v:1,t:'scene.open',turn:1,seq:++seq,scene:'circuit',set:{style:'ink'}}));
    await until(()=>recent().scene==='circuit' && recent().t==='scene.state');
    await wait(1600);
    const again=performance.now();
    send('scene.open',{id,style:'real',cut:true});
    await until(()=>recent().state?.id===id && recent().state.cut);
    const switched=Math.round(performance.now()-again);
    const next=await display.scene.wc.executeJavaScript('import("muthis://stage/desktop/scene.mjs").then(mod=>mod.partMetrics())');
    console.log(id,'after circuit',switched,'ms',next.phases);
    if(Math.max(switched,stats.ms,ms)>=1000)late.push([id,ms,switched]);
    send('scene.close');
  }
  if(!selected.length){
    const {width:w,height:h}=sheets[0][0].getSize();
    const row=8*w*4;
    const pixels=Buffer.alloc(row*sheets.length*h);
    for(const [y,images] of sheets.entries()) for(const [x,img] of images.entries()){
      const data=img.toBitmap();
      for(let j=0;j<h;j++)data.copy(pixels,row*(y*h+j)+4*x*w,j*w*4,(j+1)*w*4);
    }
    const library=nativeImage.createFromBitmap(pixels,{width:w*8,height:h*sheets.length});
    fs.writeFileSync(path.join(out,'library.png'),library.toPNG());
    fs.writeFileSync(path.join(out,'library-preview.png'),library.resize({width:1504}).toPNG());
  }
  assert.deepEqual(late,[],'first request or switch over one second '+JSON.stringify(late));
  assert.deepEqual(errors,[]);
}
test().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
