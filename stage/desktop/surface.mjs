import {T} from '../kit.js';
import {NAME,STYLES} from '../styles.js';
import {clamp,calm} from '../core.js';
import {stage} from './preview.mjs';
const $=id=>document.getElementById(id);
const rect=el=>{const b=el.getBoundingClientRect();return [b.left,b.top,b.right,b.bottom];};
const inside=([l,t,r,b],x,y)=>x>=l&&y>=t&&x<r&&y<b;
const area=([l,t,r,b],[x,y,u,v])=>Math.max(0,Math.min(r,u)-Math.max(l,x))*Math.max(0,Math.min(b,v)-Math.max(t,y));
export class Surface {
  constructor(app,control,gesture){
    this.app=app;this.gesture=gesture;this.control=control;
    this.el=$('object');this.bar=$('controls');
    this.el.hidden=true;
    document.documentElement.classList.add('desktop');
    this.boxes=[];this.avoid=[];this.papers=[];this.x=this.y=0;this.scale=1;
    this.observer=new ResizeObserver(()=>this.hits());
    this.observer.observe(this.bar);
  }
  size(){
    this.w=Math.floor(Math.min(.45*innerWidth,.86*innerHeight));
    this.h=Math.floor(Math.min(.72*innerHeight,this.w*1.06));
    this.el.style.width=this.w+'px';this.el.style.height=this.h+'px';
    if(this.scene)this.place();
    return [this.w,this.h];
  }
  position(x,y){
    const w=this.w*this.scale,h=this.h*this.scale;
    this.x=clamp(x,0,Math.max(0,innerWidth-w));
    this.y=clamp(y,0,Math.max(0,innerHeight-h-46));
    this.el.style.transform='translate('+this.x+'px,'+this.y+'px) scale('+this.scale+')';
    this.hits();
    stage.action('pose',{x:this.x,y:this.y,scale:this.scale,pin:this.pin,view:this.app.space.rig.g});
  }
  place(){
    if(this.pin)return this.position(this.x,this.y);
    const w=this.w*this.scale,h=this.h*this.scale;
    const available=innerHeight-h-56;
    const choices=[];
    const obstacles=[...this.avoid,...this.papers];
    if(this.pointer){
      const {x,y}=this.pointer;
      obstacles.push([x-90,y-90,x+90,y+90]);
    }
    for(const x of [22,innerWidth-w-22])for(const y of [available*.46,12,available-6]){
      const b=[x,y,x+w,y+h+42];
      const cost=obstacles.reduce((s,r)=>s+area(b,r),0);
      choices.push({x,y,cost});
    }
    const best=choices.sort((a,b)=>a.cost-b.cost)[0];
    this.position(best.x,best.y);
  }
  open(scene,restore){
    this.scene=scene;
    this.pin=!!restore?.pin;
    this.scale=restore?.scale??1;
    this.bar.hidden=true;this.bar.replaceChildren();
    if(restore){
      this.position(restore.x,restore.y);
      this.app.space.rig.jump(restore.view);
    }else this.place();
    this.el.hidden=false;
    this.update();
    if(!calm&&!restore)this.el.animate([
      {opacity:.3,clipPath:'circle(9px at 50% 53%)'},
      {opacity:1,clipPath:'circle(75% at 50% 50%)'}
    ],{duration:225,easing:'cubic-bezier(.2,.75,.26,1)'});
    this.project(true);
  }
  close(exit){
    const node=this.el;
    this.scene=null;this.drag=null;this.boxes=[];
    clearTimeout(this.hover);this.hover=null;
    this.bar.hidden=true;
    this.hits();
    const hide=()=>{if(!this.scene)node.hidden=true;};
    if(exit&&!node.hidden&&!calm){
      node.animate([{clipPath:'circle(75%)'},{clipPath:'circle(3px)',opacity:0}],{duration:165}).finished.then(hide,hide);
    }else hide();
  }
  update(){
    if(!this.scene)return;
    const {s,name,store}=this.scene;
    const paper=s.style==='plan'||['circuit','rc','cpu'].includes(name);
    this.el.dataset.paper=String(paper);
    this.el.dataset.style=s.style;
    const set=patch=>this.control('scene.set',patch);
    const entries=[
      ['run',s.speed||s.run||s.flow?'أوقف':'شغّل',()=>set(store.schema.speed?{speed:s.speed?0:1,explode:0}:store.schema.run?{run:!s.run}:{flow:!s.flow}),store.schema.speed||store.schema.flow||store.schema.run],
      ['explode',s.explode?'ركّب':'فكّ',()=>set({explode:s.explode?0:1,speed:0,iso:[]}),store.schema.explode],
      ['cut',s.cut||s.iso?.length?'كامل':'مقطع',()=>set(store.schema.cut?{cut:!s.cut,iso:[],look:{}}:
        {iso:s.iso.length?[]:Object.keys(this.scene.parts).filter(k=>!['case','cylinder','head','base'].includes(k))}),store.schema.cut||store.schema.iso],
      ['style',NAME[s.style],()=>set({style:STYLES[(STYLES.indexOf(s.style)+1)%4]}),true],
      ['parts','الأجزاء',()=>{this.menu.hidden=!this.menu.hidden;this.hits();},!!store.schema.sel||!!store.schema.step],
      ['pin',this.pin?'حرّر':'ثبّت',()=>{this.pin=!this.pin;this.position(this.x,this.y);this.update();},true],
      ['close','×',()=>stage.action('close'),true]
    ];
    const button=(key,label,fn)=>{
      const b=document.createElement('button');b.dataset.key=key;b.textContent=label;b.onclick=fn;
      return b;
    };
    this.menu=document.createElement('div');this.menu.hidden=true;
    this.menu.className='choices';
    this.bar.replaceChildren(...entries.filter(r=>r[3]).map(r=>button(...r)),this.menu);
    for(const k of store.schema.sel?.ids||[]){
      this.menu.append(button(k,this.scene.parts?.[k]?.info.ar||k,()=>set({sel:k,iso:[]})));
    }
    for(const k of ['iso','look','slow','side','undo']){
      const b=this.scene.buttons?.[k];
      if(b)this.menu.append(button(k,b.textContent,()=>b.click()));
    }
    if(store.schema.step){
      const [lo,hi]=store.schema.step.num;
      for(let n=lo;n<=hi;n++)this.menu.append(button('step',String(n),()=>set({step:n})));
    }
    if(!this.scene.buttons)this.menu.append(button('undo','تراجع',()=>this.control('undo')));
    this.hits();
  }
  project(force=false){
    if(!this.scene)return;
    const now=performance.now();
    if(!force&&now-this.last<65)return;
    this.last=now;
    const boxes=[];
    if(this.el.dataset.paper==='true')boxes.push([10,14,this.w-10,this.h-12]);
    else{
      const {space}=this.app;
      const v=new T.Vector3();
      for(const [id,part] of Object.entries(this.scene.parts)){
        if(this.scene.lookOf(this.scene.s,id)==='off')continue;
        if(!part.extent){
          const b=part.extent=new T.Box3();
          part.updateWorldMatrix(true,true);
          const inv=part.matrixWorld.clone().invert();
          part.traverse(o=>{
            if(!o.isMesh||o.userData.skip)return;
            const g=o.geometry;
            if(!g.boundingBox)g.computeBoundingBox();
            b.union(g.boundingBox.clone().applyMatrix4(new T.Matrix4().multiplyMatrices(inv,o.matrixWorld)));
          });
        }
        const {min,max}=part.extent;
        let l=Infinity,t=Infinity,r=-Infinity,b=-Infinity;
        for(let i=0;i<8;i++){
          v.set((i&1?max:min).x,(i&2?max:min).y,(i&4?max:min).z).applyMatrix4(part.matrixWorld);
          const [x,y]=space.at(v.x,v.y,v.z);
          l=Math.min(l,x);r=Math.max(r,x);t=Math.min(t,y);b=Math.max(b,y);
        }
        if(l<this.w&&r>0&&t<this.h&&b>0)boxes.push([Math.max(l,0),Math.max(t,0),Math.min(r,this.w),Math.min(b,this.h)]);
      }
    }
    this.boxes=boxes;this.hits();
  }
  hits(){
    const boxes=[...this.papers];
    if(this.scene){
      for(const box of this.boxes)boxes.push(box.map((v,i)=>Math.round(v*this.scale+(i%2?this.y:this.x))));
      if(!this.bar.hidden){
        const b=rect(this.bar);
        boxes.push(b);
        if(!this.menu.hidden)boxes.push(rect(this.menu));
      }
    }
    const key=JSON.stringify(boxes);
    if(this.key!==key){this.key=key;stage.action('hits',boxes);}
  }
  handle(m){
    if(m.t==='anchor'){
      if(m.to==='away'){
        this.avoid.push([m.x*innerWidth-75,m.y*innerHeight-75,m.x*innerWidth+75,m.y*innerHeight+75]);
        if(this.scene&&!this.pin)this.place();
      }
      return true;
    }
    if(m.t==='obstacles'){this.avoid=m.boxes;if(this.scene&&!this.pin&&!this.drag)this.place();return true;}
    if(m.t==='origin'){this.origin=m;return true;}
    if(m.t==='body'&&m.to==='away'&&this.scene&&!this.pin)this.place();
    if(m.t!=='cursor'&&m.t!=='input')return false;
    const {x,y,kind}=m;
    if(!kind)this.pointer=m;
    const px=(x-this.x)/this.scale,py=(y-this.y)/this.scale;
    const node=document.elementFromPoint(x,y);
    if(!this.drag&&this.paperInput?.(m,node))return true;
    if(!this.scene)return true;
    const on=this.boxes.some(b=>inside(b,px,py));
    if(!kind){
      if(this.drag)return true;
      const near=inside([this.x,this.y,this.x+this.w*this.scale,this.y+this.h*this.scale+46],x,y);
      if(!near||this.bar.hidden){
        clearTimeout(this.hover);
        this.hover=null;
      }
      if(on&&this.bar.hidden)this.hover=setTimeout(()=>{this.bar.hidden=false;this.hits();},150);
      if(!near&&!this.bar.hidden){this.bar.hidden=true;this.menu.hidden=true;this.hits();}
      this.gesture('hover',on?[px,py]:null);
      return true;
    }
    if(kind==='wheel'){
      if(node?.closest('.choices'))this.menu.scrollTop+=m.delta;
      else{
        const scale=clamp(this.scale*Math.exp(-m.delta*.001),.5,1);
        if(scale===this.scale)this.gesture('zoom',m.delta);
        else{this.scale=scale;this.position(x-px*scale,y-py*scale);}
      }
    }else if(kind==='dblclick')this.gesture('reset');
    else if(kind==='pointerdown'){
      this.drag={x,y,startX:x,startY:y,move:m.button===2,button:node?.closest('button')};
    }else if(this.drag){
      const d=this.drag,dx=x-d.x,dy=y-d.y;
      if(kind==='pointermove'){
        d.x=x;d.y=y;
        if(!d.button){
          if(d.move)this.position(this.x+dx,this.y+dy);
          else this.gesture('rotate',dx,dy);
        }
      }else{
        this.drag=null;
        if(kind==='pointerup'&&Math.hypot(x-d.startX,y-d.startY)<5){
          if(d.button)d.button.click();
          else if(!d.move)this.gesture('pick',px,py);
        }
        this.position(this.x,this.y);
      }
    }
    return true;
  }
}
