// Build the strokes and the blueprint once. Store just indices for the rim:
// positions and normals already belong to the solid in the GLB.
import * as T from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { readFileSync,writeFileSync,readdirSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { gzipSync } from 'node:zlib';
import { parentPort,workerData } from 'node:worker_threads';
globalThis.matchMedia??=()=>({matches:false});
const {sketch,creases}=await import('../sketch.js');

function rim(g) {
  const pos=g.attributes.position, at=i=>g.index?g.index.getX(i):i;
  const N=g.index?.count??pos.count, idx=[];
  const a=new T.Vector3(), b=a.clone(), c=a.clone(), u=a.clone(), v=a.clone();
  if(!g.boundingSphere)g.computeBoundingSphere();
  const tiny=g.boundingSphere.radius*2.5e-4;
  for(let i=0;i<N;i+=3){
    const x=at(i),y=at(i+1),z=at(i+2);
    a.fromBufferAttribute(pos,x); b.fromBufferAttribute(pos,y); c.fromBufferAttribute(pos,z);
    u.subVectors(b,a);v.subVectors(c,a);
    const far=Math.max(u.length(),v.length(),b.distanceTo(c));
    if(u.cross(v).length()>far*tiny)idx.push(x,y,z);
  }
  return idx.length===N?[]:idx;
}

function bake(parts) {
  const table={},chunks=[];
  function add(a) {
    chunks.push(Buffer.from(a.buffer,a.byteOffset,a.byteLength));
    return a.length;
  }
  for(const [id,group] of Object.entries(parts)){
    const meshes=[];
    group.traverse(m=>{if(m.isMesh&&!m.userData.skip)meshes.push(m);});
    const {len}=sketch(group,meshes,{planes:[]});
    table[id]={len,meshes:meshes.map(m=>{
      const g=m.geometry;
      const pen=m.children.find(q=>q.geometry?.isInstancedBufferGeometry)?.geometry;
      const width=g.attributes.position.count>65535?4:2;
      const indices=width===4?new Uint32Array(rim(g)):new Uint16Array(rim(g));
      const n=add(creases(g,24));
      const count=pen?.instanceCount||0;
      if(count)for(const name of ['a','b','e'])add(pen.attributes[name].array);
      const size=add(indices);
      if(indices.byteLength%4)chunks.push(Buffer.alloc(2));
      return [g.attributes.position.count,n,count,size,width];
    })};
  }
  const header=Buffer.from(JSON.stringify(table));
  const lead=Buffer.alloc(4+Math.ceil(header.length/4)*4,32);
  lead.writeUInt32LE(lead.length);header.copy(lead,4);
  return gzipSync(Buffer.concat([lead,...chunks]),{level:6});
}

export async function libraryDrawing(meta,bytes) {
  const glb=await new GLTFLoader().parseAsync(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),'');
  const scaled=new Set();
  glb.scene.traverse(m=>{
    if(m.isMesh&&!scaled.has(m.geometry)){
      m.geometry.scale(...Array(3).fill(1000/(meta.unit||4)));
      scaled.add(m.geometry);
    }
  });
  return bake(Object.fromEntries(meta.parts.map(({id})=>[id,glb.scene.getObjectByName(id)])));
}
async function original(name,{stroke=68,z1=16,z2=40}={}) {
  if(name==='engine'){
    const {buildEngine}=await import('../engine.js');
    const e=buildEngine(T);
    e.setStroke(stroke);e.pose(.7,0);
    for(const m of e.extras)m.traverse(o=>o.userData.skip=true);
    return bake(e.parts);
  }
  const {softShadow}=await import('../kit.js');
  softShadow.t=new T.Texture();
  globalThis.window??={};
  const {Gears}=await import('../scene-gears.js');
  const g=new Gears({space:{add(){}}});
  g.build();
  g.L=null;
  g.shape(z1,z2);
  return bake(g.parts);
}
if(parentPort && workerData?.drawing){
  const bytes=await original(workerData.drawing,workerData.set);
  parentPort.postMessage(bytes);
} else if(process.argv[1] && pathToFileURL(process.argv[1]).href===import.meta.url) {
  for(const name of ['engine','gears']){
    const data=await original(name);
    writeFileSync(new URL(name+'.lines',import.meta.url),data);
    console.log(name,data.length);
  }
  for(const dir of readdirSync(new URL('.',import.meta.url),{withFileTypes:true})){
    if(!dir.isDirectory())continue;
    const base=new URL(dir.name+'/',import.meta.url);
    const m=JSON.parse(readFileSync(new URL('part.json',base)));
    const bytes=await libraryDrawing(m,readFileSync(new URL(m.id+'.glb',base)));
    writeFileSync(new URL(m.id+'.lines',base),bytes);
    console.log('part',m.id,bytes.length);
  }
}
