import {T,looks} from '../kit.js';
import {installLines} from './lines.mjs';
import {stage} from './preview.mjs';
const tick=()=>new Promise(requestAnimationFrame);
const sleep=ms=>new Promise(done=>setTimeout(done,ms));
const materialList=o=>Array.isArray(o.material)?o.material:[o.material];
const budget=3200000;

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
    return Promise.all([this.prepare(sample),this.depth()]);
  }
  async depth(){
    // Shadow passes target a linear framebuffer. The CPU uses instanced
    // ceramic capacitors and textured logic blocks, both absent on the engine.
    const {r,cam,scene}=this.space, target=new T.WebGLRenderTarget(1,1);
    const previous=r.getRenderTarget(),planes=r.clippingPlanes;
    const group=new T.Group(),g=new T.BoxGeometry();
    const material=map=>new T.MeshDepthMaterial({depthPacking:T.RGBADepthPacking,side:T.BackSide,map});
    group.add(new T.InstancedMesh(g,material(null),1),new T.Mesh(g,material(new T.Texture())));
    this.depthTemplates=group;
    let ready;
    try {
      r.setRenderTarget(target);
      r.clippingPlanes=[];
      r.render(this.blank,cam);
      ready=r.compileAsync(group,cam,scene);
    } finally {
      r.setRenderTarget(previous);
      r.clippingPlanes=planes;
      target.dispose();
    }
    await ready;
  }
  async warm(){
    await Promise.all([document.fonts.load('500 14px "Readex Pro"','عربي ABC'),document.fonts.load('700 18px "Playpen Sans Arabic"','حبر')]);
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
    // The resistor coils depend on the initial values. Upload the actual
    // first set, before the board can replace the prepared geometries.
    if(name==='circuit')scene.b.values(scene.s);
    if(scene.L){
      if(scene.E)scene.setStroke(68);
      scene.defaultDrawing=await drawing;
      installLines(scene.parts,scene.defaultDrawing);
      scene.L.hook.seen=()=>true;
      await this.looks(scene);
      // Prepare pick bounds off the first frame, in the same slices as the looks.
      for(const part of Object.values(scene.parts)){
        part.traverse(o=>{
          if(o.isMesh&&!o.userData.skip&&!o.geometry.boundingBox)o.geometry.computeBoundingBox();
        });
        await tick();
      }
    }
    const root=this.space.models[name];
    await this.prepare(root);
    // Allocate the shadow target, index buffers and texture storage while
    // the canvas is still empty. Leave the visible drawing untouched.
    if((scene.L||name==='cpu'||name==='circuit')&&!this.app.scene){
      const {r,cam,scene:world}=this.space;
      // The default camera looks at a corner. Aim at the real assembly
      // before warming so frustum culling cannot skip its materials.
      const oldView={...this.space.rig.g};
      scene.E?.pose(.7,0);
      scene.aim(0,true);
      this.space.place();
      const was=root.visible;
      const scissor=r.getScissor(new T.Vector4());
      const test=r.getScissorTest();
      try{
        root.visible=true;
        r.setScissorTest(false);
        if(scene.L){
          for(const style of ['real','ink','line','xray']){
            for(const p of Object.values(scene.L.parts))p.set(style);
            r.render(world,cam);
          }
          for(const p of Object.values(scene.L.parts))p.set('off');
        }else{
          // Compiling shaders alone leaves the first solid draw to allocate
          // texture and index storage on the shared display path.
          if(name==='cpu'){
            scene.c.lit={};scene.c.wear('solid');
          }else scene.b.wear('real');
          scene.frame(0);
          r.render(world,cam);
        }
      }finally{
        r.setScissorTest(test);r.setScissor(scissor);
        root.visible=was;
        this.space.rig.jump(oldView);
        this.space.place();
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
    const chunks=new Map(),unique=new Set(),variants=new Set(),geometries=new Set();
    root.traverse(o=>{
      if(!o.geometry||!o.material)return;
      geometries.add(o.geometry);
      for(const mat of materialList(o)){
        const variant=mat.id+'/'+(o.isInstancedMesh?o.instanceColor?'colour':'instance':'plain');
        if(variants.has(variant))continue;
        variants.add(variant);
        unique.add(mat);
        const n=mat.clippingPlanes?.length||0;
        if(!chunks.has(n))chunks.set(n,[]);
        const item=o.isInstancedMesh?new T.InstancedMesh(o.geometry,mat,1):new T.Mesh(o.geometry,mat);
        if(o.instanceColor)item.instanceColor=o.instanceColor;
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
    // Separate the final attributes from the index uploads on the first draw.
    await tick();
    dummy.dispose();mat.dispose();
  }
}
