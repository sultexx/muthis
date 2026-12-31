// One scene for the library. GLB node names are the ids used in the contract.
import { GLTFLoader } from '/node_modules/three/examples/jsm/loaders/GLTFLoader.js';
import { T, looks, softShadow } from '../kit.js';
import { Model } from '../model.js';
import { Store, glide, mix, ease, clamp } from '../core.js';
import { STYLES, NAME, bluesheet, whiteboard, dim, center } from '../styles.js';

import { pose, progress as travel, tau, transition, viewFor } from './joints.mjs';
const $=id=>document.getElementById(id);
const number=v=>v.toLocaleString('en-US',{maximumFractionDigits:1});
const ratioOf=drive=>drive.stages.reduce((k,[from,to])=>k*to/from,1);
const colour=hex=>Number.parseInt(hex.slice(1),16);
const vector=arr=>new T.Vector3(...arr);


// Prepare the two material programs used by the library in the empty
// desktop renderer. No model is read and nothing is drawn on the canvas.
export function prepareMaterials(space) {
  const group=new T.Group(),geometry=new T.BoxGeometry();
  for(const side of [T.FrontSide,T.DoubleSide]) {
    const mesh=new T.Mesh(geometry,new T.MeshStandardMaterial({side}));
    mesh.castShadow=mesh.receiveShadow=true;
    group.add(mesh);
  }
  const {parts}=looks({sample:group});
  space.r.compile(group,space.cam,space.scene);
  return ()=>{
    for(const material of parts.sample.mats)material.dispose();
    geometry.dispose();
  };
}

// Uniform positive scaling leaves normals and tangents unchanged. Reuse
// the GLB bounds instead of recomputing them from every vertex on the CPU.
function scaleMesh(geometry,k) {
  const pos=geometry.attributes.position;
  if(pos.isInterleavedBufferAttribute || !(pos.array instanceof Float32Array) ||
     !geometry.boundingBox || !geometry.boundingSphere) {
    geometry.scale(k,k,k);
    if(!geometry.boundingBox)geometry.computeBoundingBox();
    return;
  }
  const xyz=pos.array;
  for(let i=0;i<xyz.length;i++)xyz[i]*=k;
  pos.needsUpdate=true;
  geometry.boundingBox.min.multiplyScalar(k);
  geometry.boundingBox.max.multiplyScalar(k);
  geometry.boundingSphere.center.multiplyScalar(k);
  geometry.boundingSphere.radius*=k;
}

export class Part extends Model {
  static async create(app,{meta,bytes},start) {
    const received=performance.now();
    const glb=await new GLTFLoader().parseAsync(new Uint8Array(bytes).buffer,'');
    const parsed=performance.now();
    const part=new Part(app,meta,glb.scene,start);
    part.phases=[start,received,parsed,performance.now()];
    return part;
  }
  constructor(app,meta,root,start) {
    super();
    Object.assign(this,{app,meta,root,start,name:'part',p:{e:0,angle:0},parts:{},triangles:0});
    const unit=this.unit=meta.unit||4;
    const tint={},fill={},dense={},scaled=new Set();
    const ids=meta.parts.map(p=>p.id);
    const schema={id:{one:[meta.id]},style:{one:STYLES},sel:{ids,single:true},iso:{ids},
      look:{map:ids,one:['ink','line','real','xray','off']},cut:{flag:true},
      explode:{num:[0,1]},speed:{num:[0,1]},cam:{one:Object.keys(meta.views)}};
    this.store=new Store(this.name,schema,{id:meta.id,style:'real',sel:null,iso:[],look:{},cut:false,
      explode:0,speed:0,cam:'auto'},(a,b,j)=>this.sync(a,b,j));
    for(const info of meta.parts) {
      const id=info.id, group=this.parts[id]=root.getObjectByName(id);
      group.position.multiplyScalar(1000/unit);
      group.info={...info,home:group.position.clone(),shift:vector(info.offset).divideScalar(unit)};
      group.traverse(mesh=>{
        if(!mesh.isMesh) return;
        if(!scaled.has(mesh.geometry)){
          scaleMesh(mesh.geometry,1000/unit);
          scaled.add(mesh.geometry);
        }
        mesh.castShadow=mesh.receiveShadow=true;
        mesh.userData.fine=true;
        this.triangles+=mesh.geometry.index.count/3;
      });
      group.box=new T.Box3();
      for (const mesh of group.children) group.box.union(mesh.geometry.boundingBox);
      group.box.translate(group.position);
      tint[id]=colour(info.tint);fill[id]=colour(info.fill);dense[id]=info.density;
    }
    root.rotation.y=meta.projection?0:Math.PI/2;
    this.bounds=new T.Box3();
    for (const p of Object.values(this.parts)) this.bounds.union(p.box);

    app.space.add('part',root);
    root.visible=true;
    this.L=looks(this.parts,tint,{fill,dense});
    this.L.size.value.set(app.W,app.H);
    this.floor=new T.Mesh(new T.PlaneGeometry(1,1),new T.MeshBasicMaterial({
      map:softShadow(),transparent:true,depthWrite:false,opacity:meta.table?.27:.52}));
    this.floor.rotation.x=-Math.PI/2;
    this.floor.userData.skip=true;
    app.space.scene.add(this.floor);
    app.space.box([0,0,0],7.1);
    this.controls();
    app.sheet.place(this.rect());
    this.fitPanel();
  }
  ready() {
    const times=this.phases.concat(performance.now());
    this.ms=Math.round(times.at(-1)-this.start);
    this.phases=times.slice(1).map((t,i)=>Math.round(t-times[i]));
  }
  metrics() {
    const {yaw,pitch}=this.app.space.rig.v;
    return {phases:this.phases,view:[yaw,pitch],visible:Object.values(this.L.parts).filter(p=>p.now!=='off').length,ms:this.ms,names:Object.keys(this.parts),triangles:this.triangles,
      angles:Object.fromEntries(Object.entries(this.parts).map(([id,g])=>[id,g.rotation.z]))};
  }
  get low() {return -4;}
  get high() {return 4;}
  lookOf(s,k) {
    if (!s.iso.length && !s.explode && s.cut && this.meta.section.includes(k) && !s.look[k]) return 'off';
    return super.lookOf(s,k);
  }
  tidy() {
    if (['ink','plan'].includes(this.s.style)) this.sheets();
    this.settleLooks();
    this.L.width.value=1.65;
  }
  sheets() {
    const sheet=this.app.sheet;
    sheet.place(this.rect());
    if(this.s.style==='ink')sheet.paint('ink','plain',whiteboard);
    if(this.s.style==='plan')sheet.paint('plan','blue',bluesheet);
  }
  // Reserve the actual controls at every window size, including the comparison.
  fitPanel() {
    const {W,H}=this.app;
    const top=$('readout').getBoundingClientRect().bottom+5;
    const bottom=$('drive').getBoundingClientRect().top-4;
    this.frameRect={x:10,y:top,w:W-20,h:Math.max(80,bottom-top)};
  }
  aim(time=.6,jump=false) {
    const s=this.s, plan=s.style==='plan', side=s.cam==='side'||(s.cam==='auto'&&plan);
    const [yaw,pitch]=viewFor(this.meta,s);
    const r=this.frameRect;
    const box=new T.Box3();
    for(const [id,part] of Object.entries(this.parts)) {
      if (this.lookOf(s,id)==='off') continue;
      const delta=part.info.shift.clone().multiplyScalar(travel(part.info,s.explode));
      box.union(part.box.clone().translate(delta));
    }
    if (box.isEmpty()) return;
    box.applyMatrix4(new T.Matrix4().makeRotationFromQuaternion(this.root.quaternion));
    const mid=box.getCenter(new T.Vector3()),dims=box.getSize(new T.Vector3());
    const width=dims.x*Math.abs(Math.cos(yaw))+dims.z*Math.abs(Math.sin(yaw));
    const height=dims.y*Math.cos(pitch)+Math.abs(Math.sin(pitch))*(dims.x*Math.abs(Math.sin(yaw))+dims.z*Math.abs(Math.cos(yaw)));
    const scale=Math.min((r.w-(plan?88:28))/width,(r.h-(plan?78:22))/height);
    const g={x:mid.x,y:mid.y,z:mid.z,cx:r.x+r.w/2,cy:r.y+r.h/2,fov:side?3.5:20,
      yaw,pitch,scale:Math.max(1,scale*(side?.98:.93))};
    this.mid=g.cx;this.reach=r.w*.35;
    const rig=this.app.space.rig;
    if (jump) rig.jump(g);else rig.to(g,time);
  }
  resize(w,h) { super.resize(w,h);this.fitPanel(); }
  sync(a,b,jump) {
    this.dressUp(a,b,jump);
    if (a.explode!==b.explode) {
      const start=this.p.e,angle=this.p.angle;
      glide('part.apart',jump?520:1120,t=>{
        if(!this.meta.demo) this.p.e=mix(start,b.explode,ease(t));
        else Object.assign(this.p,transition(start,b.explode,angle,ease(t)));
      });
    }
    if (a.style!==b.style || a.cam!==b.cam || a.explode!==b.explode || a.iso.join()!==b.iso.join()) {
      this.turned=false;
      this.aim();
    }
    if(a.sel!==b.sel) {
      if (a.sel) this.L.parts[a.sel].glow(0);
      if (b.sel) this.L.parts[b.sel].glow(.31);
    }
    if (b.style==='ink' && a.style!=='ink') this.drawInk();
  }
  drawInk() {
    const pens=Object.values(this.L.parts).map(p=>p.ink);
    const total=pens.reduce((sum,p)=>sum+p.len,0);
    glide('part.sketch',1850,t=>{
      let n=total*t;
      for(const p of pens) {p.draw(clamp(n/(p.len||1),0,1));n-=p.len;}
    });
  }
  frame(dt) {
    const {drive,demo}=this.meta;
    const s=this.s, e=this.p.e;
    if (drive && !e && !s.explode)
      this.p.angle+=dt*s.speed*drive.outputRPM*ratioOf(drive)*Math.PI/(30*drive.timeScale);
    if (demo && !e && !s.explode) this.p.angle+=dt*s.speed*tau/demo.period;
    const phase=demo?.oscillate?Math.sin(this.p.angle)*demo.oscillate:
      demo?.steps?Math.floor(this.p.angle*demo.steps/tau)*tau/demo.steps:this.p.angle;
    if(demo?.cycle && s.speed && !s.explode){
      const stroke=Math.floor(phase/Math.PI)%demo.cycle.length;
      const text=demo.cycle[stroke];
      if (this.stroke!==stroke) {
        $('readout').querySelector('.flow').textContent=text+(s.speed<1?' · عرض بطيء':'');
        this.stroke=stroke;
      }
    }
    for(const group of Object.values(this.parts)) {
      const {home,shift,id,pulse}=group.info;
      const q=pose(group.info,phase);
      group.position.copy(home).addScaledVector(shift,travel(group.info,e));
      group.position.x+=q.x/this.unit;
      group.position.y+=q.y/this.unit;
      group.rotation.z=q.rotation;
      if (pulse) this.L.parts[id].glow((s.sel===id?.31:0)+(s.speed&&!s.explode?q.light*.68:0));
    }
    this.floor.visible=s.style==='real' && !s.iso.length;
    if (this.meta.projection) {
      const {min,max}=this.bounds;
      this.floor.rotation.x=this.meta.table?0:-Math.PI/2;
      this.floor.position.set((min.x+max.x)/2,min.y-.06,(min.z+max.z)/2);
      if(this.meta.table)this.floor.position.set((min.x+max.x)/2,(min.y+max.y)/2,min.z-.045);
      if (e) this.floor.visible=false;
    } else this.floor.position.set(1.4*e,-1.53-e*1.1,0);
    this.floor.scale.set(13+17*e,this.meta.table?11:5+4*e,1);
    this.L.width.value=Math.max(.85,Math.min(1.9,this.app.space.rig.scale*.024));
    this.root.updateMatrixWorld();
    if (s.style==='plan' || s.cut) this.app.ink.dirty=true;
  }
  tags() {
    const {s,frameRect:r}=this;
    if (s.sel || !s.cut || s.explode || s.iso.length || this.turned || this.seam ||
        s.cam!=='auto' || s.style==='plan' || r.h<270 || r.w<390) return [];
    return (this.meta.labels||[]).filter(t=>this.lookOf(s,t.id)!=='off').map(t=>({
      id:t.id,html:t.text,place:t.place,tone:t.tone,note:true,hand:s.style==='ink',labelY:r.y+24,
      at:()=>{
        const p=vector(t.anchor).divideScalar(this.unit).applyMatrix4(this.root.matrixWorld);
        return this.app.space.at(p.x,p.y,p.z);
      }
    }));
  }
  columns() {return {l:0,r:this.app.W};}
  drawDims(g) {
    const s=this.s;
    if (s.style!=='plan' || s.iso.length || this.turned || !['auto','side'].includes(s.cam) || this.seam || this.p.e>.01) return;
    const {space}=this.app, {dimensions:d,projection}=this.meta,unit=this.unit;
    if (projection) {
      if(s.cam!=='auto')return;
      const [l,b,r,t]=projection,at=(x,y)=>space.at(x/unit,y/unit,0);
      if (this.meta.dimensionLine) {
        const [x1,y1,x2,y2]=this.meta.dimensionLine;
        dim(g,at(x1,y1),at(x2,y2),0,number(Math.hypot(x2-x1,y2-y1))+' mm',1,{size:13});
        return;
      }
      dim(g,at(l,t),at(r,t),-22,number(r-l)+' mm',1,{size:12});
      dim(g,at(l,b),at(l,t),-23,number(t-b),1,{size:12});
      return;
    }
    const xy=(z,y)=>space.at(z/unit,y/unit,0), a=d.gearbox-d.length,b=d.gearbox;
    const opts={size:12},h=d.height/2;
    center(g,xy(a-3.1,0),xy(b+d.extension+1,0),.76);
    dim(g,xy(a,h),xy(b,h),-20,d.length+' mm',1,opts);
    dim(g,xy(b,h),xy(b+d.extension,h),-20,d.extension+'',1,opts);
    dim(g,xy(a,-h),xy(a,h),-17,d.height+'',1,opts);
    dim(g,xy(b,-h),xy(0,-h),-21,d.gearbox+'',1,opts);
  }
  hit(x,y) {
    const {space}=this.app;
    space.ray.setFromCamera(new T.Vector2(x/space.w*2-1,1-y/space.h*2),space.cam);
    const hits=space.ray.intersectObjects(this.meshes??=Object.values(this.parts).flatMap(p=>p.children.filter(c=>c.isMesh)),false);
    let ghost=null;
    for (const h of hits) {
      const id=h.object.parent.name, look=this.lookOf(this.s,id);
      if (look==='off') continue;
      if (look==='xray') ghost??=id;
      else return id;
    }
    return ghost;
  }
  describe() {
    if(this.meta.projection) return {facts:[this.meta.ar,this.meta.headline,this.meta.detail].join('\n')};
    const {dimensions:d,drive}=this.meta;
    const values=[`${this.meta.ar} · ${d.width} × ${d.height} × ${d.length} mm · Ø${d.shaft} × ${d.extension} mm`];
    if(drive) values.push(`${drive.volts} V · ${drive.milliamps} mA · no load · ${drive.stages.map(([a,b])=>b+'/'+a).join(' × ')} = ${ratioOf(drive)}:1 · ${(drive.outputRPM*ratioOf(drive)).toFixed(1)} → ${drive.outputRPM} rpm`);
    return {facts:values.join('\n')};
  }
  controls() {
    $('machine').hidden=false;
    const row=$('drive');
    const list=document.createElement('div');
    list.id='pieces';list.hidden=true;
    row.before(list);
    const act=set=>{list.hidden=true;this.control('scene.set',set);};
    function button(host,key,label,fn) {
      const b=document.createElement('button');
      b.textContent=label;
      b.dataset.act=key;
      b.onclick=fn;
      host.append(b);
      return b;
    }
    this.buttons={};
    const add=(key,label,fn)=>{this.buttons[key]=button(row,key,label,()=>fn(this.s));};
    for (const p of this.meta.parts)
      button(list,p.id,p.ar,()=>act({sel:p.id,iso:[],...(this.meta.section.includes(p.id)?{cut:false}:{})}));
    add('choose','الأجزاء ▴',()=>{list.hidden=!list.hidden;});
    add('iso','اعزل',s=>act({iso:s.iso.length?[]:[s.sel]}));
    add('look','شفّف',s=>{const look={...s.look}; if(look[s.sel]) delete look[s.sel];else look[s.sel]='xray'; act({look});});
    add('cut','مقطع',s=>act({cut:!s.cut,iso:[],look:{}}));
    add('explode','فكّه',s=>act({explode:s.explode?0:1,speed:0,iso:[],cam:'auto'}));
    if (this.meta.drive||this.meta.demo) {
      add('run','شغّل',s=>act({speed:s.speed?0:1,explode:0}));
      add('slow','أبطأ',s=>act({speed:s.speed===.25?1:.25,explode:0}));
    }
    add('side','من الجانب',s=>act({cam:s.cam==='side'?'auto':'side'}));
    add('style','النمط',s=>act({style:STYLES[(STYLES.indexOf(s.style)+1)%4]}));
    add('undo','تراجع',()=>this.control('undo'));
  }
  updatePanel() {
    const {buttons:b,s,meta}=this;
    const selected=this.parts[s.sel]?.info;
    const set=(k,on,label)=>{
      if (!b[k]) return;
      b[k].setAttribute('aria-pressed',String(!!on));
      if(label) b[k].textContent=label;
    };
    $('part').textContent=selected?.ar||'';
    b.iso.disabled=!selected&&!s.iso.length;
    b.look.disabled=!selected;
    b.undo.disabled=!this.store.past.length;
    set('iso',s.iso.length,s.iso.length?'الكل':'اعزل');
    set('cut',s.cut,s.cut?'أغلق المقطع':'مقطع');
    set('look',s.look[s.sel],s.look[s.sel]?'أظهر':'شفّف');
    set('explode',s.explode,s.explode?'ركّبه':'فكّه');
    set('side',s.cam==='side',s.cam==='side'?'مجسّم':'من الجانب');
    set('run',s.speed,s.speed?'أوقف':'شغّل');
    set('slow',s.speed===.25,s.speed===.25?'أسرع':'أبطأ');
    b.style.textContent=NAME[s.style];
    this.stroke=null;
    const box=$('readout');
    box.replaceChildren();
    function line(key,text) {
      const el=document.createElement('div');
      el.className=key;
      el.textContent=text;
      box.append(el);
      return el;
    }
    if(meta.headline) {
      line('rpm',meta.headline).dir='ltr';
      line('measure',meta.detail);
      if(s.speed && !s.explode && meta.demo)line('flow',meta.demo.text+(s.speed<1?' · عرض بطيء':''));
    }
    const drive=meta.drive;
    if (drive) {
      const ratio=ratioOf(drive), run=s.speed&&!s.explode;
      const speeds=line('rpm',number(drive.outputRPM*ratio)+'  →  '+number(drive.outputRPM)+' rpm     ·     '+ratio+' : 1');
      speeds.dir='ltr';
      line('measure','دون حمل عند '+drive.volts+' فولت  ·  '+(run?'العرض أبطأ '+number(drive.timeScale/s.speed)+' مرة':'السرعات الاسمية'));
      if (run) {
        const flow=line('flow','+  →  الفرش  →  المبدّل  →  الملفات  →  المبدّل  →  الفرش  →  −');
        flow.dir='ltr';
        flow.setAttribute('aria-label','اتجاه التيار من الموجب عبر الفرش والمبدّل والملفات إلى السالب');
      }
    }
    if (selected) line('explain',selected.ar+' · '+selected.note);
    const last=this.frameRect;
    this.fitPanel();
    if (!this.turned && (this.frameRect.h!==last.h || this.frameRect.y!==last.y)) this.aim(.35);
  }
}
