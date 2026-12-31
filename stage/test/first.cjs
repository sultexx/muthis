const {app,screen}=require('electron');
const fs=require('node:fs'), path=require('node:path');
const {setTimeout:wait}=require('node:timers/promises');
const {stats,sample,memory}=require('./stats.cjs');
process.argv.push('--first');
const {overlay,localOnly}=require('../desktop/window.cjs');
const {Session}=require('../desktop/session.cjs');
const out=path.join(__dirname,'out');
const rows=[],errors=[];
const quick=process.argv.includes('--engine');
const pathOut=path.join(out,quick?'first-engine.json':process.argv.includes('--baseline')?'before.json':'first.json');
const models=['engine','gears','circuit','rc','cpu','servo','drone','dc_motor'];
const info={rows,errors};
const save=()=>fs.writeFileSync(pathOut,JSON.stringify(info));
app.on('web-contents-created',(_,wc)=>wc.on('console-message',e=>{
  if(e.level==='error'){errors.push(e.message);console.error(e.message);}
}));
async function test(){
  await app.whenReady();localOnly();
  fs.mkdirSync(out,{recursive:true});
  const {size,scaleFactor,displayFrequency}=screen.getPrimaryDisplay();
  let seq=0,row,span,turn=1;
  const display=await overlay(()=>{},(type,d)=>{
    if(!row||d.ref!==row.seq)return;
    if(type==='samples')row[d.layer]=sample(d);
    if(type==='visible')row.changed=Math.round(d.value*10)/10;
  });
  const link=new Session(()=>{},m=>display.draw({...m,span}));
  const send=(t,data)=>link.read(JSON.stringify({v:1,turn,t,seq:++seq,...data}));
  Object.assign(info,{size,scaleFactor,displayFrequency});
  await wait(15000);
  info.rest=memory(app);
  console.log('Screen, rest',size,scaleFactor,displayFrequency,info.rest);
  send('turn.start');
  send('state',{value:'thinking'});
  for(const id of quick?['engine']:models){
    const scene=models.indexOf(id)<5?id:'part';
    const library=scene==='part',machine=library||['engine','gears'].includes(id);
    const open={style:library?'real':'ink',...(library?{id}:{}),...(machine?{speed:.6}:{})};
    const apart=machine?[['apart',{explode:1,speed:0},1450],['together',{explode:0,speed:.6},1350]]:[];
    const actions=[['open',open,860],...(library?apart:[]),...((library?['ink','xray','plan','real']:['real','xray','plan','ink']).map(s=>[s,{style:s},2250])),
      ...(!library?apart:[]),
      ...(library?[['cut',{explode:0,cut:true},1200]]:[]),['close',{},260]];
    if(machine&&!library)actions.splice(2,0,...actions.splice(-3,2));
    for(const pass of quick?['cold']:['cold','warm']) for(const [action,set,duration] of quick?actions.slice(0,4):actions){
      const closing=action==='close';
      row={seq:seq+1,id,pass,action};rows.push(row);
      span=duration;
      send(closing?'scene.close':action==='open'?'scene.open':'scene.set',{scene,set});
      if(closing&&!display.surface?.view)row.changed=0; // baseline destroys the view synchronously
      const end=performance.now()+span+8000;
      while(!(row.pen&&(row.model||closing&&!display.surface?.view)&&row.changed!=null)){
        if(performance.now()>end)throw Error('No sample '+JSON.stringify([id,action,row.changed,!!row.pen,!!row.model]));
        await wait(20);
      }
      if(action==='open'&&!info.gpu)info.gpu=await display.scene.wc.executeJavaScript("(()=>{const g=gl.getContext('webgl2');return g.getParameter(g.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL)})()");
      console.log(pass,id,action,row.changed,row.model?.max,row.pen.max,row.model?.programs,row.model?.bytes);
      save();
    }
  }
  info.summary={};
  for(const pass of quick?['cold']:['cold','warm']){
    const list=rows.filter(r=>r.pass===pass);
    info.summary[pass]={open:stats(list.filter(r=>r.action==='open').map(r=>r.changed)),
      model:stats(list.flatMap(r=>r.model?.gaps??[])),pen:stats(list.flatMap(r=>r.pen.gaps)),
      maxBatch:Math.max(...list.map(r=>r.model?.maxBatch??0))};
  }
  console.table(rows.map(r=>({pass:r.pass,id:r.id,action:r.action,changed:r.changed,
    model:r.model?.first,gap:r.model?.max,late:r.model?.late,pen:r.pen.first,penGap:r.pen.max,
    penLate:r.pen.late,programs:r.model?.programs,bytes:r.model?.bytes})));
  console.log(info.summary);
  if(errors.length)throw Error('Renderer errors');
}
test().then(()=>{save();app.exit(0);},e=>{console.error(e);save();app.exit(1);});
