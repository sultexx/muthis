import {Assembly,fact,rect} from '../make.mjs';
import {card,usb,chip,smd,key} from '../electronics.mjs';
const a=new Assembly(import.meta.url,{
  ar:'لوحة ESP32-S3',aliases:['إي إس بي','ESP32','S3','DevKitC-1','لوحة المتحكم'],
  projection:[-12.7,-31.37,12.7,31.37],section:['shield'],
  headline:'25.40 × 62.74 mm    ·    2 × 22    ·    2.54 mm',
  detail:'صفّان للتوصيل ومنفذان للبرمجة والاتصال',demo:{period:2,text:'نبض تجريبي لمؤشر اللوحة'},
  labels:[{id:'processor',text:'المتحكّم',anchor:[-2,14,4],place:'left',tone:'#0f9c92'},
    {id:'antenna',text:'الهوائي',anchor:[5,27,2],place:'right',tone:'#f2380a'}],
  facts:[fact('https://dl.espressif.com/dl/DXF_ESP32-S3-DevKitC-1_V1_20210312CB.pdf#page=1',1,
    'DevKitC-1 V1 drawing, 25.40 by 62.74 mm, two rows of 22 pins at 2.54 mm pitch, Boot, Reset, USB and UART.'),
    fact('https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide.html','Key Component Description','USB to UART bridge, native USB interface and addressable RGB LED.')]
});
const pcb=a.part('board','لوحة الدارات','تربط المكوّنات بمسارات نحاسية مطبوعة.','FR-4 and copper',[0,0,0],{density:.08});
const headers=a.part('headers','صفّا الأرجل','يوصّلان التغذية وإشارات المتحكّم بالدائرة الخارجية.','Plated brass, polymer',[0,0,-12]);
card(pcb,headers,25.4,62.74,22,11.43,24.7,'black');
const radio=a.part('module','لوحة الوحدة','تحمل المتحكّم وذاكرته ودائرة الراديو.','FR-4, copper',[0,0,6]);
radio.box('pcb',0,17.9,.97,17.95,25.7,.98,.45);
for(let i=0;i<14;i++)for(const s of [-1,1])radio.box('gold',s*8.82,6.1+1.27*i,1.05,1,.71,1,.13);
const antenna=a.part('antenna','الهوائي المطبوع','يرسل موجات الراديو ويستقبلها.','Copper on laminate',[0,0,12]);
for(let i=0;i<7;i++) {
  antenna.box('gold',-7+i*2.26,27.48,2.02,.51,4.15,.08,0);
  if(i<6)antenna.box('gold',-5.87+i*2.26,27.48+(i%2?-1.84:1.84),2.02,2.27,.47,.08,0);
}
const cpu=a.part('processor','المتحكّم والذاكرة','ينفّذ البرنامج ويتبادل البيانات مع الملحقات.','Silicon and epoxy',[0,0,12]);
chip(cpu,-2.25,14,2.07,7,7,12);
chip(cpu,5.1,14,2.07,3.4,5,4);
for(const y of [7.5,9,19.5,21])for(let x=-5;x<=6;x+=2.2)smd(cpu,x,y,2.11);
const shield=a.part('shield','درع الراديو','يحد من التداخل الكهرومغناطيسي حول الدائرة.','Nickel silver',[0,0,20],{density:.08});
const rim=rect(16,18.8,.8);rim.holes.push(rect(15.43,18.23,.55));
shield.plate('steel',rim,2.03,1.68,.04,0,14.6);
shield.box('chrome',0,14.6,3.7,16,18.8,.28,.81,.09);
for(const [id,x,ar,note] of [['uart',-4.55,'منفذ الاتصال التسلسلي','يربط الحاسب بمحوّل الاتصال التسلسلي.'],['usb',4.55,'منفذ USB','يتصل بوحدة USB داخل المتحكّم.']]){
  const port=a.part(id,ar,note,'Stainless steel, gold contacts',[x*1.5,-5,9]);
  usb(port,x,-32.2,.92);
}
const buttons=a.part('buttons','زرّا الإقلاع والضبط','يحددان وضع الإقلاع ويعيدان تشغيل اللوحة.','Steel, polymer',[0,0,11]);
for(const x of [-5,5])key(buttons,x,-23,.94);
const control=a.part('bridge','محوّل الاتصال','يحوّل بيانات USB إلى إشارات تسلسلية.','Silicon, tinned copper',[0,0,7]);
chip(control,-3.7,-15,.96,5.2,5.2,7);
chip(control,4.5,-11,.96,4.5,3.4,4);
for(let i=0;i<7;i++)for(const y of [-7,-5,1,3])smd(control,-6.8+2.18*i,y,.93,i%3?'ceramic':'black');
for(let i=0;i<4;i++)smd(control,4.5,-14.2-i*1.31,.92);
const led=a.part('led','مؤشر ضوئي','يعرض إشارة ضوئية يتحكم بها البرنامج.','LED and diffuser',[0,0,10],{pulse:[0,.42]});
led.box('white',0,-2,.94,3.3,3.3,1,.32);
led.tube('teal',0,-2,1.94,1.25,.25);
await a.save();
