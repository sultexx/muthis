import {Assembly,fact,pi} from '../make.mjs';
const a=new Assembly(import.meta.url,{
  ar:'زوج تروس مستقيمة',aliases:['تعشيق','ترسين','spur gears','تروس','gear pair'],
  projection:[-26,-21,36,21],section:['hubA','hubB','capA','capB'],
  headline:'20 : 40    ·    m = 1 mm    ·    30 mm',detail:'يدور الترس الأكبر بنصف السرعة وفي الاتجاه المعاكس',
  demo:{period:4,text:'كل دورتين للدخل تقابلهما دورة للخرج'},
  joints:[{from:'pinion',to:'wheel',ratio:-.5}],
  facts:[fact('https://khkgears.net/pdf/ss.pdf#page=3',3,
    'SS1-20 and SS1-40 steel spur gears, module 1, pressure angle 20 degrees, face width 10 mm, 22 and 42 mm outside diameters.'),
    fact('https://catalog.khkgears.us/item/spur-gears/spur-gears-ss/ss1-20','Dimensions','20 tooth bore 8 mm, hub 16 mm. Centre distance (20 + 40) / 2 = 30 mm.')],
  labels:[{id:'pinion',text:'ترس الدخل',anchor:[-15,7,5],place:'left',tone:'#0f9c92'},
    {id:'wheel',text:'ترس الخرج',anchor:[15,14,5],place:'right',tone:'#f2380a'}]});
for(const [x,n,k,r,bore,hub] of [[-15,20,'A',1,4,8],[15,40,'B',-.5,5,17.5]]){
  const small=k==='A',opts={pivot:[x,0,0],ratio:r},metal=small?'chrome':'steel';
  const gear=a.part(small?'pinion':'wheel',small?'ترس الدخل':'ترس الخرج',small?'ينقل الحركة بعشرين سنًا.':'يستقبل الحركة بأربعين سنًا.','Carbon steel',[0,0,small?-10:10],opts);
  gear.gear(metal,x,0,-5,n,1,10,small?0:pi/40,bore);
  for(const d of [.31,.52]){
    const radius=n*.5-1.26-d;
    gear.tube('chrome',x,0,5.001,radius,.028,radius-.07,0,72);
  }
  gear.tube('brass',x,hub+.28,5.002,.29,.035,0,0,16);
  const boss=a.part('hub'+k,small?'صرّة الدخل':'صرّة الخرج','تزيد سطح التثبيت حول المحور.','Machined steel',[0,0,small?11:23],opts);
  boss.tube(metal,x,0,5.012,hub,9.988,bore,.26,60);
  for(let j=0;j<3;j++)boss.tube('iron',x,0,15.001,hub-.94-.47*j,.022,hub-1-.47*j,0,60);
  const shaft=a.part('shaft'+k,small?'محور الدخل':'محور الخرج','يدور مع الترس المثبّت عليه.','Hardened steel',[0,0,small?-36:-27],opts);
  shaft.tube('iron',x,0,-9,bore-.065,24.3,0,.17,48);
  const bolt=a.part('cap'+k,small?'مثبّت الدخل':'مثبّت الخرج','يمنع انزلاق الترس على امتداد المحور.','Brass and steel',[0,0,small?23:36],opts);
  bolt.tube('brass',x,0,15.35,bore+1.33,.91,0,.15,48);
  bolt.screw(x,0,16.25,bore*.83);
  bolt.tube('red',x,hub-1.9,15.31,.68,.21);
}
await a.save();
