import {Assembly,fact,pi,tau,lathe,shell,polar,poly,extrude} from '../make.mjs';
const a=new Assembly(import.meta.url,{
  ar:'خلية ليثيوم 18650',aliases:['بطارية ليثيوم','بطارية أسطوانية','18650','Li-ion','NCR18650B'],
  projection:[-32.65,-9.25,32.65,9.25],section:['sleeve','foil'],
  headline:'18650    ·    Ø 18.5 × 65.3 mm    ·    3.6 V',
  detail:'مقطع توضيحي للخلية المغلقة · لا تفكّك بطارية حقيقية',
  demo:{period:3,text:'أثناء التفريغ تنتقل الأيونات داخليًا من السالب إلى الموجب'},
  labels:[{id:'roll',text:'لفائف الأقطاب',anchor:[-7,1.5,5],place:'left',tone:'#0f9c92'},
    {id:'vent',text:'صمام الأمان',anchor:[29,2,4],place:'right',tone:'#f2380a'}],
  facts:[fact('https://static.rapidonline.com/pdf/12-5774_v1.pdf#page=2',2,'NCR18650B sleeve diameter 18.5 mm, height 65.3 mm, nominal 3.6 V.'),
    fact('https://www.energy.gov/cmei/ammto/breaking-it-down-next-generation-batteries','Battery components','Electrodes, separator and current collectors. The winding count and section are schematic.')]
});
function ring(b,key,x,width,r,bore=0){
  const k=.075;
  b.add(key,lathe([[bore,k],[bore+k,0],[r-k,0],[r,k],[r,width-k],[r-k,width],[bore+k,width],[bore,width-k],[bore,k]],64).rotateY(pi/2),x);
}
for(const sign of [-1,1]){
  const front=sign===1,lo=front?pi/2:-pi/2;
  const b=a.part(front?'sleeve':'can',front?'الغلاف العازل':'العلبة الفولاذية','يعزل الغلاف الخارجي الجدار المعدني عن الأجسام المجاورة.','Insulated steel can',[0,0,front?29:-15],{density:.08});
  for(const [key,r0,r1] of [['mint',9.11,9.25],['steel',8.77,9.09]])
    b.add(key,shell(lo+.003,lo+pi-.003,r0,r1,61.6,48).rotateY(pi/2),-31.29);
  for(const x of [26.8,27.6])b.add('teal',shell(lo+.003,lo+pi-.003,9.23,9.26,.45,48).rotateY(pi/2),x);
}
// A continuous winding with a stepped demonstration cut exposing the individual foils.
const roll=a.part('roll','لفائف الأقطاب','تزيد مساحة التبادل بين مادتي القطبين داخل الخلية.','Graphite, copper, cathode, aluminium',[0,0,0],{density:.011,pulse:[0,.4]});
const foil=a.part('foil','الفاصل والرقائق','يمنع الفاصل تلامس القطبين ويسمح بمرور الأيونات.','Porous separator, aluminium and copper',[0,0,15],{density:.009});
for(const [body,i,start,end] of [[roll,0,-1.95,1.95],[foil,1,1.956,tau-1.956]]){
  for(const [j,key] of ['copper','carbon','white','steel','navy','resin'].entries()){
    for(let k=0;k<7;k++){
      const p=[],n=34;
      for(const t of [0,1])for(let l=0;l<=n;l++){
        const angle=start+(end-start)*(t?n-l:l)/n;
        p.push(polar(1.85+.892*(k+angle/tau)+j*.147+t*.144,angle));
      }
      body.add(key,extrude(poly(p),56-j*.45).rotateY(pi/2),-29.7+j*.23);
    }
  }
}
const neg=a.part('negative','الطرف السالب','يوصل جامع التيار السالب بالدائرة الخارجية.','Nickel plated steel',[-8,0,0],{pulse:[.8,1]});
ring(neg,'steel',-32.65,1.29,9.18);ring(neg,'chrome',-31.38,.46,8.5);
const seal=a.part('insulator','حلقة العزل','تفصل الطرف الموجب عن جدار الخلية.','Nylon',[9,0,0]);
ring(seal,'resin',26.54,1.64,8.56,3.3);
const vent=a.part('vent','صمام الأمان','يتيح تحرير الضغط الزائد عند الحاجة.','Stamped aluminium',[17,0,0]);
ring(vent,'steel',28.31,1.73,8.57,.5);
for(let i=0;i<6;i++)vent.add('iron',shell(i*tau/6+.09,(i+1)*tau/6-.09,5.6,5.8,.055,10).rotateY(pi/2),30.05);
const pos=a.part('positive','الطرف الموجب','يوصل جامع التيار الموجب بالدائرة الخارجية.','Nickel plated cap and gasket',[25,0,0],{pulse:[.41,.79]});
ring(pos,'red',30.36,1.61,9.15,5.15);
ring(pos,'steel',30.38,1.34,5.14);
ring(pos,'chrome',31.72,.93,4.8);
await a.save();
