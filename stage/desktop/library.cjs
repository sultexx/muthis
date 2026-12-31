// Assemblies persist on disk. Loading a name reads data only, never a script.
// The in-memory cache just avoids repeated disk reads on quick switches.
const {readdir,readFile,lstat}=require('node:fs/promises');
const path=require('node:path');
const key=s=>s.normalize('NFKC').toLowerCase().replace(/[\u064b-\u065f\s_-]/g,'');
function library(root) {
  let pending,index;
  async function files(id) {
    const dir=path.join(root,id),json=path.join(dir,'part.json'),glb=path.join(dir,id+'.glb');
    const [config,mesh]=await Promise.all([lstat(json),lstat(glb)]);
    if(!config.isFile()||!mesh.isFile()||mesh.size<20||mesh.size>3000000||config.size>100000)throw Error('invalid model files');
    return {json,glb,config,mesh};
  }
  const recent=new Map();
  async function enumerate(){
    const dirs=(await readdir(root,{withFileTypes:true})).filter(f=>f.isDirectory()&&/^[a-z][a-z0-9_]{0,39}$/.test(f.name));
    const rows=await Promise.all(dirs.map(async ({name:id})=>{
      try {
        const {json}=await files(id);
        const m=JSON.parse(await readFile(json,'utf8'));
        if(m.id!==id||!Array.isArray(m.aliases)||![m.ar,m.short||m.ar,...m.aliases].every(v=>typeof v==='string'&&v.trim()))return;
        return {id,name:m.short||m.ar,aliases:[m.ar,...m.aliases]};
      } catch {
        // A source folder may still be in progress. The full build check reports it.
      }
    }));
    return rows.filter(Boolean).sort((a,b)=>a.name.localeCompare(b.name,'ar'));
  }
  function list(){
    return pending??=enumerate().then(rows=>index=rows).finally(()=>pending=null);
  }
  function find(rows,name) {
    const exact=rows.find(r=>r.id===name);
    return exact?[exact]:rows.filter(r=>[r.id,r.name,...r.aliases].some(s=>key(s)===key(name)));
  }
  async function asset(name){
    if(typeof name!=='string'||!name.trim()||name.length>80)throw Error('invalid model name');
    let matches=index?find(index,name):[];
    if(!matches.length)matches=find(await list(),name);
    if(matches.length!==1)throw Error('unknown or ambiguous model');
    const {id}=matches[0];
    const {json,glb,config,mesh}=await files(id);
    const version=[config.mtimeMs,config.size,mesh.mtimeMs,mesh.size].join('/');
    if(recent.get(id)?.version===version)return recent.get(id).result;
    const [raw,bytes]=await Promise.all([readFile(json,'utf8'),readFile(glb)]);
    const meta=JSON.parse(raw);
    if(meta.id!==id||bytes.length!==mesh.size||bytes.toString('ascii',0,4)!=='glTF')throw Error('invalid model');
    const result={meta,bytes};
    if(recent.size>=3)recent.delete(recent.keys().next().value);
    recent.set(id,{version,result});
    return result;
  }
  return {list,asset};
}
module.exports={library};
