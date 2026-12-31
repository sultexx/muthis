import {Assembly,fact,rect,poly,T,pi} from '../make.mjs';
const a=new Assembly(import.meta.url,{
  ar:'لوحة تجارب بدائرة ضوئية',short:'لوحة التجارب',aliases:['breadboard','BB400','بريدبورد','لوح تجارب','لوحة توصيل'],
  projection:[-42,-27.15,42,27.15],section:['housing'],
  headline:'5 V    ·    330 Ω    ·    LED ≈ 2 V    ·    I ≈ 9.1 mA',
  detail:'دائرة توضيحية مع تغذية مفترضة على السكتين العلويتين',
  demo:{period:2.5,text:'نبض توضيحي · التيار من السكة الموجبة عبر المقاومة والصمام إلى السالبة'},
  facts:[fact('https://www.busboard.com/BB400','Specifications','84 by 54.3 by 8.5 mm. 300 tie points in groups of five, four rails of 25 points.'),
    fact('https://www.busboard.com/BB400','Circuit example','Example values are assumptions, not ratings. (5 V - 2 V) / 330 ohms = 9.09 mA.')],
  labels:[{id:'resistor',text:'المقاومة',anchor:[-10,8.89,8],place:'left',tone:'#0f9c92'},
    {id:'led',text:'الصمام',anchor:[0,4,8],place:'right',tone:'#f2380a'}]});
const base=a.part('back','القاعدة اللاصقة','تثبت اللوحة وتعزل مجموعات التلامس عن السطح.','Foam and adhesive',[0,0,-28]);
base.box('carbon',0,0,-4.25,83.88,54.14,.76,.95,.09);
const housing=a.part('housing','السطح المثقّب','يفصل فتحات التوصيل، وفي الوسط مجرى للشرائح.','White ABS',[0,0,-4],{density:.065});
const metal=a.part('contacts','مشابك التوصيل','تربط كل خمس فتحات متجاورة على جانب واحد من المجرى.','Nickel plated phosphor bronze',[0,0,-12]);
const rails=a.part('rails','سكك التغذية','تجمع كل سكة خمسة وعشرين موضعًا على جهد واحد.','Nickel plated bronze',[0,0,-20]);
const pitch=2.54,X=i=>(i-14.5)*pitch;
for(const s of [-1,1]){
  for(const rail of [false,true]){
    const y0=s*(rail?22.55:9.67),w=rail?9.16:16.54;
    const strip=rect(83.98,w,.42);
    const rows=rail?[8.5,9.5]:[1.5,2.5,3.5,4.5,5.5];
    for(const row of rows){
      const y=s*row*pitch;
      if(rail)rails.box('steel',0,y,-2.88,75,1.76,2.87,0);
      for(let i=0;i<30;i++) {
        if(rail && i%6===5)continue;
        const x=X(i),k=.69;
        strip.holes.push(new T.Path([[-k,-k],[-k,k],[k,k],[k,-k]].map(([u,v])=>new T.Vector2(x+u,y-y0+v))));
        if(!rail && row===1.5)metal.box('steel',x,s*3.5*pitch,-2.88,1.9,11.89,2.87,0);
        const clip=rail?rails:metal;
        for(const sign of [-1,1])clip.box('brass',x+sign*.48,y,-.05,.23,1.21,.97,0);
      }
    }
    housing.plate('white',strip,1.03,3.22,.15,0,y0,3);
    if(rail)for(const k of [-1,1]){
      const yy=s*(k>0?26.24:19.48),colour=k>0?'red':'blue';
      housing.box(colour,0,yy,4.25,74,.27,.025,0);
      for(const end of [-39.6,39.6]) {
        housing.box(colour,end,yy,4.25,1.46,.25,.025,0);
        if(k>0)housing.box(colour,end,yy,4.25,.25,1.42,.025,0);
      }
    }
  }
}
housing.box('resin',0,0,1.04,83.85,3.17,1.07,.3);
const leads=a.part('jumpers','سلكا التوصيل','يوصلان فرع الإضاءة بسكتي التغذية.','Insulated copper',[0,0,23]);
// The exposed pins seat inside each pair of spring contacts. Keep a small
// inspection clearance so adjacent materials stay distinct in the cutaway.
const pin=(part,x,y,top)=>part.tube('chrome',x,y,.06,.35,top-.06,0,.035,12);
for(const [i,c,y] of [[7,'red',9.5],[15,'blue',8.5]]){
  const x=X(i),u=4.5*pitch,v=y*pitch;
  leads.wire(c,[[x,u,5],[x,u,9],[x,(u+v)/2,13],[x,v,9],[x,v,5]],.56,22,10);
  for(const yy of [u,v])pin(leads,x,yy,5.3);
}
const r=a.part('resistor','مقاومة ٣٣٠ أوم','تحد التيار المار في الصمام الضوئي.','Carbon film, ceramic and wire',[0,0,12]);
const x=X(10.5),y=3.5*pitch;
function axial(key,dx,w,radius){
  r.add(key,new T.CylinderGeometry(radius,radius,w,22).rotateZ(pi/2),x+dx,y,8.6);
}
axial('resin',0,6.65,1.18);
for(const s of [-1,1]){
  axial('ceramic',s*2.85,.97,1.36);
  r.ball('resin',x+s*3.08,y,8.6,1.17,14);
  pin(r,x+s*8.89,y,4.48);
  r.wire('chrome',[[x+s*3,y,8.6],[x+s*7.64,y,8.6],[x+s*8.86,y,7.63],[x+s*8.89,y,4.37]],.25);
}
for(const [i,k] of ['orange','orange','enamel','gold'].entries())axial(k,[-1.97,-.93,.1,1.89][i],.52,1.213);
const led=a.part('led','الصمام المضيء','ينبعث الضوء عند مرور تيار أمامي في الوصلة.','Red epoxy, semiconductor',[0,0,8],{pulse:[.02,.83]});
for(const x of [-1.27,1.27])pin(led,x,3.81,8.78);
led.tube('red',0,3.81,8.44,2.76,.77);
led.tube('red',0,3.81,9.18,2.51,3.77);
led.ball('red',0,3.81,12.94,2.5);
await a.save();
