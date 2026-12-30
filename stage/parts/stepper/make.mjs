import {Assembly,fact,rect,hole,pi,tau,polar,shell,poly} from '../make.mjs';
const a=new Assembly(import.meta.url,{
  ar:'محرك خطوات',aliases:['ستبر','28BYJ-48','Stepper','خطوي','محرك خطوي'],
  projection:[-14,-14,14,14],section:['cover','barrel'],
  headline:'28BYJ-48    ·    5 V    ·    4 Φ    ·    64 : 1',
  detail:'نسخة بنسبة تخفيض ٦٤ إلى ١ · نصف الخطوة يحرّك الدوّار ٥٫٦٢٥ درجة',
  demo:{period:2.7,steps:64,text:'حركة مبطّأة · ٤٠٩٦ نصف خطوة لدورة خرج واحدة'},
  facts:[fact('https://www.mouser.com/datasheet/2/813/step_motor_5v_28byj48_datasheet-3412809.pdf#page=1',1,'5 V, four phases, nominal 1/64 reduction. Housing diameter 28 mm, depth 19 mm, mounting pitch 35 mm.'),
    fact('https://cookierobotics.com/042/','Gear train and stator','Measured variant with 9:32, 11:22, 9:27, 8:24, ratio 1:64. Two windings and four claw plates.')],
  labels:[{id:'coilA',text:'الملف الأول',anchor:[-11.9,2,-5.4],place:'left',tone:'#0f9c92'},
    {id:'gear1',text:'الترس المركّب',anchor:[6,1,2],place:'right',tone:'#f2380a'}]});
const back=a.part('back','القاعدة المعدنية','تسند العضو الدوّار وتحمل ملفات المحرّك.','Pressed steel',[0,0,-40]);
back.tube('steel',0,0,-9.5,13.4,.63);
back.tube('brass',0,0,-8.88,1.88,.37);
const sleeve=a.part('barrel','الغلاف','يوفّر مسارًا مغناطيسيًا ويحيط بالملفات.','Drawn steel',[0,0,-31],{density:.09});
sleeve.tube('steel',0,0,-9.47,14,18.1,13.51,.1,64);
const cable=a.part('leads','أسلاك الأطوار','تصل أربعة أطوار وطرفًا مشتركًا بدارة القيادة.','PVC and copper',[0,-9,-8]);
cable.box('blue',0,-16.55,-7,14.6,4.7,13,.82);
for(const [i,k] of ['blue','violet','yellow','orange','red'].entries()){
  const x=(i-2)*1.83;
  cable.wire(k,[[x,-18,-1],[x,-21,-2],[x+1,-25,-2],[x+4,-28,-1]],.68,16);
}
for(let layer=0;layer<2;layer++){
  const z=-8.34+4.61*layer;
  const coil=a.part(layer?'coilB':'coilA',layer?'الملف الثاني':'الملف الأول','يولّد تياره مجالًا يستقطب أسنان الصفائح المحيطة.','Copper and electrical steel',[0,0,layer?-6:-13],{density:.115,pulse:layer?[.5,1]:[0,.5]});
  for(let n=0;n<9;n++)coil.tube(n%2?'enamel':'copper',0,0,z+.43+n*.39,12.25,.356,8.24,.06,28);
  for(const s of [0,1]){
    coil.tube('iron',0,0,z+s*4.08,13.19,.32,7.97);
    for(let j=0;j<8;j++){
      const angle=(j*4+2*s+layer)*tau/32;
      coil.add('steel',shell(angle-.124,angle+.124,7.44,8.13,3.62,5),0,0,z+s*.68);
    }
  }
}
const rotor=a.part('rotor','المغناطيس الدوّار','تتبّع أقطابه المجال المتغيّر بخطوات صغيرة.','Ferrite and shaft',[0,0,9],{ratio:1});
rotor.tube('dark',0,0,-8.29,6.98,8.87,0,.22,48);
for(let i=0;i<16;i++)rotor.add(i%2?'navy':'enamel',shell(i*tau/16+.01,(i+1)*tau/16-.01,6.7,7.23,8.75,7),0,0,-8.26);
rotor.tube('chrome',0,0,.53,.53,.82);
rotor.gear('brass',0,0,1.37,9,.25,1.27,0,0,25);
const dx=-.175,dy=8,d=Math.hypot(dx,dy);
const along=(d*d+5.4**2-5.6**2)/(2*d),normal=Math.sqrt(5.4**2-along**2);
const centres=[[0,0],[5.125,0],[.175,0],[.175+dx*along/d-dy*normal/d,dy*along/d+dx*normal/d],[0,8]];
const teeth=[[9,32,.25],[11,22,.3],[9,27,.3],[8,24,.35]];
const direction=i=>Math.atan2(centres[i+1][1]-centres[i][1],centres[i+1][0]-centres[i][0]);
let ratio=1;
for(let i=0;i<4;i++){
  const [pin,wheel,m]=teeth[i], [x,y]=centres[i+1],z=1.37+i*1.77;
  ratio*=-pin/wheel;
  const id=i===3?'output':'gear'+(i+1);
  const b=a.part(id,i===3?'ترس الخرج والمحور':'الترس المركّب '+(i+1),
    'يستقبل الحركة على '+wheel+' سنًا ويخفّض السرعة.','Nylon and steel',[0,0,21+i*6],{ratio,pivot:[x,y,0]});
  a.meta.joints.push({from:i?'gear'+i:'rotor',to:id,ratio:-pin/wheel});
  b.gear('resin',x,y,z,wheel,m,1.26,direction(i)+pi-pi/wheel,.47,25);
  b.tube('chrome',x,y,z-.1,.45,1.89);
  if(i<3)b.gear('white',x,y,z+1.77,teeth[i+1][0],teeth[i+1][2],1.27,direction(i+1),0,25);
  else {
    b.tube('steel',x,y,z+1.29,2.5,3.83);
    const outline=[];
    for(let q=0;q<52;q++){const [u,v]=polar(2.5,q*tau/52);outline.push([u,Math.min(1.5,Math.max(-1.5,v))]);}
    b.plate('chrome',poly(outline),z+5.12,7.65,.1,x,y);
  }
}
const lid=a.part('cover','غطاء التخفيض','يحمل جلبة المحور وأذني تثبيت المحرّك.','Steel and sintered bronze',[0,0,53],{density:.12});
const disk=rect(28,28,13.98);disk.holes.push(hole(0,8,2.78));
lid.plate('chrome',disk,8.73,.77,.08,0,0,16);
lid.tube('brass',0,8,9.51,4.51,1.67,2.63,.09,44);
for(const s of [-1,1]){
  const ear=rect(11,7,3.38);ear.holes.push(hole(s*2.1,0,2.05));
  lid.plate('steel',ear,9.01,.48,.055,s*15.4,0,12);
  lid.screw(s*8.48,-7,9.51,.97);
}
await a.save();
