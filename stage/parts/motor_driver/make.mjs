import {Assembly,fact,rect} from '../make.mjs';
import {chip,card,smd} from '../electronics.mjs';
const a=new Assembly(import.meta.url,{
  ar:'مشغّل محركين',aliases:['DRV8833','محركين','motor driver','درايفر','H bridge','جسر مزدوج'],
  projection:[-6.35,-10.16,6.35,10.16],section:['package'],
  headline:'DRV8833    ·    2.7 – 10.8 V    ·    12.7 × 20.32 mm',detail:'جسران لتغيير اتجاه التيار في محركين',
  demo:{period:2.4,text:'توضيح مبسّط لتبديل قطري الجسر لتغيير الاتجاه'},
  facts:[fact('https://www.pololu.com/product/2130/specs','Dimensions and general specifications',
    '0.5 by 0.8 inches, two channels, 2.7 to 10.8 V supply.'),
    fact('https://www.ti.com/lit/ds/symlink/drv8833.pdf#page=1',1,'Dual H-bridge motor driver.')],
  labels:[{id:'bridgeA',text:'الجسر الأول',anchor:[-1.2,0,1.6],place:'left',tone:'#0f9c92'},
    {id:'bridgeB',text:'الجسر الثاني',anchor:[1.2,0,1.6],place:'right',tone:'#f2380a'}]});
const pcb=a.part('board','اللوحة','توصل التغذية والتحكم بطرفي كل محرك.','FR-4 and copper',[0,0,0]);
const pins=a.part('pins','الأرجل','تحمل إشارات الدخل والخرج وخطوط القدرة.','Gold plated brass',[0,0,-10]);
card(pcb,pins,12.7,20.32,8,5.08,8.89,'navy');
const ic=a.part('frame','الإطار والأطراف','يربط الشريحة بمسارات اللوحة ويبدد حرارتها.','Tinned copper',[0,0,3]);
ic.box('steel',0,0,.94,4.15,4.9,.24,.25);
for(let i=0;i<8;i++)for(const s of [-1,1]){
  const y=(i-3.5)*.65;
  ic.box('chrome',s*2.64,y,.94,1.35,.32,.17,.04);
  ic.box('steel',s*2.3,y,1.05,.32,.32,.49,0);
}
const lid=a.part('package','غلاف الشريحة','يعزل الدارات الدقيقة ويحميها.','Moulding epoxy',[0,0,11],{density:.08});
const rim=rect(4.16,5.16,.21);rim.holes.push(rect(3.82,4.73,.1));
lid.plate('black',rim,1.2,.66,.025);
lid.box('black',0,0,1.85,4.16,5.16,.4,.23);
lid.tube('iron',-1.55,1.94,2.26,.23,.03);
for(const [s,id,name] of [[-1,'bridgeA','الجسر الأول'],[1,'bridgeB','الجسر الثاني']]){
  const die=a.part(id,name,'يبدّل اتجاه التيار بين طرفي المحرك.','Silicon, aluminium',[s*3,0,7],{pulse:s===1?[.5,.95]:[0,.45]});
  die.box('violet',s*.925,0,1.23,1.66,4.3,.18,.07);
  for(const y of [-1.5,-.55,.55,1.5]) {
    die.box('gold',s*.92,y,1.41,1.32,.8,.045,.06);
    for(let i=0;i<6;i++)die.box('copper',s*(.41+.2*i),y,1.46,.072,.58,.03,0);
  }
}
const cap=a.part('capacitors','المكثّفات','تخفف تغير الجهد عند تبديل التيار.','Ceramic, plated contacts',[0,4,5]);
for(let i=0;i<3;i++)for(const y of [4.1,5.6,7.1,8.6])smd(cap,(i-1)*2.42,y,.94,'ceramic',2);
const rev=a.part('protection','حماية التغذية','تحد من أثر عكس قطبية التغذية.','MOSFET and passives',[0,-4,5]);
chip(rev,0,-5.1,.95,3.7,2.61,3);
for(let i=-1;i<=1;i++)smd(rev,i*2.26,-8,.95);
await a.save();
