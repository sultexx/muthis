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
const languages={python:'python',py:'python',c:'c',h:'c',cc:'cpp',cpp:'cpp',hpp:'cpp',js:'javascript',mjs:'javascript',cjs:'javascript',bash:'bash',sh:'bash',json:'json'};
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
  if(b.text!==undefined||item.m.open||b.steps?.length){
    const field=item.field=el('div',item.node,'source scroll');
    field.dir='ltr';
    const marks=new Set(b.marks),start=b.from??1;
    const text=lines(b.text||'');
    const rows=item.lines=text.map((value,i)=>{
      const n=start+i,row=el('div',field,'row');
      el('span',row,'number',n);el('code',row,'',value);
      if(marks.has(n))row.classList.add('marked');
      return row;
    });
    const first=rows.findIndex(r=>r.classList.contains('marked'));
    if(first>16)field.scrollTop=(first-7)*21;
    const ext=title.split('.').at(-1).toLowerCase();
    if(Object.hasOwn(languages,ext))colour(text.join('\n'),item.language=languages[ext],rows);
    el('button',item.head,'copy','نسخ');
  }
  if(b.steps?.length){
    item.node.classList.add('walk');
    const aside=item.vars=el('div',item.node,'variables scroll');aside.dir='ltr';
    const nav=el('div',item.head,'steps');nav.dir='ltr';
    el('button',nav,'prev','‹').ariaLabel='الخطوة السابقة';
    item.index=el('span',nav,'','0 / '+b.steps.length);
    el('button',nav,'next','›').ariaLabel='الخطوة التالية';
    item.print=el('pre',item.node,'output scroll');item.print.dir='ltr';item.n=0;
    if(b.err)el('pre',item.node,'err',b.err);
  }else if(b.out!=null||b.err!=null){
    const output=el('div',item.node,'output scroll');output.dir='ltr';
    item.output=[];
    for(const k of ['out','err'])if(b[k]!=null)for(const value of lines(b[k]))
      item.output.push(el('pre',output,k,value));
  }
}
function writeAt(p,element,offset=0){
  if(!element||calm)return;
  const r=element.getBoundingClientRect(),box=p.node.getBoundingClientRect();
  const y=clamp(r.bottom-3,box.top+10,box.bottom-6);
  stage.action('writing',{id:p.m.id,from:Math.min(r.left+offset,box.right-15),to:Math.min(r.right,box.right-12),y,
    box:[box.left,box.top,box.right,box.bottom]});
}
function step(p,n){
  const {steps,from=1,out}=p.m.body;
  if(!steps?.[n-1])return;
  const item=steps[n-1],previous=new Map(steps[p.n-1]?.vars);
  const row=p.lines[item.line-from];
  p.n=n;p.index.textContent=n+' / '+steps.length;
  p.current?.classList.remove('current');
  p.current=row;
  if(row){
    row.classList.add('current');
    p.field.scrollTop=Math.max(0,row.offsetTop-p.field.clientHeight*.4);
  }
  p.vars.replaceChildren();
  let changed;
  for(const [key,value] of item.vars??[]){
    const pair=el('div',p.vars);
    el('span',pair,'key',key+' = ');
    const v=el('b',pair,'',value);
    if(previous.get(key)!==value){v.className='rewritten';changed??=v;}
  }
  p.print.textContent=steps.slice(0,n).map(v=>v.out||'').join('')||(n===steps.length?out??'':'');
  p.print.scrollTop=p.print.scrollHeight;
  writeAt(p,changed??row?.lastChild);
  stage.action('paperStep',{id:p.m.id,n});
}
function append(p,m){
  const b=p.m.body,old=b.text??'',start=Math.max(0,p.lines.length-1);
  b.text=(old+(m.text??'')).slice(0,20000);
  const text=lines(b.text);
  const offset=p.lines[start].lastChild.offsetWidth;
  for(let i=start;i<text.length;i++){
    if(!p.lines[i]){
      const row=el('div',p.field,'row');
      el('span',row,'number',(b.from??1)+i);el('code',row);
      p.lines.push(row);
    }
    p.lines[i].lastChild.textContent=text[i];
  }
  // One synchronous re-tokenisation, retaining row nodes and scroll position.
  colour(text.join('\n'),p.language,p.lines);
  p.field.scrollTop=p.field.scrollHeight;
  const last=p.lines.at(-1).lastChild;
  if(!calm)last.animate([{clipPath:'inset(0 '+Math.max(0,last.offsetWidth-(text.length===start+1?offset:0))+'px 0 0)'},{clipPath:'inset(0)'}],{duration:380});
  if(m.end){p.node.classList.remove('live');p.m.open=false;}
  writeAt(p,last,text.length===start+1?offset:0);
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
  const frame=el('div',item.node,'page scroll');
  const fig=el('figure',frame,'picture');
  fig.style.aspectRatio=w+'/'+h;
  fig.style.width='100%';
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
const examples=[
  ['أشرح لك الشاشة','وش معنى هالرسالة؟'],['أحدّد لك المكان','وين زر الحفظ؟'],
  ['أقرأ من ملفك','وش يقول السؤال الثاني؟'],['أكتب لك كود','اكتب دالة تجمع رقمين'],
  ['أشغّل الكود','شغّل هالملف وورّني الناتج'],['أبحث لك','ابحث عن مواصفات هالمعالج'],
  ['أشرح الدائرة','ورّني التيار في الدائرة'],['أفكّك مجسّم','ورّني المحرّك وفكّه']
];
function guide(item){
  const list=el('ol',item.node,'guide scroll');
  for(const [action,sample] of examples){
    const li=el('li',list);el('b',li,'',action);el('span',li,'','«'+sample+'»');
  }
}
const components={code,table,image,guide};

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

  constructor(surface){
    this.surface=surface;
    surface.paperInput=(m,node)=>this.input(m,node);
    this.host=document.getElementById('papers');
    this.resize=new ResizeObserver(()=>this.layout());
    addEventListener('resize',()=>this.layout());
  }
  receive(m){
    if(['turn.start','turn.cancel','offline'].includes(m.t)){
      for(const [id,p] of this.items)if(p.m.open)this.close(id,false,true);
      if(m.t==='offline')this.closeAll();
    }
    if(m.t==='result.more'||m.t==='result.step'){
      const p=this.items.get(m.id);
      if(p?.m.open&&m.t==='result.more'){append(p,m);this.hits();visible(m);}
      if(p?.index&&m.t==='result.step'){step(p,m.n);visible(m);}
      return true;
    }
    if(m.t==='guide'){
      this.open({...m,id:-1,kind:'guide',origin:'generated',title:'وش أقدر أسوّي لك؟',body:{}});
      return true;
    }
    if(m.t==='result.close'){
      if(m.all)this.closeAll();else for(const id of m.ids||[])this.close(id,false);
      return true;
    }
    if(m.t==='result')this.open(m);
    if(m.t==='body'&&m.to==='away'){
      for(const p of this.items.values())if(!p.pin)p.manual=false;
      this.layout();
    }
    return m.t==='result';
  }
  closeAll(){for(const id of [...this.items.keys()])this.close(id,false);}
  close(id,local=true,instant=false){

    const p=this.items.get(id);
    if(p){
      if(p.url)URL.revokeObjectURL(p.url);
      this.resize.unobserve(p.node);
      this.items.delete(id);
      if(this.drag?.p===p)this.drag=null;
      if(calm||instant)p.node.remove();
      else{
        p.node.style.pointerEvents='none';
        document.body.append(p.node);
        p.node.animate([{opacity:1},{opacity:0,transform:'perspective(400px) rotateX(68deg) scale(.4)'}],{duration:175})
          .finished.then(()=>p.node.remove(),()=>p.node.remove());
      }
      this.layout();
    }
    stage.action('paperClosed',{id,local:local&&id>=0});
  }
  open(m){
    m.open=!!(m.open&&m.origin==='generated'&&m.kind==='code');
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
    node.classList.toggle('live',m.open);
    node.dataset.id=m.id;
    const head=el('div',node,'paperHead');
    const item={m,node,head,pin:false};
    const title=el('strong',head,'',m.title);title.dir='auto';
    el('button',head,'pin','ثبّت');
    el('button',head,'remove','×').ariaLabel='إغلاق';
    const ok=m.origin==='executed'&&m.body.exit===0;
    el('div',node,'origin'+(ok?' success':m.origin==='failed'||m.body.exit?' failed':''),m.kind==='guide'?'من أدوات مطحس المتاحة':proof(m));
    components[m.kind](item);
    if(m.note&&m.origin!=='failed')el('div',node,'note',m.note).dir='auto';
    const before=this.items.get(m.of);
    if(before){
      compare(before.lines,item.lines);compare(before.output,item.output);
      if(!before.pin){before.manual=false;this.items.delete(m.of);this.items.set(m.of,before);}
    }
    this.items.set(m.id,item);
    stage.action('paperOpen',{id:m.id});
    this.resize.observe(node);
    this.layout();
    if(m.open)writeAt(item,item.lines.at(-1)?.lastChild);
    if(m.restored&&m.n&&item.index)step(item,m.n);
    if(!calm&&!m.open&&m.kind!=='image')node.animate([{opacity:.4,transform:'translateY(8px) rotate(-1deg)'},{opacity:1,transform:'none'}],{duration:170});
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
      const room=free.length===1?Math.max(width,usable):width;
      const wanted=p.m.kind==='image'?Math.min(room,Math.max(width,p.m.body.w+36)):p.index?Math.min(room,700):width;
      p.node.style.width=Math.min(wanted,innerWidth-24)+'px';
      const x=two?edge+(n<0?32:free.length===1?0:n*(width+12)):edge+i*26;
      const y=n<0?Math.min(innerHeight-p.node.offsetHeight-30,370):Math.max(40,innerHeight*.16)+(two?0:i*35);
      this.move(p,x,y);
    });
    this.hits();
  }
  hits(){
    this.surface.papers=[...this.items.values()].map(p=>[p.x,p.y,p.x+p.node.offsetWidth,p.y+p.node.offsetHeight]);
    this.surface.hits();
    const items=[];
    for(const {node,m} of this.items.values())if(m.kind==='image'){
      const fig=node.querySelector('figure'),r=fig.getBoundingClientRect();
      const c=fig.parentElement.getBoundingClientRect();
      items.push({id:m.id,x:r.left,y:r.top,kx:r.width/m.body.w,ky:r.height/m.body.h,
        clip:[Math.max(r.left,c.left),Math.max(r.top,c.top),Math.min(r.right,c.right),Math.min(r.bottom,c.bottom)]});
    }
    const key=JSON.stringify(items);
    if(key!==this.lastPictures){this.lastPictures=key;stage.action('pictures',items);}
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
    if(m.kind==='dblclick'&&p?.m.kind==='image'){
      p.large=!p.large;
      p.node.style.width=Math.min(innerWidth-24,p.large?Math.max(p.node.offsetWidth*1.6,innerWidth*.68):Math.max(488,p.m.body.w+36))+'px';
      p.manual=true;this.move(p,p.x,p.y);this.hits();return true;
    }
    if(m.kind==='wheel'&&p){
      if(p.index){
        step(p,clamp(p.n+Math.sign(m.delta),1,p.m.body.steps.length));this.hits();return true;
      }
      const scroll=node.closest('.scroll')||paper.querySelector('.scroll');
      if(scroll){scroll.scrollTop+=m.delta;this.hits();}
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
        if(button.className==='prev'||button.className==='next')step(item,clamp(item.n+(button.className==='prev'?-1:1),1,item.m.body.steps.length));
        if(button.className==='pin'){item.pin=!item.pin;button.textContent=item.pin?'حرّر':'ثبّت';}
        if(button.className==='copy'&&m.trusted)stage.action('copy',{id});
      }else if(!button&&Math.min(m.x,m.y,innerWidth-m.x,innerHeight-m.y)<5)this.close(id);
    }
    return true;
  }
}
