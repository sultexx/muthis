import {Assembly,fact,hole,rect,polar,poly,pi,tau,shell} from '../make.mjs';
import {chip,smd} from '../electronics.mjs';
// Four illustrative stages at a constant centre distance. Horn angle is
// commanded, not an indefinite spin. The wiper follows that same angle.
const a=new Assembly(import.meta.url,{
  ar:'محرك سيرفو صغير',short:'سيرفو',aliases:['سيرفو','SG90','servo','محرك مؤازر'],
  projection:[-11.5,-6.1,11.5,6.1],section:['cover','case','shell'],
  views:{auto:[.72,.72],side:[pi/2,0],front:[0,0],apart:[.97,.42]},
  headline:'23 × 12.2 × 29 mm    ·    4.8 V',detail:'تضبط الدارة موضع الذراع من قراءة حساس الزاوية',
  demo:{period:14,oscillate:pi/3,text:'حركة بطيئة بين ±٦٠° · مراحل التروس الداخلية توضيحية'},
  labels:[{id:'winding',text:'المحرّك',anchor:[-6,3,-4],place:'left',tone:'#0f9c92'},
    {id:'output',text:'ترس الخرج',anchor:[7,2,9],place:'right',tone:'#f2380a'}],
  facts:[fact('https://towerpro.com.tw/product/sg90-7/','Specifications','SG90 digital case 23 by 12.2 by 29 mm, 4.8 V and published no-load travel 0.1 second per 60 degrees. Horn excluded.'),
  fact('https://www.sigmaelectronica.net/manuals/SG90.pdf#page=1',1,'Positional servo with interchangeable arms. Example commanded travel is narrower than full travel.') ]});
const cap=a.part('base','الغطاء السفلي','يحمي لوحة التحكم من الأسفل.','Blue resin',[0,0,-34]);
cap.box('blue',0,0,-14.5,23,12.2,1.12,.98,.18);
for(const s of [-1,1])for(const t of [-1,1])cap.tube('chrome',s*9.97,t*4.64,-14.5,.75,.22);
const body=a.part('case','جسم السيرفو','يضم المحرّك والحساس وتتصل به أذنا التثبيت.','Blue polymer',[0,0,-19],{density:.075});
const wall=rect(23,12.2,1);wall.holes.push(rect(21.84,11.05,.77));
body.plate('blue',wall,-13.32,16.18,.085);
for(const s of [-1,1]){
  const tab=rect(5.6,12.15,.67);tab.holes.push(hole(s*.3,0,1.04));
  body.plate('blue',tab,.35,2,.15,s*13.35);
  for(const t of [-1,1])body.box('navy',s*11.83,t*4,-2.42,1,1,3,.1);
}
const control=a.part('board','دارة التحكم','تقارن الموضع المطلوب بقراءة الحساس لتصحيح الفرق.','PCB and wire',[0,0,-23]);
control.box('pcb',0,0,-13.19,20.56,10.38,.7,.65);
chip(control,-3,0,-12.45,4.6,4.45,5,.86);
for(let i=-2;i<=2;i++)smd(control,4,i*1.68,-12.42);
for(const [i,col] of ['orange','red','enamel'].entries()){
  const y=(i-1)*1.36;
  control.wire(col,[[7,y,-12],[8,y,-11.85],[9,y,-11.5],[10,y,-11.6]],.37,10);
}
const shellBody=a.part('shell','غلاف المحرك','يثبّت مغناطيسَي المجال حول العضو الدوّار.','Steel and ferrite',[0,0,-4.55]);
shellBody.tube('steel',-5.7,0,-10.84,4.83,13.15,4.37);
for(const s of [-1,1])shellBody.add('iron',shell(s*pi/2-.92,s*pi/2+.92,3.65,4.3,11.9),-5.7,0,-10.35);
const rotor=a.part('winding','العضو الدوّار','تمر الكهرباء في الملفات فتدير ترس الدخل.','Enamelled copper and steel',[0,0,11],{pivot:[-5.7,0,0],density:.105,ratio:256});
rotor.tube('chrome',-5.7,0,-10.6,.52,14.07);
rotor.tube('iron',-5.7,0,-9,1.7,10);
for(let i=0;i<3;i++){
  const t=i*tau/3;
  rotor.add('steel',shell(t-.58,t+.58,2.81,3.45,10,13),-5.7,0,-9);
  for(let j=0;j<10;j++)rotor.add(j%3?'copper':'enamel',shell(t-.72,t+.72,1.64,2.85,.95,13),-5.7,0,-9+j);
}
const pot=a.part('feedback','مقاومة الموضع','تحوّل زاوية الخرج إلى جهد تستشعره الدارة.','Carbon film, glass epoxy',[0,0,-5]);
pot.tube('teal',5.5,0,-10.45,4.72,9.3);
pot.add('carbon',shell(-2.46,2.46,2.55,3.97,.23),5.5,0,-1.125);
for(const t of [-2.57,2.57,pi]){const [x,y]=polar(3.6,t);pot.tube('gold',5.5+x,y,-1.14,.33,.36);}
const wiper=a.part('wiper','ملامس الحساس','يدور مع محور الخرج فوق مسار الكربون.','Copper and nylon',[0,0,3],{ratio:1,pivot:[5.5,0,0]});
wiper.tube('white',5.5,0,-.79,.815,9.38);
wiper.box('gold',7.13,0,-.84,3.8,.79,.37,.32);
const ids=['pinion','compound','reducer','intermediate','output'],xs=[-5.7,-.1,-5.7,-.1,5.5];
const names=['ترس الدخل','الترس المركّب','ترس التخفيض','الترس الوسيط','ترس الخرج'];
for(let i=0;i<5;i++){
  const x=xs[i],z=3.52+1.72*i,id=ids[i];
  const b=a.part(id,names[i],i===4?'ينقل الدوران البطيء إلى الذراع.':'ينقل الحركة إلى المرحلة التالية من مجموعة التخفيض.','Engineering nylon',[0,0,19+i*5],{pivot:[x,0,0],ratio:(-4)**(4-i)});
  if(i!==4)b.gear('resin',x,0,z,10,.224,1.39,xs[i+1]>x?0:pi,0,25);
  if(i){
    b.gear('white',x,0,z-1.72,40,.224,1.39,(xs[i-1]>x?0:pi)-pi/40,.54,25);
    b.tube('steel',x,0,z-1.73,.51,i===4?5.99:1.85);
    a.meta.joints.push({from:ids[i-1],to:id,ratio:-.25});
  }
}
const lid=a.part('cover','غطاء التروس','يسند المحاور ويغطي مجموعة التروس.','Blue polymer',[0,0,52],{density:.09});
lid.plate('blue',wall,2.96,7.91,.065);
const roof=rect(23,12.2,1);roof.holes.push(hole(5.5,0,2.39));
lid.plate('blue',roof,10.87,1.55,.08);
lid.tube('blue',5.5,0,12.42,5.54,1.14,2.4);
lid.tube('navy',5.5,0,13.56,3.42,.94,2.4);
for(const x of [-9.7,9.7])for(const y of [-4.6,4.6])lid.screw(x,y,12.42,.65);
const lever=a.part('horn','ذراع السيرفو','تحوّل زاوية الخرج إلى حركة في الوصلة المتصلة بها.','Nylon and steel',[0,0,58],{ratio:1,pivot:[5.5,0,0]});
const arm=poly([[-14,-1.22],[-13.55,-1.68],[-1.5,-2.43],[1.5,-2.43],[13.55,-1.68],[14,-1.22],[14,1.22],[13.55,1.68],[1.5,2.43],[-1.5,2.43],[-13.55,1.68],[-14,1.22]]);
for(let j=0;j<5;j++)for(const s of [-1,1])arm.holes.push(hole(s*(4+j*2.12),0,.56));
lever.plate('white',arm,16.56,1.26,.082,5.5);
lever.tube('white',5.5,0,14.61,2.75,3.69,.65);
lever.screw(5.5,0,18.26,1.51);
await a.save();
