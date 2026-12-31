import {rect,hole,pi,extrude,poly} from './make.mjs';

// Through-plated holes, solder fillets, square pins and separate insulators.
export function card(b,p,w,h,N,dx,top,paint='pcb'){
  const pcb=rect(w,h,.7),points=[];
  for(const sign of [-1,1])for(let i=0;i<N;i++) {
    const x=sign*dx,y=top-2.54*i;
    pcb.holes.push(hole(x,y,.5));points.push([x,y]);
    b.tube('gold',x,y,.81,.89,.06,.51,0,12);
    b.tube('copper',x,y,-.86,.87,.05,.51,0,12);
    p.box('gold',x,y,-8.7,.61,.61,10.75,0);
    p.box('black',x,y,-3.45,2.36,2.48,2.54,.32,.06);
    b.tube('steel',x,y,.91,.75,.37,.48,.09,10);
  }
  b.plate(paint,pcb,-.8,1.6,0,0,0,6);
  for(const [x,y] of points){
    const s=Math.sign(x),l=Math.abs(x)*.48;
    b.box('trace',x-s*(1+l/2),y,.805,l,.12,.022,0);
    b.box('trace',x-s*(1+l+.42),y+.42,.805,1.26,.12,.022,0,0,-s*pi/4);
    b.tube('brass',x-s*(1+l+.9),y+.85,.805,.22,.03,.105,0,8);
  }
}

export function chip(b,x,y,z,w,h,count,thick=1){
  b.box('black',x,y,z+.1,w,h,thick,.19,.075);
  b.tube('iron',x-w*.32,y+h*.32,z+.1+thick,.24,.03,0,0,12);
  for(const side of [-1,1])for(let i=0;i<count;i++){
    const yy=y+(i-(count-1)/2)*h/count;
    b.box('chrome',x+side*(w/2+.32),yy,z,.72,h/count*.56,.18,0);
    b.box('steel',x+side*(w/2+.05),yy,z+.16,.23,h/count*.56,thick*.56,0);
  }
}
export function smd(b,x,y,z,key='ceramic',length=1.5){
  b.box(key,x,y,z,length-.5,.72,.56,.05);
  for(const s of [-1,1])b.box('chrome',x+s*(length/2-.12),y,z,.27,.74,.57,.04);
}
export function usb(b,x,y,z) {
  // Hollow micro-B socket with a keyed lower edge and a contact tongue.
  const rim=poly([[-3.8,1.4],[-3.8,-.6],[-3,-1.4],[3,-1.4],[3.8,-.6],[3.8,1.4]]);
  rim.holes.push(rect(6.96,2.12,.49));
  b.add('chrome',extrude(rim,5,.06).rotateX(-pi/2),x,y,z+1.4);
  b.box('black',x,y+3.42,z+1.5,5.88,3.64,.53,.14);
  for(let i=-2;i<=2;i++)b.box('gold',x+i*.73,y+3.85,z+1.77,.33,4.3,.11,0);
  for(const s of [-1,1])b.box('iron',x+s*1.8,y+2,z+2.8,.88,1.9,.04,.16);
}
export function key(b,x,y,z){
  b.box('black',x,y,z,3.9,3,1.15,.36);
  b.box('steel',x,y,z+1.13,3.57,2.93,.24,.24);
  b.tube('black',x,y,z+1.37,.92,.6,0,.1,16);
  for(const s of [-1,1])b.box('chrome',x+s*2,y,z,.62,1.4,.28,.05);
}
