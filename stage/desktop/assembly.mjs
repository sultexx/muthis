import {T} from '../kit.js';
import {calm} from '../core.js';
import {stage} from './preview.mjs';
import {visible} from './pulse.mjs';

// The transient assembly has its own camera so a cancelled build can leave
// an open scene, including its pose and history, completely untouched.
export class AssemblyView {
  receive(m){
    if(!m.t.startsWith('assembly.'))return false;
    if(m.t==='assembly.open')this.open(m);
    if(m.t==='assembly.close')this.close();
    if(m.t==='assembly.part'&&this.renderer)this.add(m);
    if(m.t==='assembly.picture'&&m.key===this.key)this.picture(m.key);
    return true;
  }
  open({key,title,eta,turn}){
    this.close();
    this.key=key;this.title=title;this.eta=eta;this.turn=turn;
    this.start=performance.now();this.count=0;this.bounds=new T.Box3();
    const host=this.host=document.createElement('section');
    host.className='assembly';document.body.append(host);
    const r=this.renderer=new T.WebGLRenderer({alpha:true,antialias:true});
    r.setSize(820,570,false);
    host.append(r.domElement);
    this.label=document.createElement('div');host.append(this.label);
    this.world=new T.Scene();this.root=new T.Group();
    this.world.add(this.root,new T.HemisphereLight(0xffffff,0x627384,2.1));
    const sun=new T.DirectionalLight(0xfff4da,2.1);
    sun.position.set(5,10,7);this.world.add(sun);
    this.eye=new T.PerspectiveCamera(30,820/570,.01,200);
    this.eye.position.set(0,0,12);
    this.update();
  }
  add({meshes,count,ref,received,problem}){
    if(problem){this.problem=problem;this.update();return;}
    if(!meshes?.length)return;
    const batch=new T.Group();
    for(const {position,normal,color} of meshes){
      const g=new T.BufferGeometry();
      g.setAttribute('position',new T.BufferAttribute(position,3));
      g.setAttribute('normal',new T.BufferAttribute(normal,3));
      g.computeBoundingBox();this.bounds.union(g.boundingBox);
      batch.add(new T.Mesh(g,new T.MeshPhongMaterial({color,side:T.DoubleSide,shininess:36})));
    }
    this.root.add(batch);
    this.count=count;
    // Group burst arrivals before submitting. A hundred pending lines must
    // never cause a hundred full re-renders before one screen refresh.
    if(!this.dirty){
      this.dirty=true;
      cancelAnimationFrame(this.frame);
      this.frame=requestAnimationFrame(()=>this.update());
    }
    (this.receipts??=[]).push({t:'build.line',seq:ref,received,turn:this.turn});
  }
  update(){
    cancelAnimationFrame(this.frame);
    const now=performance.now(),elapsed=now-this.start;
    const remaining=this.eta==null?0:Math.ceil((this.eta-elapsed)/1000);
    const text=[this.title,this.count+' قطعة',remaining>0?'نحو '+remaining+' ث':null,
      this.problem?'تجاوزت سطرًا · '+this.problem:null].filter(Boolean).join('   ·   ');
    if(this.label.textContent!==text)this.label.textContent=text;
    if(this.count){
      const size=this.bounds.getSize(new T.Vector3()).length();
      const scale=7.8/(size||1);
      this.root.rotation.set(.33,.79+(calm?0:elapsed*.00015),0);
      this.root.scale.setScalar(scale);
      this.root.position.copy(this.bounds.getCenter(new T.Vector3())).multiplyScalar(-scale).applyEuler(this.root.rotation);
      this.renderer.render(this.world,this.eye);
      for(const m of this.receipts?.splice(0)??[])visible(m);
      this.dirty=false;
    }
    if(!calm&&this.count)this.frame=requestAnimationFrame(()=>this.update());
  }
  picture(key){
    this.update();
    const c=document.createElement('canvas');c.width=260;c.height=180;
    c.getContext('2d').drawImage(this.renderer.domElement,0,0,260,180);
    c.toBlob(async blob=>{
      if(blob&&this.key===key)stage.action('thumbnail',{key,png:new Uint8Array(await blob.arrayBuffer())});
    },'image/png');
  }
  close(){
    cancelAnimationFrame(this.frame);
    this.dirty=false;this.receipts=[];
    this.root?.traverse(o=>{o.geometry?.dispose();o.material?.dispose();});
    this.host?.remove();this.renderer?.dispose();this.renderer?.forceContextLoss();
    this.host=this.renderer=this.world=this.key=this.root=this.problem=null;
  }
}
