import {Assembly,fact,lathe,tau,pi,polar,extrude,hole,T} from '../make.mjs';
// The two teaching splits pass through the groove centres so the balls
// can be released axially without passing through the race shoulders.
const a=new Assembly(import.meta.url,{
  ar:'محمل كروي',aliases:['رولمان بلي','بلية','608','رمان بلي','ball bearing'],
  projection:[-11,-11,11,11],section:['front','cage'],
  headline:'608    ·    Ø 8 × Ø 22 × 7 mm',detail:'الحلقة الداخلية تدور والخارجية ثابتة',
  demo:{period:3,text:'يدور القفص أبطأ من الحلقة الداخلية وتتدحرج الكرات في المجرى'},
  facts:[fact('https://www.skf.com/productcatalogue?designation=608%2FC3','Dimensions','608 single row deep groove bearing, 8 mm bore, 22 mm diameter, 7 mm wide. Internal track and teaching split illustrative.')],
  labels:[{id:'inner',text:'الحلقة الداخلية',anchor:[-4,2.5,.05],place:'left',tone:'#0f9c92'},
    {id:'ball1',text:'الكرات',anchor:[7.5,0,0],place:'right',tone:'#f2380a'}]});
const pitch=7.5,r=1.89,rate=(pitch-r)/(2*pitch);
a.meta.joints.push({from:'inner',to:'cage',ratio:rate});
for(const [sign,front] of [[1,true],[-1,false]]){
  const race=a.part(front?'front':'outer',front?'كتف الحلقة الخارجية':'المجرى الخارجي','يسند الكرات ويحمّل الهيكل القوة الشعاعية.','Bearing steel',[0,0,sign*10],{density:.15});
  const inner=a.part(front?'lip':'inner',front?'كتف الحلقة الداخلية':'المجرى الداخلي','ينقل الحمل من المحور إلى الكرات.','Bearing steel',[0,0,sign*6],{ratio:1});
  if(front)a.meta.section.push('lip');
  for(const [b,s,edge,key] of [[race,1,11,'steel'],[inner,-1,4,'chrome']]){
    const p=[[edge-.12*s,0],[edge,.15],[edge,3.25],[edge-.25*s,3.5],[pitch+s*1.57,3.5],[pitch+s*1.37,3.32],[pitch+s*1.37,1.48]];
    for(let i=0;i<=9;i++){const t=pi/4*(1-i/9);p.push([pitch+s*1.937*Math.cos(t),1.937*Math.sin(t)]);}
    p.push(p[0]);
    b.add(key,lathe(p.map(([x,z])=>[x,sign*(.012+z*.9965)]),80));
    b.tube('iron',0,0,sign*3.496,.5*(edge+pitch+s*1.57)+.06,.012,.5*(edge+pitch+s*1.57),0,72);
  }
  const cage=a.part(front?'cage':'retainer',front?'قفص الكرات':'ظهر القفص','يحافظ على مسافة متساوية بين الكرات.','Stamped brass',[0,0,sign*16],{ratio:rate});
  for(let i=0;i<7;i++){
    const t=(i+.5)*tau/7,[x,y]=polar(pitch,t);
    cage.box('brass',x,y,sign>0?.05:-1.71,2.18,1.8,1.66,.32,.08,t);
    cage.tube('chrome',x,y,sign>0?1.72:-1.89,.48,.17,0,.04,12);
    const pts=[];
    for(let j=0;j<=16;j++) {
      const u=(j/16-.5)*tau/7;
      pts.push([...polar(pitch,i*tau/7+u),sign*(1.49+.69*Math.cos(7*u/2))]);
    }
    cage.wire('brass',pts,.155,23,7);
  }
}
for(let i=0;i<7;i++){
  const [x,y]=polar(pitch,i*tau/7);
  const b=a.part('ball'+(i+1),'كرة '+(i+1),'تتدحرج بين المجرَيَين لتقليل الاحتكاك.','Polished bearing steel',[0,0,0],
    {pivot:[x,y,0],orbit:{rate},ratio:-(pitch-r)/(2*r),tint:'#55dacf'});
  b.ball('chrome',x,y,0,r,27);
}
await a.save();
