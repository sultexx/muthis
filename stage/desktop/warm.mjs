import {T,looks} from '../kit.js';
import {installLines} from './lines.mjs';
import {stage} from './preview.mjs';
const tick=()=>new Promise(done=>{
  const id=requestAnimationFrame(()=>{clearTimeout(timeout);done();});
  const timeout=setTimeout(()=>{cancelAnimationFrame(id);done();},17);
});
const sleep=ms=>new Promise(done=>setTimeout(done,ms));
const materialList=o=>Array.isArray(o.material)?o.material:[o.material];
const budget=3900000;

// r172 takes its clipping count from the last render, even during compile.
// Prime that state with an empty scene, without touching the displayed buffer.
// The target scene supplies exactly the lights the real draw will use.
export class Preparation {
  constructor(space,app,models){
    Object.assign(this,{space,app,models});
    this.blank=new T.Scene();
    this.cache=new Map();
    this.uploaded=new WeakSet();
    this.serial=Promise.resolve();
    this.library=this.sample();
  }
  sample(){
    const sample=new T.Group();
    for(const side of [T.FrontSide,T.DoubleSide]){
      const g=new T.BoxGeometry();
      const mesh=new T.Mesh(g,new T.MeshStandardMaterial({side}));
      mesh.strokes={hull:g,line:new T.EdgesGeometry(g),a:new Float32Array(3),b:new Float32Array(3),e:new Float32Array(4)};
      sample.add(mesh);
    }
    sample.strokeLength=1;
    const p=looks({sample}).parts.sample;
    p.set('line');p.set('ink');
    return this.prepare(sample);
  }
  async warm(){
    for(const name of Object.keys(this.models)){
      while(this.busy)await sleep(70);
      this.step=name;
      await this.get(name);
      await tick();
    }
    await this.library;
    this.ready=performance.now();
  }
  get(name){
    if(!this.cache.has(name))this.cache.set(name,this.build(name));
    return this.cache.get(name);
  }
  async build(name){
    const drawing=['gears','engine'].includes(name)?stage.drawing(name,{}):null;
    await tick();
    const scene=new this.models[name](this.app);
    scene.build();
    if(scene.L){
      if(scene.E)scene.setStroke(68);
      installLines(scene.parts,await drawing);
      scene.L.hook.seen=()=>true;
      await this.looks(scene);
    }
    const root=this.space.models[name];
    await this.prepare(root);
    // Allocate the shadow target, index buffers and texture storage while
    // the canvas is still empty. Leave the visible drawing untouched.
    if(name==='engine'&&!this.app.scene){
      const {r,cam,scene:world}=this.space;
      this.space.place();
      const was=root.visible;
      const scissor=r.getScissor(new T.Vector4());
      const test=r.getScissorTest();
      try{
        root.visible=true;
        r.setScissor(0,0,1,1);r.setScissorTest(true);
        if(scene.L)for(const p of Object.values(scene.L.parts))p.set('real');
        r.render(world,cam);
      }finally{
        r.setScissorTest(test);r.setScissor(scissor);
        root.visible=was;
      }
    }
    return scene;
  }
  async looks(scene){
    let start=performance.now();
    for(const part of Object.values(scene.L.parts)){
      part.set('line');part.set('ink');part.set('off');
      if(performance.now()-start>5){await tick();start=performance.now();}
    }
  }
  async prepare(root){
    const {r,cam,scene}=this.space;
    const chunks=new Map(),unique=new Set(),geometries=new Set();
    root.traverse(o=>{
      if(!o.geometry||!o.material)return;
      geometries.add(o.geometry);
      for(const mat of materialList(o)){
        if(unique.has(mat))continue;
        unique.add(mat);
        const n=mat.clippingPlanes?.length||0;
        if(!chunks.has(n))chunks.set(n,[]);
        const item=o.isInstancedMesh?new T.InstancedMesh(o.geometry,mat,1):new T.Mesh(o.geometry,mat);
        chunks.get(n).push(item);
      }
    });
    const compiling=[];
    for(const [count,list] of chunks){
      while(list.length){
        const batch=new T.Group();
        batch.add(...list.splice(0,24));
        const clear=r.autoClear,planes=r.clippingPlanes;
        try {
          r.autoClear=false;
          r.clippingPlanes=Array.from({length:count},()=>new T.Plane(new T.Vector3(0,1,0),1000));
          r.render(this.blank,cam);
          compiling.push(r.compileAsync(batch,cam,scene));
        } finally {r.autoClear=clear;r.clippingPlanes=planes;}
        await tick();
      }
    }
    // Only one uploader owns a frame, including when a foreground load races
    // idle preparation. Attribute identity is shared across all four looks.
    const upload=this.serial=this.serial.then(()=>this.upload(geometries));
    this.step+=' compile';
    await Promise.all([...compiling,upload]);
    this.step+=' linked';
    while(r.info.programs.some(p=>!p.isReady()))await tick();
    for(const mat of unique){
      const program=r.properties.get(mat).currentProgram;
      if(program?.isReady()){program.getUniforms();program.getAttributes();}
    }
  }
  async upload(geometries){
    const {r,cam}=this.space;
    const dummy=new T.BufferGeometry(), mat=new T.MeshBasicMaterial({visible:false});
    const mesh=new T.Mesh(dummy,mat);
    mesh.frustumCulled=false;
    const batch=new T.Scene();batch.add(mesh);
    let bytes=0,number=0;
    const flush=async()=>{
      if(!number)return;
      await tick();
      const clear=r.autoClear;
      try {r.autoClear=false;r.render(batch,cam);}
      finally {r.autoClear=clear;}
      dummy.attributes={};
      bytes=number=0;
    };
    for(const g of geometries)for(const a of Object.values(g.attributes)){
      const key=a.data??a;
      if(this.uploaded.has(key))continue;
      const n=key.array.byteLength;
      if(n>budget)throw Error('Split large drawing attribute in the authoring tool');
      if(n+bytes>budget)await flush();
      dummy.setAttribute('stream'+number++,a);
      this.uploaded.add(key);
      bytes+=n;
    }
    await flush();
    dummy.dispose();mat.dispose();
  }
}
