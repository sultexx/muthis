// A local, silent desktop performance. No microphone, screen capture, or provider.
const {app,Tray,Menu,nativeImage,globalShortcut}=require('electron');
const {overlay,localOnly}=require('../desktop/window.cjs');
const {Session}=require('../desktop/session.cjs');
const fs=require('node:fs'),path=require('node:path');
const results=fs.readFileSync(path.join(__dirname,'../../examples/results/results.jsonl'),'utf8')
  .trim().split(/\r?\n/).map(row=>JSON.parse(row)).filter(m=>m.t==='result');
const walk=fs.readFileSync(path.join(__dirname,'../../examples/walk/walk.jsonl'),'utf8')
  .trim().split(/\r?\n/).map(row=>JSON.parse(row));
let tray;
async function demo(){
  await app.whenReady();localOnly();
  const check=process.argv.includes('--check');
  const errors=[],seen=[],receipts=new Set();
  let saved;
  if(check)app.on('web-contents-created',(_,wc)=>wc.on('console-message',e=>{
    if(e.level==='error')errors.push(e.message);
  }));
  const display=await overlay((_,fields)=>{if(check&&fields)seen.push(fields);},(type,m)=>{
    if(type==='build.state'&&m.state==='ready')saved=m.part;
    if(type==='visible')receipts.add(m.about);
  });
  const s=new Session(()=>{},display.draw);
  let seq=0,turn=0,timer;
  const show=(t,m={})=>s.read(JSON.stringify({...m,t,v:1,turn,seq:++seq}));
  const mood=value=>show('body',{mood:value});
  const engine=()=>show('scene.open',{scene:'engine',set:{style:'real',speed:.6}});
  const servo=()=>show('scene.open',{scene:'part',set:{id:'servo',style:'real',speed:.65}});
  const compare=()=>{
    show('result.close',{all:true});
    for(const m of results.slice(0,2))show('result',m);
  };
  const picture=()=>show('result',results.find(m=>m.kind==='image'));
  const steps=[],chapters=new Map();
  const add=(ms,fn)=>steps.push([ms,fn]);
  function chapter(n,name){
    chapters.set(name,steps.length);
    const rows=walk.filter(m=>m.turn===n);
    const length=Math.max(0,...rows.filter(m=>m.t==='say').map(m=>m.at_ms+m.dur_ms));
    for(const m of rows){
      let ms=0;
      if(m.t==='heard')ms=550;
      if(m.t==='state'&&m.value==='thinking')ms=800;
      if(m.t==='tool')ms=m.state==='started'?980:700;
      if(m.t==='result')ms=600;
      if(m.t==='result.more')ms=1100;
      if(m.t==='build.line')ms=500;
      if(m.t==='build.end')ms=2400;
      if(m.t==='feel')ms=1250;
      if(m.t==='guide')ms=4300;
      if(m.value==='idle'&&length)add(length,()=>{});
      if(m.value==='idle')ms=n===2||n===6?3800:1300;
      add(ms,()=>{
        if(m.t==='turn.start'){
          turn++;show('turn.start');show('result.close',{all:true});show('scene.close');mood('natural');
          if(n===1)display.draw({t:'sampleCircuit',on:true});
        }else show(m.t,m);
      });
    }
  }
  chapter(1,'العقد الثلاث');chapter(2,'تتبّع الكود');chapter(3,'الكتابة');
  chapter(6,'صفحة الملف');chapter(4,'دليل مطحس');
  chapters.set('الحركات',steps.length);
  const state=(value,level)=>show('state',{value,level});
  function gesture(label,ms,action){
    add(ms,()=>{
      turn++;show('turn.start');show('result.close',{all:true});
      show('heard',{text:label});action();
    });
  }
  gesture('يسمعك',300,()=>state('listening',.15));
  for(const v of [.9,.3,.64,.1,.7,.2])add(220,()=>state('listening',v));
  gesture('يفكّر',5100,()=>state('thinking'));
  gesture('ينتظر الأداة',4300,()=>show('tool',{id:1,name:'run_code',state:'started',detail:'Docker'}));
  gesture('ينتظر ردّك',2000,()=>{show('say',{id:0,at_ms:0,dur_ms:2000,text:'ينتظر ردّك · أكمّل؟'});state('idle');});
  for(const [value,label] of [['proud','فرحان بالنتيجة'],['sorry','يعتذر'],['puzzled','محتار'],['greet','يسلّم']])
    gesture(label,1750,()=>show('feel',{value}));
  gesture('تقاطع كلامه',660,()=>state('speaking'));
  add(1100,()=>show('turn.cancel'));
  // Skip only the quiet wait in the rehearsal. Show the normal breath
  // and sleep transitions, then wake with the next turn.
  gesture('يرتاح ويلتفت',2300,()=>display.draw({t:'sampleRest',elapsed:10800}));
  gesture('ينام بعد دقيقة هدوء',2300,()=>display.draw({t:'sampleRest',elapsed:59400}));
  chapter(5,'بناء الطائرة');
  add(2500,()=>show('scene.set',{scene:'part',set:{explode:1}}));
  add(3100,()=>show('scene.set',{scene:'part',set:{style:'xray'}}));
  add(0,()=>{
    if(!check)return;
    try{
      const assert=require('node:assert/strict');
      assert.ok(saved&&seen.some(m=>m.state.id===saved&&m.state.explode===1&&m.state.style==='xray'));
      for(const t of ['mark','say','result.step','result.more','guide','build.line'])assert.ok(receipts.has(t),t);
      assert.deepEqual(errors,[]);
      console.log('Desktop demo passed');app.quit();
    }catch(e){console.error(e);app.exit(1);}
  });
  function step(i=0){
    clearTimeout(timer);
    while(i<steps.length){
      const [delay,action]=steps[i++];action();
      if(delay){timer=setTimeout(()=>step(i),delay);break;}
    }
  }
  const pixels=Buffer.alloc(32*32*4);
  for(let i=0;i<1024;i++){
    const x=i%32-16,y=(i>>5)-17;
    if(x*x+y*y<154||y<0&&Math.abs(x)<(y+17)*.72)
      pixels.writeUInt32LE(Math.abs(Math.abs(x)-4)<2&&Math.abs(y)<3?0xffffffff:0xfff2380a,4*i);
  }
  tray=new Tray(nativeImage.createFromBitmap(pixels,{width:32,height:32}));
  tray.setToolTip('تجربة مطحس المحلية');
  const cut=()=>{clearTimeout(timer);show('turn.cancel');};
  if(!check)globalShortcut.register('F9',cut);
  const options=[['إعادة العرض',()=>step()],...Array.from(chapters,([label,i])=>[label,()=>step(i)]),
    ['إيقاف العرض',cut],['المحرك',engine],['السيرفو',servo],['مقارنة التشغيلين',compare],['الصورة',picture],
    ['هادئ',()=>mood('quiet')],['طبيعي',()=>mood('natural')],['مرح',()=>mood('playful')],['خروج',()=>app.quit()]];
  tray.setContextMenu(Menu.buildFromTemplate(options.map(([label,action])=>({label,click:()=>{clearTimeout(timer);action();}}))));
  app.once('before-quit',()=>{clearTimeout(timer);tray.destroy();});
  if(!check)app.once('will-quit',()=>globalShortcut.unregister('F9'));
  step();
}
demo().catch(e=>{console.error(e);app.exit(1);});
