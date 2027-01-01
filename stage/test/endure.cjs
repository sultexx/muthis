// Test instrumentation lives in the same Electron main process used in real sessions.
const {app,ipcMain}=require('electron');
const fs=require('node:fs'),path=require('node:path');
const {memory,stats}=require('./stats.cjs');
const out=path.join(__dirname,'out','endure-electron.json');
const draws={model:[],pen:[]},stalls=[],errors=[],memorySamples=[];
const short=process.argv.includes('--smoke');
let rest;
if(!short)setTimeout(()=>{
  const processes=app.getAppMetrics();
  rest={...memory(app),breakdown:processes.map(p=>[p.type,Math.round(p.memory.workingSetSize/102.4)/10])};
},11000);
const host=[],tasks=[],timings={'scene.open':[],'scene.set':[],'turn.cancel':[]};
let previousBeat=performance.now();
const beat=setInterval(()=>{
  const now=performance.now();
  if(active&&now-previousBeat>80)host.push([Date.now(),Math.round(now-previousBeat)]);
  previousBeat=now;
},25);
const minute=short?2000:60000;
let resumed,crash,recovery,sceneFrames=0,active=true;
function save(final=false){
  // Sorting a growing half hour of frames on the main thread every minute
  // blocks the very clock being measured. Keep counts until the run ends.
  const frames=Object.fromEntries(Object.entries(draws).map(([key,list])=>[key,final?stats(list):{n:list.length}]));
  const visible=Object.fromEntries(Object.entries(timings).map(([key,list])=>[key,stats(list)]));
  const result={frames,visible,stalls,errors,memorySamples,sceneFrames,recovery,short,host,tasks,rest};
  fs.writeFileSync(out,JSON.stringify(result,null,2));
}
app.on('web-contents-created',(_,wc)=>wc.on('console-message',e=>{
  if(e.level==='error')errors.push(e.message.slice(0,120));
}));
ipcMain.on('panel-action',(event,type,data)=>{
  if(!active)return;
  if(type==='ticks')draws[data.layer].push(...data.gaps);
  if(type==='stall')stalls.push(data);
  if(type==='longTask')tasks.push(data);
  if(type==='visible'&&Object.hasOwn(timings,data.about))timings[data.about].push(data.value);
  // Kill a displayed scene, after its acknowledgement reached the main process.
  if(!crash&&type==='visible'&&data.layer==='model'&&data.about==='scene.set'&&resumed&&performance.now()-resumed>Math.max(minute*.4,4000)){
    crash=performance.now();
    event.sender.forcefullyCrashRenderer();
  }
});
ipcMain.on('scene-state',(event,turn,m)=>{
  sceneFrames++;
  if(crash&&!recovery)recovery={ms:performance.now()-crash,scene:m.scene};
});
// The fake core advances the clock only while it holds the machine.
// Acknowledge the minute-15 reading before it releases the first lease.
const request=path.join(__dirname,'out','endure.clock');
const ack=path.join(__dirname,'out','endure.ack');
let previous='';
fs.watchFile(request,{interval:80},()=>{
  let message;
  try{message=fs.readFileSync(request,'ascii');}catch{return;}
  if(!message||message===previous)return;
  previous=message;
  if(message==='resume'){
    active=true;
    resumed=performance.now();
  }else{
    const n=Number(message);
    if(n!==memorySamples.length+1)throw Error('Unexpected sample index');
    memorySamples.push({minute:n,...memory(app)});
    if(n===15)active=false;
    save();
  }
  fs.writeFileSync(ack,message);
  if(message==='30'){fs.unwatchFile(request);app.quit();}
});
app.on('before-quit',()=>{clearInterval(beat);save(true);});
require('../desktop/main.cjs');
