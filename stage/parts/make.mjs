// Offline construction in millimetres. One indexed surface per finish and rigid body.
// Only the exported JSON and GLB are read by the desktop.
import * as T from 'three';
import {mergeGeometries,mergeVertices} from 'three/addons/utils/BufferGeometryUtils.js';
import {writeFileSync} from 'node:fs';
export {T};
export const pi=Math.PI,tau=2*pi;
const v2=(x,y)=>new T.Vector2(x,y);
export const polar=(r,a)=>[r*Math.cos(a),r*Math.sin(a)];
export const poly=points=>new T.Shape(points.map(p=>v2(...p)));
export function rect(w,h,r) {
  r=Math.min(w/2-.001,h/2-.001,r);
  if(r<=0)return poly([[-w/2,-h/2],[w/2,-h/2],[w/2,h/2],[-w/2,h/2]]);
  const shape=new T.Shape(),x=w/2-r,y=h/2-r;
  for(const [i,[a,b]] of [[x,y],[-x,y],[-x,-y],[x,-y]].entries()) shape.absarc(a,b,r,i*pi/2,(i+1)*pi/2);
  shape.closePath();return shape;
}
export function hole(x,y,r){
  const path=new T.Path();path.absarc(x,y,r,0,tau,true);return path;
}
export function extrude(shape,h,b=0,n=5) {
  b=Math.min(b,h*.35);
  return new T.ExtrudeGeometry(shape,{depth:h-2*b,curveSegments:n,bevelEnabled:b>0,
    bevelSegments:1,bevelOffset:-b,bevelThickness:b,bevelSize:b}).translate(0,0,b);
}
export function lathe(points,n=48,start=0,end=tau) {
  return new T.LatheGeometry(points.map(p=>v2(...p)),n,start,end).rotateX(pi/2);
}
// A sealed sector around Z, including both exposed faces.
export function shell(a,b,r0,r1,h,n=36){
  const points=[];
  for(const r of [r1,r0])for(let i=0;i<=n;i++)points.push(polar(r,a+(b-a)*(r===r1?i:n-i)/n));
  return extrude(poly(points),h);
}
export const colors={
  chrome:[0xe6eff2,.2,1],steel:[0x9aafbb,.34,.96],iron:[0x465261,.42,.91],dark:[0x24353b,.47,.67],
  brass:[0xe9ae4e,.27,.91],gold:[0xffce60,.27,.94],copper:[0xed762c,.29,.92],enamel:[0xac411d,.32,.78],
  pcb:[0x117361,.43,.15],navy:[0x115e98,.34,.17],trace:[0x2e9985,.38,.53],black:[0x15242b,.49,.09],
  white:[0xecebe4,.38,.04],resin:[0xf1dba9,.32,.12],blue:[0x175ba6,.28,.16],sky:[0x35afd7,.33,.14],
  red:[0xe84b30,.36,.09],orange:[0xff891d,.36,.12],yellow:[0xffcd3d,.36,.12],teal:[0x059888,.38,.18],
  violet:[0x684795,.4,.12],carbon:[0x343337,.67,.1],mint:[0x72b99a,.41,.12],ceramic:[0xc6926d,.51,.22]
};
const materials=new Map();
function finish(key){
  if(!materials.has(key)){
    const [color,roughness,metalness]=colors[key];
    const mat=new T.MeshStandardMaterial({color,roughness,metalness,side:T.DoubleSide});
    mat.name=key;materials.set(key,mat);
  }
  return materials.get(key);
}
const palette=[['#47c4fa','#aadcee'],['#ff9875','#ffc19c'],['#51edbf','#abdecf'],['#ffcb62','#ffe0a6'],
  ['#ada0ff','#c9c5ed'],['#eaf8ff','#daebef']];
class Body {
  constructor(info) {this.info=info;this.batches=new Map();}
  add(key,geometry,x=0,y=0,z=0){
    const g=geometry.index?geometry.toNonIndexed():geometry;
    for (const attr of Object.keys(g.attributes)) if (!['position','normal'].includes(attr))g.deleteAttribute(attr);
    if(!g.attributes.normal)g.computeVertexNormals();
    if(!this.batches.has(key))this.batches.set(key,[]);
    this.batches.get(key).push(g.translate(x,y,z));
  }
  plate(key,shape,z,h,b=.04,x=0,y=0,n=5){this.add(key,extrude(shape,h,b,n),x,y,z);}
  box(key,x,y,z,w,d,h,r=.15,b=.035,angle=0) {
    const g=r?extrude(rect(w,d,r),h,b,2):new T.BoxGeometry(w,d,h).translate(0,0,h/2);
    this.add(key,g.rotateZ(angle),x,y,z);
  }
  tube(key,x,y,z,r,h,bore=0,bevel=.04,n=32){
    const a=bore,k=Math.min(bevel,h*.36,(r-a)*.33);
    const shape=k?[[a,0+k],[a+k,0],[r-k,0],[r,k],[r,h-k],[r-k,h],[a+k,h],[a,h-k],[a,k]]:
      [[a,0],[r,0],[r,h],[a,h],[a,0]];
    this.add(key,lathe(shape,n),x,y,z);
  }
  ball(key,x,y,z,r,n=20){this.add(key,new T.SphereGeometry(r,n,Math.ceil(n*.68)),x,y,z);}
  wire(key,pts,r=.1,n=14,sides=6){
    const c=new T.CatmullRomCurve3(pts.map(p=>new T.Vector3(...p)));
    this.add(key,new T.TubeGeometry(c,n,r,sides,false));
  }
  screw(x,y,z,r=.7) {
    const q=new T.Shape();q.absarc(0,0,r,0,tau);
    q.holes.push(new T.Path(Array.from({length:6},(_,i)=>v2(...polar(r*.48,i*pi/3)))));
    this.plate('chrome',q,z,r*.53,r*.07,x,y,8);
    this.tube('iron',x,y,z,r*.45,r*.28,0,.01,6);
  }
  // Involute spur flanks with tip relief. Gear phase is measured from +X.
  gear(key,x,y,z,teeth,m,h,angle=0,bore=0,pressure=20) {
    const pitch=teeth*m/2,a=pressure*pi/180,base=pitch*Math.cos(a),foot=pitch-1.23*m,tip=pitch+.95*m;
    const inv=t=>Math.tan(t)-t,points=[];
    for(let k=0;k<teeth;k++){
      const axis=k*tau/teeth+angle,side=[];
      for(let i=0;i<=3;i++){
        const r=Math.max(foot,base)+(tip-Math.max(foot,base))*i/3;
        const off=.46*pi/teeth+inv(a)-inv(Math.acos(Math.min(1,base/r)));
        side.push([r,off]);
      }
      const gap=side[0][1]*1.03;
      points.push(polar(foot,axis-gap));
      for(const [r,t] of side)points.push(polar(r,axis-t));
      for(const [r,t] of side.reverse())points.push(polar(r,axis+t));
      points.push(polar(foot,axis+gap));
    }
    const shape=poly(points);
    if(bore)shape.holes.push(hole(0,0,bore));
    this.plate(key,shape,z,h,.04*m,x,y,12);
  }
}
export function fact(url,page,fact) {return {url,page,fact};}
export class Assembly {
  constructor(file,info) {
    this.file=file;
    this.meta={id:new URL('.',file).pathname.split('/').at(-2),author:"Mut'his stage",source:'make.mjs',
      license:'Apache-2.0',units:'mm',drawing:'Original teaching model. Reference dimensions are listed in facts. Internal clearances, circuits and section boundaries are illustrative.',
      views:{auto:[.42,.36],side:[pi/2,0],front:[0,0],apart:[.78,.44]},section:[],joints:[],...info,parts:[]};
    this.bodies=[];
  }
  part(id,ar,note,material,offset,opts={}){
    const {parts}=this.meta;
    const [tint,fill]=palette[parts.length%palette.length];
    const info={id,ar,note,material,offset,order:parts.length+1,ratio:0,tint,fill,density:.24,...opts};
    const body=new Body(info);
    parts.push(info);this.bodies.push(body);return body;
  }
  async compile(){
    const scene=new T.Group();let faces=0;
    for(const {info,batches} of this.bodies) {
      const group=new T.Group();group.name=info.id;scene.add(group);
      group.position.fromArray(info.pivot||[0,0,0]).multiplyScalar(.001);
      for(const [key,list] of batches) {
        const g=mergeVertices(mergeGeometries(list),.00001);
        g.scale(.001,.001,.001);
        g.translate(...group.position.clone().negate().toArray());
        const normal=g.attributes.normal,v=new T.Vector3();
        for(let i=0;i<normal.count;i++)if(!v.fromBufferAttribute(normal,i).lengthSq())normal.setXYZ(i,0,0,1);
        g.normalizeNormals();
        group.add(new T.Mesh(g,finish(key)));
        faces+=g.index.count/3;
      }
    }
    const bounds=new T.Box3().setFromObject(scene);
    const size=bounds.getSize(new T.Vector3()).multiplyScalar(1000);
    const extent=bounds.clone();
    for (const [i,g] of scene.children.entries()) {
      const delta=new T.Vector3(...this.meta.parts[i].offset).multiplyScalar(.001);
      extent.union(new T.Box3().setFromObject(g).translate(delta));
    }
    this.meta.unit=Number(Math.max(size.length()/10,extent.getSize(new T.Vector3()).length()*40).toFixed(4));
    this.meta.dimensions={width:+size.x.toFixed(3),height:+size.y.toFixed(3),length:+size.z.toFixed(3)};
    globalThis.FileReader=class {
      readAsArrayBuffer(blob){blob.arrayBuffer().then(bytes=>{this.result=bytes;this.onloadend();});}
    };
    const {GLTFExporter}=await import('three/addons/exporters/GLTFExporter.js');
    const glb=await new GLTFExporter().parseAsync(scene,{binary:true,trs:true});
    if(faces>150000||glb.byteLength>3000000)throw Error('part budget');
    const {libraryDrawing}=await import('./lines.mjs');
    const bytes=new Uint8Array(glb);
    return {meta:this.meta,bytes,faces,lines:await libraryDrawing(this.meta,bytes)};
  }
  async save(){
    const {bytes,lines,faces,meta:{id,parts}}=await this.compile();
    console.log(id,parts.length,'parts',faces,'triangles',bytes.byteLength,'bytes');
    writeFileSync(new URL(id+'.lines',this.file),lines);
    writeFileSync(new URL(id+'.glb',this.file),bytes);
    writeFileSync(new URL('part.json',this.file),JSON.stringify(this.meta,null,2)
      .replace(/\[\s*-?[\d.]+(?:,\s*-?[\d.]+){1,4}\s*\]/g,m=>m.replace(/\s+/g,'').replaceAll(',',', '))+'\n');
  }
}
