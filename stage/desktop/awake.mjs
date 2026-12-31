import {home} from './motion.mjs';
const bound=(v,a,b)=>Math.max(a,Math.min(b,v));
export function place(to,w,h,settings,pointer,avoid){
  const [hx,hy]=home(w,h,settings.corner,settings.size);
  const pad=62*settings.size+18;
  const pos={
    left:[pad,h/2],right:[w-pad,h/2],top:[w/2,pad],bottom:[w/2,h-pad-40],home:[hx,hy],
    here:pointer?[pointer.x+(pointer.x>w/2?-1:1)*(pad+22),pointer.y]:[hx,hy]
  };
  if(to==='away'){
    const spots=['bottom-right','bottom-left','top-left','top-right'].map(c=>home(w,h,c,settings.size));
    const clearance=([x,y])=>Math.min(Math.hypot(x-(pointer?.x??w/2),y-(pointer?.y??h/2)),
      ...avoid.map(([l,t,r,b])=>Math.hypot(x-bound(x,l,r),y-bound(y,t,b))));
    pos.away=spots.sort((a,b)=>clearance(b)-clearance(a))[0];
  }
  const [x,y]=pos[to];
  return {to,x:bound(x,pad,w-pad)/w,y:bound(y,pad,h-pad)/h};
}

export class Awake{
  lastRush=-Infinity;
  lastMove=0;
  nextBlink=2500;
  blinkEnd=0;
  rushEnd=0;
  nodEnd=0;
  waveEnd=0;
  jumpEnd=0;
  move(p,body,now,playful){
    const dist=Math.hypot(body.x-p.x,body.y-p.y);
    const previous=this.p;
    if(previous){
      const approach=Math.hypot(body.x-previous.x,body.y-previous.y)-dist;
      if(dist<125&&approach>24&&approach/Math.max(1,now-this.lastMove)>1&&now-this.lastRush>=8000){
        this.lastRush=now;this.rushEnd=now+225;
      }
      if(playful&&now-this.lastMove>15000)this.waveEnd=now+390;
      else if(playful&&dist<165&&now-this.lastMove>1600)this.jumpEnd=now+320;
    }
    this.p=p;this.lastMove=now;
  }
  pose(body,now,mode,listening,calm){
    const dx=(this.p?.x??body.x)-body.x,dy=(this.p?.y??body.y)-body.y;
    const d=Math.hypot(dx,dy)||1;
    const gaze=listening?[0,-2]:[6*dx/d,5*dy/d];
    if(now>this.nextBlink){
      this.blinkEnd=now+95;
      this.nextBlink=now+2200+Math.random()*3800;
    }
    const blink=!calm&&now<this.blinkEnd ? .08 : 1;
    if(calm||mode==='quiet')return {gaze,blink};
    const pulse=(end,duration)=>Math.sin(Math.PI*bound((end-now)/duration,0,1));
    const wave=mode==='playful'?Math.sin((this.waveEnd-now)*.041)*pulse(this.waveEnd,390):0;
    const lean=listening?0:dx/d*.12*bound(1-d/230,0,1);
    const jump=mode==='playful'?pulse(this.jumpEnd,320)*9:0;
    return {gaze,blink,squeeze:pulse(this.rushEnd,225)*.17,
      turn:lean+wave*.22,y:body.y+6*pulse(this.nodEnd,350)-jump};
  }
}
