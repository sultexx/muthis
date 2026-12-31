import {Assembly,fact,rect,poly,hole,pi,tau,polar,T} from '../make.mjs';
import {chip,smd} from '../electronics.mjs';
const a=new Assembly(import.meta.url,{
  ar:'طائرة رباعية المراوح',aliases:['درون','درون رباعي','كوادكوبتر','drone','Crazyflie 2.1','quadcopter'],
  projection:[-32.5269,-32.5269,32.5269,32.5269],dimensionLine:[-32.5269,-32.5269,32.5269,32.5269],section:['battery','cans'],
  table:true,views:{auto:[.21,-.81],side:[pi/2,.15],front:[0,0],apart:[.64,-.98]},
  headline:'92 mm    ·    4 × Ø 45 mm    ·    Ø 7 mm',
  detail:'المسافة بين محورين متقابلين · قطر المروحة · قطر المحرّك',
  demo:{period:.69,text:'عرض بطيء · المروحتان المتقابلتان تدوران في الاتجاه نفسه'},
  facts:[fact('https://www.bitcraze.io/products/old-products/crazyflie-2-1/','Specifications','Crazyflie 2.1 reference. Opposite motor spacing 92 mm and 29 mm height including feet.'),
    fact('https://www.bitcraze.io/documentation/hardware/motor_7mm/motor_7mm-datasheet.pdf#page=1',1,'7 mm brushed motor, shaft 0.8 mm.'),
    fact('https://store.bitcraze.io/products/propeller-pack','Specifications','Counter-rotating 45 mm propellers.')] ,
  labels:[{id:'flight',text:'متحكّم الطيران',anchor:[-5,5,2],place:'left',tone:'#0f9c92'},
    {id:'prop1',text:'المروحة',anchor:[32.5,32.5,11],place:'right',tone:'#f2380a'}]});
const d=46/Math.SQRT2,frame=a.part('frame','الهيكل والأذرع','تصل الأذرع حوامل المحركات بلوحة الطيران.','FR-4 and composite',[0,0,-24],{density:.1});
const board=rect(31,31,3.5);
for(const x of [-11.6,11.6])for(const y of [-11.6,11.6])board.holes.push(hole(x,y,1.1));
frame.plate('black',board,-.78,1.56,.08,0,0,8);
const motors=a.part('motors','ملفات المحركات','تولّد عزمًا لتدوير المراوح الأربع.','Copper and steel',[0,0,0]);
const covers=a.part('cans','أغلفة المحرّكات','تحمل المغناطيسات المحيطة بالملفات.','Steel and ferrite',[0,0,-64],{density:.1});
const feet=a.part('mounts','حوامل المحرّكات','تحمي أطراف المحركات وتثبتها في مواضعها.','Glass filled polymer',[0,0,-38]);
const controller=a.part('flight','متحكّم الطيران','يضبط سرعات المحركات للاستقرار وتغيير الاتجاه.','Silicon and copper',[0,0,15]);
chip(controller,-4.3,4,1,7.7,7.7,12);
chip(controller,5,4,1,4.8,6.9,10);
for(const i of [-1,1])for(let j=0;j<10;j++)smd(controller,i*9.41,(j-4.5)*1.63,.97);
for(let i=0;i<7;i++)smd(controller,(i-3)*2.35,-8.5,.92);
const imu=a.part('imu','حسّاس الحركة','يقيس التسارع والسرعة الزاوية لتقدير ميل الطائرة.','MEMS package',[0,0,22]);
chip(imu,0,-4.43,1,4.7,3.96,6,.78);
const battery=a.part('battery','حزمة التغذية','تغذّي لوحة الطيران والمحركات.','Pouch laminate, polymer and leads',[0,0,32],{density:.1});
battery.box('steel',0,0,2.58,29,18.25,6.7,1.74,.58);
for(const s of [-1,1])battery.box('resin',s*14.7,0,2.63,2.46,17.93,6.64,.68,.34);
for(const y of [-7.66,7.66])battery.box('chrome',0,y,9.16,26,.22,.2,0);
battery.box('teal',0,0,9.18,7.6,19.4,.72,.56);
for(const s of [-1,1])battery.box('teal',0,s*9.45,2.52,7.63,.82,7.3,.23);
for(const s of [-1,1])battery.wire(s>0?'red':'black',[[14,s*1.3,6],[19,1+s*1.3,5],[18,9+s*1.3,4.1],[13,11+s*1.3,3]],.57);
// Radially lofted blades. Pitch changes across each airfoil so opposite
// rotations have opposite handedness. A constant-thickness cross section
// wraps round the leading edge and tapers towards the trailing edge.
function blade(sign,phase){
  const v=[],index=[],segments=30,rings=12;
  for(let i=0;i<=segments;i++){
    const t=i/segments,r=1.4+21.1*t;
    const pitch=sign*(.68-.44*t);
    const chord=.62+2.7*Math.sin(pi*t)**.55;
    for(let j=0;j<rings;j++){
      const q=j*tau/rings;
      const l=Math.cos(q)*chord,z=.23*Math.sin(q)+.23*Math.sin(q)**2;
      v.push(r,l*Math.cos(pitch)-z*Math.sin(pitch)+sign*1.45*t*t,l*Math.sin(pitch)+z*Math.cos(pitch));
      const k=i*rings+j,n=i*rings+(j+1)%rings;
      if(i<segments)index.push(k,n,k+rings,n,n+rings,k+rings);
    }
  }
  for(let n=1;n<rings-1;n++){
    const k=segments*rings;index.push(0,n+1,n,k,k+n,k+n+1);
  }
  const g=new T.BufferGeometry();
  g.setAttribute('position',new T.Float32BufferAttribute(v,3));g.setIndex(index);
  g.computeVertexNormals();return g.rotateZ(phase);
}
for(let i=0;i<4;i++){
  const angle=pi/4+i*pi/2,[x,y]=polar(46,angle),[u,v]=polar(23.45,angle),[tx,ty]=polar(28,angle);
  const sign=i%2?1:-1;
  frame.box('black',u,v,-.78,32,6.2,1.56,2.87,.17,angle);
  for(const s of [-1,1])frame.box(s>0?'red':'steel',tx+s*1.49*Math.sin(angle),ty-s*1.49*Math.cos(angle),.84,22,.56,.49,.24,.07,angle);
  const [p,q]=polar(16.44,angle);
  frame.screw(p,q,.82,1.23);
  feet.tube(i<2?'teal':'black',x,y,-14.5,5.33,18.7,3.63,.37);
  for(const z of [-13.65,-1.4,2.4])feet.tube('iron',x,y,z,5.71,1.26,5.22,.22);
  covers.tube('steel',x,y,-12.27,3.5,20.94,2.95,.14);
  motors.tube('iron',x,y,-12.14,1.64,20.66);
  for(let j=0;j<22;j++)motors.tube(j%4?'copper':'enamel',x,y,-11.5+j*.83,2.79,.79,1.69,.09,16);
  motors.tube('chrome',x,y,8.48,.4,2.73);
  const prop=a.part('prop'+(i+1),'المروحة '+(i+1),'تدفع الهواء إلى أسفل عند الدوران.','Moulded polymer',[0,0,45],
    {ratio:sign,pivot:[x,y,0]});
  for(let j=0;j<2;j++)prop.add(i<2?'white':'sky',blade(sign,j*pi+angle+.35),x,y,12.46);
  prop.tube('black',x,y,11.34,2.31,3.16,0,.34);
  prop.tube('steel',x,y,14.42,.99,.075);
  if(i)a.meta.joints.push({from:'prop'+i,to:'prop'+(i+1),ratio:-1});
}
await a.save();
