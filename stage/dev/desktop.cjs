// A local, silent desktop performance. No microphone, screen capture, or provider.
const {app,Tray,Menu,nativeImage}=require('electron');
const {overlay,localOnly}=require('../desktop/window.cjs');
const {Session}=require('../desktop/session.cjs');
const fs=require('node:fs'),path=require('node:path');
const results=fs.readFileSync(path.join(__dirname,'../../examples/results/results.jsonl'),'utf8')
  .trim().split(/\r?\n/).map(row=>JSON.parse(row)).filter(m=>m.t==='result');
let tray;
async function demo(){
  await app.whenReady();localOnly();
  const check=process.argv.includes('--check');
  const errors=[],seen=[],moods=new Set();
  if(check)app.on('web-contents-created',(_,wc)=>wc.on('console-message',e=>{
    if(e.level==='error')errors.push(e.message);
  }));
  const display=await overlay((_,fields)=>{if(check&&fields)seen.push(fields);});
  const s=new Session(()=>{},display.draw);
  let seq=0,turn=0,timer;
  const show=(t,m={})=>s.read(JSON.stringify({...m,t,v:1,turn,seq:++seq}));
  const mood=value=>{moods.add(value);show('body',{mood:value});};
  const engine=()=>show('scene.open',{scene:'engine',set:{style:'real',speed:.6}});
  const servo=()=>show('scene.open',{scene:'part',set:{id:'servo',style:'real',speed:.65}});
  const compare=()=>{
    show('result.close',{all:true});
    for(const m of results.slice(0,2))show('result',m);
  };
  const picture=()=>show('result',results.find(m=>m.kind==='image'));
  const steps=[
    [6500,()=>{turn++;show('turn.start');show('result.close',{all:true});mood('natural');engine();}],
    [3900,()=>show('scene.set',{scene:'engine',set:{explode:1,speed:0}})],
    [4200,()=>show('scene.set',{scene:'engine',set:{explode:0,style:'xray',speed:.35}})],
    [3800,()=>{servo();mood('quiet');show('body',{to:'bottom'});}],
    [6500,compare],
    [4000,()=>{show('scene.close');picture();mood('playful');show('body',{to:'right'});}],
    [0,()=>{show('body',{to:'home'});show('state',{value:'idle'});}]
  ];
  function step(i=0){
    clearTimeout(timer);
    const [delay,action]=steps[i];action();
    if(delay)timer=setTimeout(()=>step(i+1),delay);
  }
  const pixels=Buffer.alloc(32*32*4);
  for(let i=0;i<1024;i++){
    const x=i%32-16,y=(i>>5)-17;
    if(x*x+y*y<154||y<0&&Math.abs(x)<(y+17)*.72)
      pixels.writeUInt32LE(Math.abs(Math.abs(x)-4)<2&&Math.abs(y)<3?0xffffffff:0xfff2380a,4*i);
  }
  tray=new Tray(nativeImage.createFromBitmap(pixels,{width:32,height:32}));
  tray.setToolTip('تجربة مطحس المحلية');
  const options=[['إعادة العرض',()=>step()],['المحرك',engine],['السيرفو',servo],['مقارنة التشغيلين',compare],['الصورة',picture],
    ['هادئ',()=>mood('quiet')],['طبيعي',()=>mood('natural')],['مرح',()=>mood('playful')],['خروج',()=>app.quit()]];
  tray.setContextMenu(Menu.buildFromTemplate(options.map(([label,action])=>({label,click:()=>{clearTimeout(timer);action();}}))));
  app.once('before-quit',()=>{clearTimeout(timer);tray.destroy();});
  if(check)setTimeout(async()=>{
    try{
      const assert=require('node:assert/strict');
      assert.ok(seen.some(m=>m.scene==='engine'&&m.state.explode===1));
      assert.ok(seen.some(m=>m.scene==='part'&&m.state.id==='servo'));
      assert.equal(moods.size,3);
      assert.equal(await display.surface.wc.executeJavaScript("papers.querySelectorAll('.row.changed').length"),2);
      assert.ok(await display.surface.wc.executeJavaScript("papers.querySelector('img')?.naturalWidth>0"));
      assert.deepEqual(errors,[]);
      console.log('Desktop demo passed');
      app.quit();
    }catch(e){console.error(e);app.exit(1);}
  },35000);
  step();
}
demo().catch(e=>{console.error(e);app.exit(1);});
