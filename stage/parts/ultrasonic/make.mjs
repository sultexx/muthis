import {Assembly,fact,rect,hole,pi,lathe,polar,tau} from '../make.mjs';
import {chip,smd} from '../electronics.mjs';
const a=new Assembly(import.meta.url,{
  ar:'حسّاس الموجات فوق الصوتية',short:'حسّاس المسافة',aliases:['HC-SR04','سونار','ultrasonic','حساس المسافة','حساس موجات'],
  projection:[-22.5,-10,22.5,10],section:['sendCover','receiveCover'],
  headline:'HC-SR04    ·    40 kHz    ·    2 – 400 cm',
  detail:'يقيس المسافة من زمن ذهاب الصوت ورجوعه',
  demo:{period:2.6,text:'مثال مبطّأ · صدى بعد 2 ملّي ثانية يعني 34 سم عند 340 م/ث'},
  labels:[{id:'sender',text:'المرسِل',anchor:[-13,0,5],place:'left',tone:'#0f9c92'},
    {id:'receiver',text:'المستقبِل',anchor:[13,0,5],place:'right',tone:'#f2380a'}],
  facts:[fact('https://cdn.sparkfun.com/datasheets/Sensors/Proximity/HCSR04.pdf#page=1',1,'45 by 20 by 15 mm. Eight cycles at 40 kHz. Echo time times 340 m/s divided by two. Range 2 to 400 cm.')],
  views:{auto:[.29,.37],front:[0,0],side:[pi/2,0],apart:[.73,.76]}});
const board=a.part('board','لوحة الحساس','تربط المرسل والمستقبل بدارة التوقيت.','FR-4 and copper',[0,0,0]);
const plate=rect(45,20,1.12);
for(const x of [-20.85,20.85])for(const y of [-8.4,8.4]){
  plate.holes.push(hole(x,y,1));board.tube('chrome',x,y,1.6,1.45,.06,1.02,.012,16);
}
board.plate('navy',plate,0,1.6,.025,0,0,8);
const ic=a.part('timer','دارة التوقيت','تقيس طول نبضة الصدى وتجهّز إشارة الخرج.','Silicon, quartz, ceramics',[0,0,-9]);
for(const x of [-13,0,13])chip(ic,x,0,-1.77,6,8,8);
for(let i=-8;i<=8;i++)smd(ic,i*2.3,7,-.72);
const pins=a.part('pins','أرجل التوصيل','توصل التغذية والأرضي وإشارتَي الإطلاق والصدى.','Plated pins and insulator',[0,-9,2]);
pins.box('black',0,-8.66,1.68,10.11,2.4,2.51,.24);
for(let i=0;i<4;i++)pins.box('gold',(i-1.5)*2.54,-11,2.46,.62,8,.66,0);
for(const s of [-1,1]){
  const x=13*s,tx=s<0;
  const cover=a.part(tx?'sendCover':'receiveCover',tx?'شبكة الإرسال':'شبكة الاستقبال','تحمي الغشاء من الأجسام الخارجية.','Aluminium and stainless mesh',[0,0,24],{density:.13});
  cover.tube('chrome',x,0,1.84,8,13.16,7.48,.16,48);
  cover.tube('steel',x,0,14.07,7.53,.88,6.61,.14,48);
  cover.tube('black',x,0,13.79,7.47,.35,0,.05,40);
  for(let i=-12;i<=12;i++){
    const y=i*.52,l=Math.sqrt(6.68**2-y*y)*2;
    cover.box('steel',x,y,14.15,l,.14,.06,0);
    cover.box('iron',x+y,0,14.22,.16,l,.07,0);
  }
  const b=a.part(tx?'sender':'receiver',tx?'المرسِل':'المستقبِل',tx?'يصدر حزمة من ثماني دورات صوتية.':'يحوّل صدى الصوت إلى إشارة كهربائية.','Piezoelectric ceramic, aluminium',[0,0,10],{pulse:tx?[0,.22]:[.53,.82]});
  b.tube('black',x,0,1.81,7.31,2.3);
  b.tube('brass',x,0,4.1,6.82,.44);
  b.tube('white',x,0,4.54,5.8,.42);
  b.add('steel',lathe([[.72,4.94],[1.1,5],[5.6,10.6],[5.62,11],[5.39,11],[.72,5.23],[.72,4.94]]),x);
  b.tube('brass',x,0,4.96,.77,1.25);
}
const osc=a.part('quartz','البلّورة','تعطي دارة القياس مرجعًا زمنيًا.','Quartz and tinned can',[0,0,9]);
osc.box('steel',0,1,1.9,5.2,11.5,1.2,2.53);
osc.box('chrome',0,1,3.1,4.6,10.6,2.8,2.2,.3);
await a.save();
