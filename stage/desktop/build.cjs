const path=require('node:path');
const {mkdir,rename,writeFile}=require('node:fs/promises');
const {randomUUID}=require('node:crypto');
const {Worker}=require('node:worker_threads');
const {library}=require('./library.cjs');

function collection(root){
  const shelf=library(root);
  const list=()=>shelf.list().catch(e=>{if(e.code==='ENOENT')return [];throw e;});
  async function store(asset,png,live){
    const {meta,recipe,lines,bytes}=asset;
    if(!/^model_[a-f0-9]{32}$/.test(meta.id))throw Error('invalid model id');
    const folder=path.join(root,'.'+meta.id);
    await mkdir(folder,{recursive:true,mode:0o700});
    const save=(name,data)=>writeFile(path.join(folder,name),data,{flag:'wx',mode:0o600});
    await Promise.all([save('recipe.jsonl',recipe),save('part.json',JSON.stringify(meta)),save('preview.png',png),
      save(meta.id+'.glb',bytes),save(meta.id+'.lines',lines)]);
    if(!live())return;
    await rename(folder,path.join(root,meta.id));
    return {id:meta.id,name:meta.ar,aliases:meta.aliases};
  }
  return {list,store,asset:shelf.asset};
}

// Only the worker parses shapes. A cut invalidates every queued callback,
// including the final bitmap and disk write.
function builds(shelf,send,events,open){
  let running,standby,dispose;
  // Parse three.js before the first line, then let a spare expire during
  // long calm. Only one worker ever sees data from a particular build.
  function warm(){
    if(standby)return;
    const key='model_'+randomUUID().replaceAll('-','');
    const worker=new Worker(path.join(__dirname,'../parts/recipe.mjs'),{
      workerData:{recipe:key},resourceLimits:{maxOldGenerationSizeMb:160,stackSizeMb:4}});
    standby={worker,key};
    worker.once('error',()=>{if(standby?.worker===worker)standby=null;});
    clearTimeout(dispose);
    dispose=setTimeout(()=>{standby?.worker.terminate();standby=null;},45000);
  }
  warm();
  const alive=b=>running===b;
  function report(b,state,extra={}){
    events('build.state',{id:b.id,parts:b.count,state,...extra});
  }
  function end(state,problem){
    const b=running;if(!b)return;
    running=null;clearTimeout(b.timer);b.worker.terminate();
    send({t:'assembly.close',problem});
    report(b,state,problem?{problem}:{});
  }
  function timeout(b,ms){
    clearTimeout(b.timer);
    b.timer=setTimeout(()=>{if(alive(b))end('failed','build time limit');},ms);
  }
  function start(m){
    end('cut');
    warm();
    const {worker,key}=standby;standby=null;
    const b=running={worker,key,id:m.id,count:0,requests:0};
    timeout(b,120000);
    worker.on('error',()=>{if(alive(b))end('failed','geometry worker failed');});
    worker.on('exit',code=>{if(alive(b)&&code)end('failed','geometry budget');});
    worker.on('message',row=>{
      if(!alive(b))return;
      if(row.failed)return end('failed',row.problem);
      if(row.asset){
        b.asset=row.asset;
        send({t:'assembly.picture',key});
        return;
      }
      b.count=row.count;
      if(row.count&&!standby)warm();
      report(b,'building',row.problem?{problem:row.problem}:{});
      send({t:'assembly.part',...row});
    });
    report(b,'building');
    send({t:'assembly.open',title:m.title,eta:m.eta_ms,key,turn:m.turn});
  }
  async function picture({key,png}){
    const b=running;
    if(!b||key!==b.key||!b.asset||b.saving)return;
    b.saving=true;
    try{
      if(!(png instanceof Uint8Array)||png.length>300000||png[0]!==137)throw Error('preview');
      const item=await shelf.store(b.asset,png,()=>alive(b));
      if(!alive(b))return;
      clearTimeout(b.timer);b.worker.terminate();running=null;
      events('saved',item);
      report(b,'ready',{part:item.id});
      open(item.id);
    }catch{if(alive(b))end('failed','could not save private model');}
  }
  function receive(m){
    if(m.t==='state'&&m.value==='thinking')warm();
    if(['turn.start','turn.cancel','offline','scene.close','scene.open'].includes(m.t))end('cut');
    if(m.t==='build.start'){start(m);return true;}
    if(m.t!=='build.line'&&m.t!=='build.end')return false;
    const b=running;
    if(!b||m.id!==b.id||b.ending)return true;
    if(m.t==='build.line'){
      if(++b.requests>100)report(b,'building',{problem:'line limit'});
      else b.worker.postMessage({line:m.line,seq:m.seq,received:m.received});
    }else if(m.state!=='ready')end(m.state);
    else{b.ending=true;timeout(b,8000);b.worker.postMessage({end:true});}
    return true;
  }
  return {receive,picture,stop:()=>end('cut'),dispose(){
    end('cut');clearTimeout(dispose);standby?.worker.terminate();standby=null;
  }};
}
module.exports={collection,builds};
