// Sweep the exported triangles, in mm. Each interval of the disassembly
// translates rigid groups. Project both triangles onto the separating axes
// and intersect the time intervals of overlap, including between frames.
import {readFileSync,readdirSync} from 'node:fs';
import assert from 'node:assert/strict';
import {Box3,Vector3} from 'three';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';

const dimensions=['x','y','z'];
const edge=(a,b)=>new Vector3().subVectors(b,a);
const cross=(a,b)=>new Vector3().crossVectors(a,b);
const vector=p=>new Vector3(...p);
function build(tris) {
  const box=new Box3();
  for (const t of tris) box.union(t.box);
  if (tris.length<=6) return {box,tris};
  const extent=box.getSize(new Vector3());
  const axis=dimensions.reduce((a,b)=>extent[a]>=extent[b]?a:b);
  tris.sort((a,b)=>a.c[axis]-b.c[axis]);
  const k=tris.length>>1;
  return {box,children:[build(tris.slice(0,k)),build(tris.slice(k))]};
}
function tree(group) {
  const faces=[];
  group.traverse(o=>{
    if(!o.isMesh)return;
    const g=o.geometry,position=g.getAttribute('position');
    const vertices=Array.from({length:position.count},(_,i)=>
      new Vector3().fromBufferAttribute(position,i).applyMatrix4(o.matrixWorld).multiplyScalar(1000));
    for(let i=0;i<g.index.count;i+=3) {
      const p=[0,1,2].map(j=>vertices[g.index.getX(i+j)]);
      const edges=p.map((v,j)=>edge(v,p[(j+1)%3]));
      const n=cross(edges[0],edges[1]);
      if (n.lengthSq()<1e-16) continue;
      const box=new Box3().setFromPoints(p);
      faces.push({p,box,c:box.getCenter(new Vector3()),n:n.normalize(),edges});
    }
  });
  return build(faces);
}
function sweep(a,b,origin,travel) {
  let enter=0,exit=1;
  // A translates by origin + travel*t relative to B.
  function overlap(min,max,x,v) {
    if (Math.abs(v)<1e-12) return x>=min && x<=max;
    let lo=(min-x)/v,hi=(max-x)/v;
    if (hi<lo) [lo,hi]=[hi,lo];
    enter=Math.max(enter,lo); exit=Math.min(exit,hi);
    return exit>=enter;
  }
  function bounds(u,v) {
    enter=0;exit=1;
    for (const k of dimensions) if (!overlap(v.min[k]-u.max[k],v.max[k]-u.min[k],origin[k],travel[k]))return false;
    return true;
  }
  function triangles(u,v) {
    function axis(d) {
      if (d.lengthSq()<1e-20) return true;
      d.normalize();
      const aa=u.p.map(p=>p.dot(d)),bb=v.p.map(p=>p.dot(d));
      return overlap(Math.min(...bb)-Math.max(...aa),Math.max(...bb)-Math.min(...aa),
        origin.dot(d),travel.dot(d));
    }
    if (!bounds(u.box,v.box) || !axis(u.n) || !axis(v.n))return false;
    if (Math.abs(u.n.dot(v.n))>.99999999) {
      for(const e of [...u.edges,...v.edges]) if(!axis(cross(e,u.n)))return false;
    }
    for(const e of u.edges) for(const f of v.edges) if(!axis(cross(e,f)))return false;
    return true;
  }
  function visit(u,v) {
    if (!bounds(u.box,v.box))return false;
    if (u.children) return u.children.some(w=>visit(w,v));
    if (v.children) return v.children.some(w=>visit(u,w));
    return u.tris.some(x=>v.tris.some(y=>{
      if (!triangles(x,y)) return false;
      const xyz=q=>q.p.map(v=>v.toArray().map(c=>c.toFixed(3)).join(',')).join('  ');
      if(process.env.DEBUG) console.log(enter.toFixed(4),xyz(x),' | ',xyz(y));
      return true;
    }));
  }
  if (visit(a,b))return enter;
}
const dir=new URL('../parts/',import.meta.url);
for(const entry of readdirSync(dir,{withFileTypes:true})) {
  if(!entry.isDirectory())continue;
  const id=entry.name,load=file=>readFileSync(new URL(id+'/'+file,dir));
  const data=JSON.parse(load('part.json')), bytes=load(id+'.glb');
  assert.equal(data.id,id);
  assert.ok(data.ar && data.aliases.length && data.units==='mm');
  assert.ok(data.author && data.license && load(data.source).length);
  assert.ok(data.facts.length && data.facts.every(f=>f.page && f.fact && new URL(f.url).protocol==='https:'));
  const {scene}=await new GLTFLoader().parseAsync(new Uint8Array(bytes).buffer,'');
  scene.updateMatrixWorld();
  const nodes=Object.fromEntries(data.parts.map(p=>[p.id,tree(scene.getObjectByName(p.id))]));
  assert.equal(Object.keys(nodes).length,data.parts.length);
  assert.deepEqual(scene.children[0].children.map(g=>g.name).sort(),Object.keys(nodes).sort());
  const close=(a,b,eps=.001)=>assert.ok(Math.abs(a-b)<eps,a+' vs '+b);
  for (const {from,to,ratio} of data.joints) {
    const speed=k=>data.parts.find(p=>p.id===k).ratio;
    close(speed(from)*ratio,speed(to),1e-10);
  }
  if(id==='dc_motor') {
    const d=data.dimensions,face=nodes.front.box.getSize(new Vector3());
    close(face.x,d.width);close(face.y,d.height);
    close(nodes.output.box.max.z-d.gearbox,d.extension);
    close(nodes.output.box.max.y-nodes.output.box.min.y,d.shaft);
    close(scene.getObjectByName('idler').position.length()*1000,data.drive.centres);
    close(data.drive.stages.reduce((r,[a,b])=>r*b/a,1),4.995);
  }
  const failures=[];
  const pieces=data.parts;
  const steps=Array.from(new Set(pieces.flatMap(p=>p.interval||[0,1]))).sort((a,b)=>a-b);
  function shift(p,t) {
    const [start,end]=p.interval||[0,1];
    return vector(p.offset).multiplyScalar(Math.min(1,Math.max(0,(t-start)/(end-start))));
  }
  for (const [index,p] of pieces.entries()) {
    assert.ok(p.note && p.ar && p.material && p.offset.length===3 && Number.isInteger(p.order));
    for(const q of pieces.slice(index+1)) {
      const a=nodes[p.id], b=nodes[q.id], label=p.id+' / '+q.id;
      const delta=t=>shift(p,t).sub(shift(q,t));
      if(a.box.clone().translate(delta(1)).intersectsBox(b.box)) failures.push(label+' still overlaps at full separation');
      for (let j=1;j<steps.length;j++) {
        const t=steps[j-1],v=steps[j];
        const touch=sweep(a,b,delta(t),delta(v).sub(delta(t)));
        if (touch!=null) { failures.push(label+' intersects at '+(t+(v-t)*touch).toFixed(4)); break; }
      }
    }
  }
  assert.deepEqual(failures,[]);
  console.log(id,pieces.length,'names, sources, joints, dimensions and',pieces.length*(pieces.length-1)/2,'pair sweeps passed');
}
