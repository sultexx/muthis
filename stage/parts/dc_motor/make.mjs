// Build the original motor from part.json in millimetres. Local +Z is the shaft.
// Run with "node parts/dc_motor/make.mjs" from stage. No downloaded geometry.
import * as T from 'three';
import {mergeGeometries,mergeVertices} from 'three/addons/utils/BufferGeometryUtils.js';
import {GLTFExporter} from 'three/addons/exporters/GLTFExporter.js';
import {readFileSync,writeFileSync} from 'node:fs';

const file=name=>new URL(name,import.meta.url);
const data=JSON.parse(readFileSync(file('part.json')));
const {dimensions:d,drive}=data, pi=Math.PI, tau=pi*2;
const back=d.gearbox-d.length, end=d.gearbox, motor=back+3;
const metal=(color,roughness=.32,metalness=.95)=>new T.MeshStandardMaterial({color,roughness,metalness});
const tin=metal(0xc9d3d6,.29), steel=metal(0x8798a5,.27), iron=metal(0x465365,.47),
  bright=metal(0xeef8ff,.18), brass=metal(0xffc45d,.3), bronze=metal(0xbd7839,.37),
  copper=metal(0xef712e,.24), red=metal(0xc54615,.32), black=metal(0x1c292f,.42,.14),
  insulator=metal(0x18443f,.31,.22), charcoal=metal(0x293441,.52,.31),
  plus=metal(0xe64623,.31,.14),minus=metal(0x137e91,.35,.11);
const pieces=Object.fromEntries(data.parts.map(p=>[p.id,new Map()]));
const alpha=pi*.75, cx=drive.centres*Math.cos(alpha), cy=drive.centres*Math.sin(alpha);
const at=(x,y)=>new T.Vector2(x,y);
function add(id,m,g,x=0,y=0,z=0) {
  if (g.index) g=g.toNonIndexed();
  g.deleteAttribute('uv');
  if (!pieces[id].has(m)) pieces[id].set(m,[]);
  pieces[id].get(m).push(g.translate(x,y,z));
}
function path(points) { return new T.Shape(points.map(p=>at(...p))); }
function circle(x,y,r) {
  const q=new T.Path();
  q.absarc(x,y,r,0,tau,true);
  return q;
}
function rect(w,h,r) {
  const q=new T.Shape(), x=w/2-r,y=h/2-r;
  for (const [i,[a,b]] of [[x,y],[-x,y],[-x,-y],[x,-y]].entries())
    q.absarc(a,b,r,i*pi/2,(i+1)*pi/2);
  q.closePath();
  return q;
}
function extrude(shape,z0,z1,b=.035,n=8) {
  const g=new T.ExtrudeGeometry(shape,{depth:z1-z0-2*b,curveSegments:n,
    bevelEnabled:b>0,bevelSegments:1,bevelOffset:-b,bevelSize:b,bevelThickness:b});
  return g.translate(0,0,z0+b);
}
function tube(id,m,r,hole,z0,z1,x=0,y=0,b=.03,n=40) {
  const a=hole||0, k=Math.min((r-a)*.38,(z1-z0)*.38,b);
  const profile=[[a,z0+k],[a+k,z0],[r-k,z0],[r,z0+k],[r,z1-k],[r-k,z1],[a+k,z1],[a,z1-k],[a,z0+k]];
  const g=new T.LatheGeometry(profile.map(([u,v])=>at(u,v)),n).rotateX(pi/2);
  add(id,m,g,x,y);
}
function arc(ri,ro,a,b,n=22) {
  const p=[];
  for(const r of [ro,ri]) for(let i=0;i<=n;i++) {
    const t=a+(b-a)*(r===ro?i:n-i)/n;
    p.push([r*Math.cos(t),r*Math.sin(t)]);
  }
  return path(p);
}
function wire(id,m,points,r,n=14,sides=6) {
  const curve=new T.CatmullRomCurve3(points.map(p=>new T.Vector3(...p)));
  add(id,m,new T.TubeGeometry(curve,n,r,sides,false));
}
function half(side,w,h,t) {
  const seq=[];
  for(const layer of [0,t]) for(let i=0;i<=48;i++) {
    const angle=(layer?1-i/48:i/48)*pi-pi/2, r=h/2-layer;
    seq.push([side*Math.max(.005,Math.min(w/2-layer,r*Math.cos(angle))),r*Math.sin(angle)]);
  }
  return path(seq);
}
// Two matching pieces of a flattened steel can. Removing its near wall exposes
// the actual rotor. The brass rims and the rolled lip have their own profiles.
for(const [id,side] of [['case',1],['cover',-1]]) {
  add(id,tin,extrude(half(side,d.width,d.height,.34),motor+.12,-.24,.04));
  for (const z of [motor,-.26]) add(id,steel,extrude(half(side,10,12,.58),z,z+.18,.035));
  for(const y of [-2.1,2.1]) {
    const slot=extrude(rect(2.1,.55,.25),0,.018,.006).rotateY(side*pi/2);
    add(id,iron,slot,side*4.993,y,-11.5);
  }
}
for(const [id,mid,c] of [['north',pi/2,plus],['south',-pi/2,minus]]) {
  add(id,charcoal,extrude(arc(3.88,5.58,mid-.69,mid+.69),-10.94,-.85,.065));
  add(id,c,extrude(arc(3.96,5.42,mid-.67,mid+.67),-10.99,-10.935,.012));
}
// Rear moulding with solder lugs, spring leaves, contacts and bearing.
const cap=rect(9.68,10,2.5);
cap.holes.push(circle(0,0,1.46));
for(const sign of [-1,1]) {
  const y=sign*d.terminalPitch/2;
  cap.holes.push(circle(2.8,sign*2.4,.52));
  const tab=rect(1.5,4.3,.18);
  tab.holes.push(circle(0,-1,.425));
  add('brushes',bright,extrude(tab,-.1,.1,.024).rotateX(pi/2),0,y,back-.12);
  add('brushes',sign>0?plus:minus,extrude(rect(2.1,.8,.22),back-.25,back+.04,.05),0,y);
  wire('brushes',brass,[[0,y,motor-.32],[0,y,motor+.42],[.33*sign,2.34*sign,-12.4],[0,1.47*sign,-12.1]],.15,12,8);
  add('brushes',bright,extrude(arc(1.26,1.56,sign*pi/2-.27,sign*pi/2+.27,6),-12.62,-11.63,.045));
}
add('brushes',insulator,extrude(cap,back,motor-.05,.13));
tube('brushes',bronze,1.44,.53,back+.01,motor-.04);
tube('brushes',steel,.49,0,back+.16,motor-.04);
tube('shaft',bright,.49,0,motor+.01,3.2);
tube('commutator',black,.92,.505,-13.43,-10.75);
for(let k=0;k<3;k++) {
  const a=k*tau/3;
  add('commutator',copper,extrude(arc(.93,1.25,a+.045,a+tau/3-.045,12),-13.3,-10.85,.04));
  tube('commutator',brass,.144,0,-10.89,-10.74,1.05*Math.cos(a+.22),1.05*Math.sin(a+.22),.02,12);
}
// Three electrical-steel poles with racetrack turns around each radial tooth.
// Each wire has two axial runs and rounded end turns, not concentric rings.
tube('armature',iron,1.16,.505,-9.6,-1.84);
for(let k=0;k<3;k++) {
  const a=k*tau/3+.2;
  const point=(x,y,z)=>[x*Math.cos(a)-y*Math.sin(a),x*Math.sin(a)+y*Math.cos(a),z];
  add('armature',iron,extrude(rect(2.12,1.01,.09),-9.59,-1.86,.04).translate(2.08,0,0).rotateZ(a));
  for(let j=0;j<10;j++) {
    const z=-9.58+j*.771;
    add('armature',j%2?iron:steel,extrude(arc(2.97,3.65,a-.82,a+.82,11),z,z+.755,.026));
  }
  for(let layer=0;layer<2;layer++) for(let j=0;j<8;j++) {
    const r=1.33+j*.2,b=.615+.207*layer;
    const v=(y,z)=>point(r,y,z);
    const pts=[v(-b,-9.48),v(-b,-1.94)];
    for(let h=1;h<=8;h++) pts.push(v(-b*Math.cos(h*pi/8),-1.94+b*Math.sin(h*pi/8)));
    pts.push(v(b,-9.48));
    for(let h=1;h<=8;h++) pts.push(v(b*Math.cos(h*pi/8),-9.48-b*Math.sin(h*pi/8)));
    // Sample at the bends instead of subdividing the long, straight runs.
    const pos=[],norm=[],idx=[],sides=7,count=pts.length-1;
    for (let i=0;i<count;i++) {
      const q=i<=1?0:i<=9?(i-1)*pi/8:(i-10)*pi/8+pi;
      for (let f=0;f<sides;f++) {
        const u=tau*f/sides;
        const normal=point(Math.cos(u),-Math.sin(u)*Math.cos(q),Math.sin(u)*Math.sin(q));
        norm.push(...normal);
        pos.push(...normal.map((v,j)=>pts[i][j]+v*.098));
        const k=i*sides+f,l=i*sides+(f+1)%sides,N=count*sides;
        idx.push(k,(k+sides)%N,l,l,(k+sides)%N,(l+sides)%N);
      }
    }
    const g=new T.BufferGeometry();
    g.setAttribute('position',new T.Float32BufferAttribute(pos,3));
    g.setAttribute('normal',new T.Float32BufferAttribute(norm,3));
    g.setIndex(idx);
    add('armature',j%3?copper:red,g);
  }
  wire('armature',copper,[point(1.05,.02,-10.651),point(1.44,0,-10.48),point(1.43,.55,-10.08),point(1.33,.63,-9.58)],.083);
}

// Both gear pairs share a centre distance. Their modules differ. The phase
// places a tooth centre opposite a gap at each pitch contact.
function gear(id,teeth,m,angle,bore,z0,z1,lighten=0) {
  const pitch=m*teeth/2, base=pitch*Math.cos(25*pi/180), tip=pitch+m*.93, foot=pitch-1.22*m;
  const inv=a=>Math.tan(a)-a, outline=[];
  for(let k=0;k<teeth;k++) {
    const axis=k*tau/teeth+angle;
    const put=(r,a)=>outline.push([r*Math.cos(axis+a),r*Math.sin(axis+a)]);
    const side=[];
    for(let i=0;i<=4;i++) {
      const r=Math.max(foot,base)+(tip-Math.max(foot,base))*i/4;
      const q=pi*.46/teeth+inv(25*pi/180)-inv(Math.acos(Math.min(1,base/r)));
      side.push([r,q]);
    }
    put(foot,-side[0][1]*1.05);
    for(const [r,a] of side) put(r,-a);
    for(const [r,a] of side.reverse()) put(r,a);
    put(foot,side.at(-1)[1]*1.05);
  }
  const s=path(outline);
  s.holes.push(circle(0,0,bore));
  for(let i=0;i<lighten;i++) s.holes.push(circle(1.39*Math.cos(i*tau/lighten),1.39*Math.sin(i*tau/lighten),.385));
  add(id,id==='wheel'?tin:steel,extrude(s,z0,z1,.015,18));
}
const [[a,b],[c,e]]=drive.stages, m=drive.centres*2/(a+b), n=drive.centres*2/(c+e);
gear('pinion',a,m,alpha,.5,1.53,3.12);
gear('idler',b,m,alpha+pi-pi/b,.53,1.55,3.1,5);
gear('idler',c,n,alpha+pi,.36,4.28,6.42);
gear('wheel',e,n,alpha-pi/e,1.51,4.24,6.46);
tube('idler',bright,.345,0,.34,8.5);
tube('idler',bronze,.52,.35,1.28,4.28);
tube('wheel',steel,1.845,1.51,3.84,4.24);
tube('wheel',steel,1.80,1.51,6.46,7.23);
tube('wheel',brass,.09,0,6.44,6.51,1.85,0,.015,12);
// Brass plates, clearance holes, turned spacers and recessed screw heads.
const holes=[[-4.12,-5.11],[4.12,-5.11],[4.12,5.11],[-4.12,5.11]];
for(const id of ['front','rear']) {
  const front=id==='front',plate=rect(d.width,d.height,.88);
  plate.holes.push(circle(0,0,front?2.23:1.18),circle(cx,cy,.39));
  for(const y of [-d.mountPitch/2,d.mountPitch/2]) plate.holes.push(circle(0,y,.765));
  for(const [x,y] of holes) plate.holes.push(circle(x,y,.49));
  add(id,brass,extrude(plate,front?7.5:0,front?end:1,.06,18));
  for(const y of [-d.mountPitch/2,d.mountPitch/2])
    for(let k=0;k<5;k++) tube(id,bronze,.757,.666,(front?7.55:.05)+k*.18,(front?7.61:.11)+k*.18,0,y,.014,20);
}
tube('rear',bronze,1.16,.51,-.45,1.25);
tube('rear',steel,.92,.52,1.25,1.41);
for(const [x,y] of holes) {
  tube('front',bronze,.64,.45,1.03,7.49,x,y,.05,20);
  tube('front',steel,.42,0,.21,8.94,x,y,.018,16);
  const bolt=new T.Shape();
  bolt.absarc(0,0,.745,0,tau);
  const socket=new T.Path();
  for(let i=0;i<6;i++) {
    const phi=i*pi/3;
    socket[i?'lineTo':'moveTo'](.34*Math.cos(phi),.34*Math.sin(phi));
  }
  socket.closePath();
  bolt.holes.push(socket);
  add('front',bright,extrude(bolt,end-.06,end+.27,.065,12),x,y);
  tube('front',iron,.33,0,end-.06,end+.05,x,y,.01,12);
}
tube('bush',bronze,2.20,1.53,7.37,end+.98,0,0,.07);
tube('bush',brass,2.48,2.22,end+.02,end+.52);
tube('bush',steel,2.055,1.63,end+.98,end+1.03,0,0,.02);
const R=d.shaft/2, flat=d.flat-R, arc0=Math.acos(flat/R);
tube('output',bright,R,0,3.7,end+1.13,0,0,.038,52);
const tip=new T.Shape();
tip.absarc(0,0,R,arc0,tau-arc0);
tip.closePath();
add('output',bright,extrude(tip,end+1.13,end+d.extension,.074,28));

// A compact indexed primitive for each finish on each part. GLB uses metres.
const assembly=new T.Group();
for(const {id} of data.parts) {
  const group=new T.Group();
  group.name=id;
  if (id==='idler') group.position.set(cx/1000,cy/1000,0);
  for(const [mat,list] of pieces[id]) {
    const g=mergeVertices(mergeGeometries(list),.00001);
    g.scale(.001,.001,.001);
    // Lathe poles have no unique tangent. Use the end-face normal there.
    const normals=g.getAttribute('normal');
    for (let i=0;i<normals.count;i++) {
      if (!new T.Vector3().fromBufferAttribute(normals,i).lengthSq()) normals.setXYZ(i,0,0,1);
    }
    g.normalizeNormals();
    group.add(new T.Mesh(g,mat));
  }
  assembly.add(group);
}
globalThis.FileReader=class {
  readAsArrayBuffer(blob) { blob.arrayBuffer().then(bytes=>{this.result=bytes;this.onloadend();}); }
};
const glb=await new GLTFExporter().parseAsync(assembly,{binary:true,trs:true});
writeFileSync(file(data.id+'.glb'),new Uint8Array(glb));
let faces=0;
assembly.traverse(o=>{if(o.isMesh) faces+=o.geometry.index.count/3;});
console.log(data.id,assembly.children.length,'parts,',faces,'triangles,',glb.byteLength,'bytes');
