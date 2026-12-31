import {stage} from './preview.mjs';
import {visible} from './pulse.mjs';
import {failure} from './tools.mjs';
import {calm,clamp} from '../core.js';

function el(tag,host,cls,text){
  const node=document.createElement(tag);
  if(cls)node.className=cls;
  if(text!=null)node.textContent=text;
  host.append(node);
  return node;
}
const languages={py:'python',c:'c',h:'c',cc:'cpp',cpp:'cpp',hpp:'cpp',js:'javascript',mjs:'javascript',cjs:'javascript',bash:'bash',sh:'bash',json:'json'};
const sources={executed:'شغّلته',calculated:'حسبته',extracted:'من ملفك',generated:'كتبته أنا، ما انشغّل',predicted:'توقّع، ما انشغّل',failed:'ما اشتغل'};
const lines=text=>text.replace(/\n$/,'').split('\n');
function proof(m){
  let s=sources[m.origin];
  if(m.origin==='executed'){
    if(m.ms!=null)s+=' · '+(m.ms/1000)+' ث';
    if(m.body.exit!=null&&m.body.exit!==0)s+=' · وقف بخطأ';
  }
  if(m.origin==='failed')s+=' · '+failure(m.note);
  return s;
}
// Preserve real line breaks even when a comment or a string spans rows.
function colour(text,lang,rows){
  if(!lang||!globalThis.Prism?.languages[lang])return;
  let i=0;
  for(const row of rows)row.lastChild.replaceChildren();
  function emit(value,style=''){
    if(Array.isArray(value)){for(const v of value)emit(v,style);return;}
    if(typeof value!=='string'){emit(value.content,value.type);return;}
    const parts=value.split('\n');
    for(let j=0;j<parts.length;j++){
      if(j)i++;
      if(parts[j]&&rows[i])el('span',rows[i].lastChild,style?'token '+style:'',parts[j]);
    }
  }
  emit(Prism.tokenize(text,Prism.languages[lang]));
}
function code(item){
  const {body:b,title}=item.m;
  if(b.text!==undefined){
    const field=el('div',item.node,'source scroll');
    field.dir='ltr';
    const marks=new Set(b.marks),start=b.from??1;
    const text=lines(b.text);
    const rows=item.lines=text.map((value,i)=>{
      const n=start+i,row=el('div',field,'row');
      el('span',row,'number',n);el('code',row,'',value);
      if(marks.has(n))row.classList.add('marked');
      return row;
    });
    const first=rows.findIndex(r=>r.classList.contains('marked'));
    if(first>16)field.scrollTop=(first-7)*21;
    const ext=title.split('.').at(-1).toLowerCase();
    if(Object.hasOwn(languages,ext))colour(text.join('\n'),languages[ext],rows);
    el('button',item.head,'copy','نسخ');
  }
  if(b.out!=null||b.err!=null){
    const output=el('div',item.node,'output scroll');output.dir='ltr';
    item.output=[];
    for(const k of ['out','err'])if(b[k]!=null)for(const value of lines(b[k]))
      item.output.push(el('pre',output,k,value));
  }
}
function table(item){
  const {head,rows}=item.m.body;
  const field=el('div',item.node,'grid scroll');
  const tab=el('table',field);
  const add=(host,row,tag)=>{
    const tr=el('tr',host);
    for(const value of row){
      const cell=el(tag,tr,'',value);
      cell.dir=/^[\u0600-\u06ff]/.test(value)?'rtl':'ltr';
    }
  };
  if(head)add(el('thead',tab),head,'th');
  const body=el('tbody',tab);
  for(const row of rows)add(body,row,'td');
}
function image(item){
  const {data,w,h,box}=item.m.body;
  const bytes=Uint8Array.fromBase64(data);
  const type=bytes[0]===137?'image/png':bytes[0]===255?'image/jpeg':'image/webp';
  const fig=el('figure',item.node,'picture');
  fig.style.aspectRatio=w+'/'+h;
  fig.style.width='min(100%, '+w+'px, '+(43*w/h)+'vh)';
  const img=el('img',fig);
  img.alt=item.m.title;
  const url=item.url=URL.createObjectURL(new Blob([bytes],{type}));
  img.onload=img.onerror=()=>{URL.revokeObjectURL(url);item.url=null;};
  img.src=url;
  if(box){
    const [l,t,r,b]=box;
    const ring=el('i',fig,'ring');
    Object.assign(ring.style,{left:l/w*100+'%',top:t/h*100+'%',width:(r-l)/w*100+'%',height:(b-t)/h*100+'%'});
  }
}
const components={code,table,image};

// Mark both sides, preserving a common suffix after an insertion or deletion.
function compare(a=[],b=[]){
  const value=r=>r.querySelector('code')?.textContent??r.textContent;
  const x=a.map(value),y=b.map(value);
  let start=0,hi=x.length,end=y.length;
  while(start<hi&&start<end&&x[start]===y[start])start++;
  while(start<hi&&start<end&&x[hi-1]===y[end-1]){hi--;end--;}
  for(let i=start;i<hi;i++)if(hi!==end||x[i]!==y[i])a[i].classList.add('changed');
  for(let i=start;i<end;i++)if(hi!==end||x[i]!==y[i])b[i].classList.add('changed');
  if(start>16)for(const r of [a[start],b[start]])if(r)r.parentElement.scrollTop=(start-7)*21;
}

export class Papers{
  items=new Map();
  held=new Map();
  cues=new Map();
  constructor(surface){
    this.surface=surface;
    surface.paperInput=(m,node)=>this.input(m,node);
    this.host=document.getElementById('papers');
    this.resize=new ResizeObserver(()=>this.layout());
    addEventListener('resize',()=>this.layout());
  }
  receive(m){
    if(['turn.start','turn.cancel','offline'].includes(m.t)){
      this.cues.clear();this.speech=null;
      for(const id of [...this.held.keys()])this.close(id,false);
      if(m.t==='offline')this.closeAll();
    }
    if(m.t==='result.close'){
      if(m.all)this.closeAll();else for(const id of m.ids||[])this.close(id,false);
      return true;
    }
    if(m.t==='state'&&m.value==='speaking'&&this.speech==null)this.speech=performance.now();
    if(m.t==='say')this.cues.set(m.id,m.at_ms);
    if(m.t==='result'){
      if(m.say!=null&&!m.restored)this.held.set(m.id,{m});
      else this.open(m);
    }
    if(['state','result','say'].includes(m.t)&&this.speech!=null)for(const [id,entry] of this.held){
      const cue=this.cues.get(entry.m.say);
      if(cue==null||entry.timer)continue;
      entry.timer=setTimeout(()=>{
        this.held.delete(id);this.open(entry.m);
      },Math.max(0,this.speech+cue-performance.now()));
    }
    if(m.t==='body'&&m.to==='away'){
      for(const p of this.items.values())if(!p.pin)p.manual=false;
      this.layout();
    }
    return m.t==='result';
  }
  closeAll(){for(const id of [...this.items.keys(),...this.held.keys()])this.close(id,false);}
  close(id,local=true){
    clearTimeout(this.held.get(id)?.timer);this.held.delete(id);
    const p=this.items.get(id);
    if(p){
      if(p.url)URL.revokeObjectURL(p.url);
      this.resize.unobserve(p.node);
      this.items.delete(id);
      if(calm)p.node.remove();
      else{
        p.node.style.pointerEvents='none';
        document.body.append(p.node);
        p.node.animate([{opacity:1},{opacity:0,transform:'perspective(400px) rotateX(68deg) scale(.4)'}],{duration:175})
          .finished.then(()=>p.node.remove(),()=>p.node.remove());
      }
      this.layout();
    }
    stage.action('paperClosed',{id,local});
  }
  open(m){
    if(this.items.has(m.id)){
      const old=this.items.get(m.id);
      this.resize.unobserve(old.node);old.node.remove();this.items.delete(m.id);
      if(old.url)URL.revokeObjectURL(old.url);
    }
    if(this.items.size>=3){
      const oldest=[...this.items.values()].find(p=>!p.pin);
      if(!oldest){stage.action('paperClosed',{id:m.id,local:true});return;}
      this.close(oldest.m.id);
    }
    const node=el('article',this.host,'paper');
    node.dataset.id=m.id;
    const head=el('div',node,'paperHead');
    const item={m,node,head,pin:false};
    const title=el('strong',head,'',m.title);title.dir='auto';
    el('button',head,'pin','ثبّت');
    el('button',head,'remove','×').ariaLabel='إغلاق';
    const ok=m.origin==='executed'&&m.body.exit===0;
    el('div',node,'origin'+(ok?' success':m.origin==='failed'||m.body.exit?' failed':''),proof(m));
    components[m.kind](item);
    if(m.note&&m.origin!=='failed')el('div',node,'note',m.note).dir='auto';
    const before=this.items.get(m.of);
    if(before){
      compare(before.lines,item.lines);compare(before.output,item.output);
      if(!before.pin){before.manual=false;this.items.delete(m.of);this.items.set(m.of,before);}
    }
    this.items.set(m.id,item);
    this.resize.observe(node);
    this.layout();
    if(!calm)node.animate([{opacity:.4,transform:'translateY(8px) rotate(-1deg)'},{opacity:1,transform:'none'}],{duration:170});
    if(!m.restored)visible(m);
  }
  move(p,x,y){
    p.x=clamp(x,6,innerWidth-p.node.offsetWidth-6);p.y=clamp(y,6,innerHeight-p.node.offsetHeight-6);
    Object.assign(p.node.style,{left:p.x+'px',top:p.y+'px'});
  }
  layout(){
    const items=[...this.items.values()];
    const free=items.filter(p=>!p.pin&&!p.manual);
    const s=this.surface,left=s.scene&&s.x<innerWidth/2;
    const edge=s.scene?(left?s.x+s.w*s.scale+14:12):14;
    const usable=s.scene?(left?innerWidth-edge-12:s.x-24):innerWidth-28;
    const width=clamp((usable-16)/2,336,488);
    const two=usable>=width*2+12;
    free.forEach((p,i)=>{
      const n=i-(free.length-2);
      p.node.style.width=Math.min(width,innerWidth-24)+'px';
      const x=two?edge+(n<0?32:free.length===1?0:n*(width+12)):edge+i*26;
      const y=n<0?Math.min(innerHeight-p.node.offsetHeight-30,370):Math.max(40,innerHeight*.16)+(two?0:i*35);
      this.move(p,x,y);
    });
    this.hits();
  }
  hits(){
    this.surface.papers=[...this.items.values()].map(p=>[p.x,p.y,p.x+p.node.offsetWidth,p.y+p.node.offsetHeight]);
    this.surface.hits();
  }
  input(m,node){
    const paper=node?.closest('.paper');
    const p=this.items.get(Number(paper?.dataset.id));
    if(!m.kind){
      for(const item of this.items.values()){
        item.node.classList.toggle('over',p===item);
        item.node.style.zIndex=p===item?'4':'';
      }
      return !!p;
    }
    if(m.kind==='pointerdown'&&p)this.drag={p,dx:m.x-p.x,dy:m.y-p.y,button:node.closest('button'),start:[m.x,m.y]};
    if(m.kind==='wheel'&&p){
      const scroll=node.closest('.scroll')||paper.querySelector('.scroll');
      if(scroll)scroll.scrollTop+=m.delta;
      return true;
    }
    if(!this.drag)return !!p;
    const {p:item,button,dx,dy,start}=this.drag;
    if(m.kind==='pointermove'&&!button){
      item.manual=true;this.move(item,m.x-dx,m.y-dy);this.hits();
    }
    if(m.kind==='pointercancel')this.drag=null;
    if(m.kind==='pointerup'){
      this.drag=null;
      const {id}=item.m;
      if(button&&button===node?.closest('button')&&Math.hypot(m.x-start[0],m.y-start[1])<6){
        if(button.className==='remove')this.close(id);
        if(button.className==='pin'){item.pin=!item.pin;button.textContent=item.pin?'حرّر':'ثبّت';}
        if(button.className==='copy'&&m.trusted)stage.action('copy',{id});
      }else if(!button&&Math.min(m.x,m.y,innerWidth-m.x,innerHeight-m.y)<5)this.close(id);
    }
    return true;
  }
}
