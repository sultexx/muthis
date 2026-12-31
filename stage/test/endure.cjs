// Test instrumentation lives in the same Electron main process used in real sessions.
const {app,ipcMain}=require('electron');
const fs=require('node:fs'),path=require('node:path');
const {memory,stats}=require('./stats.cjs');
const out=path.join(__dirname,'out','endure-electron.json');
const draws={model:[],pen:[]},stalls=[],errors=[],memorySamples=[];
const short=process.argv.includes('--smoke');
const minute=short?2000:60000;
let resumed,crash,recovery,sceneFrames=0,active=true;
function save(){
  const frames=Object.fromEntries(Object.entries(draws).map(([key,list])=>[key,stats(list)]));
  const result={frames,stalls,errors,memorySamples,sceneFrames,recovery,short};
  fs.writeFileSync(out,JSON.stringify(result,null,2));
}
app.on('web-contents-created',(_,wc)=>wc.on('console-message',e=>{
  if(e.level==='error')errors.push(e.message.slice(0,120));
}));
ipcMain.on('panel-action',(event,type,data)=>{
  if(!active)return;
  if(type==='ticks')draws[data.layer].push(...data.gaps);
  if(type==='stall')stalls.push(data);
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
app.on('before-quit',save);
require('../desktop/main.cjs');
