const sin=Math.sin,pi=Math.PI;
const unit=x=>Math.max(0,Math.min(1,x));
const wave=x=>sin(pi*unit(x))**2;

export function expression(state,ms,level=0,dir=-1){
  if(state==='listening')return {gaze:[0,-3],squeeze:.02+.115*level,dy:-14*level,open:1.22};
  if(state==='waiting')return {gaze:[0,-4],turn:.2,dy:-7,open:1.23};
  if(state==='sleep')return {gaze:[0,6],blink:.04,squeeze:.08,turn:-.16};
  if(state==='thinking'){
    if(ms<1500)return {gaze:[4,-12],dy:-6*unit(ms/600),turn:.1};
    const cycle=(ms-1500)/3200,i=Math.floor(cycle),u=cycle-i;
    const sign=dir*(i%2?-1:1),span=i%2?38:59;
    const path=wave(u/.78),tap=wave((u-.78)/.18);
    const step=Math.abs(sin(4*pi*u/.78))*unit((.78-u)*20);
    return {dx:sign*span*path,dy:-9*step+7*tap,turn:sign*(.21*sin(4*pi*u/.78)*path-.38*tap),
      gaze:u<.5?[sign*10,-8]:[dir*10,3],tap};
  }
  return {};
}

export function gesture(name,ms,quiet=false,dir=1){
  const duration={proud:930,sorry:1120,puzzled:1200,greet:1150,cut:550,breath:1200}[name];
  if(quiet||!(ms>=0&&ms<duration))return null;
  const u=ms/duration,k=wave(u);
  switch(name){
    case 'proud':return {dy:10*wave(u/.2)-46*wave((u-.13)/.64)+8*wave((u-.74)/.26),
      squeeze:.13*wave(u/.2)+.12*wave((u-.74)/.26),gaze:[0,-9],splash:wave((u-.56)/.44)};
    case 'sorry':return {dy:28*k,turn:-.15*k,squeeze:.13*k,gaze:[-3,13],drop:unit((u-.23)/.58)};
    case 'puzzled':return {turn:-.42*k,gaze:[9,-9],squint:k,question:unit(u*2.5),opacity:unit((1-u)*5)};
    case 'greet':return {dx:dir*85*(1-unit(u*2.6))**2,turn:.36*sin(6*pi*u)*k,dy:-8*k,
      gaze:[0,-3],wave:k*sin(6*pi*u),opacity:unit(u*6)};
    case 'cut':return {squeeze:.12*wave(u/.5),gaze:[0,-3],open:1+.38*k};
    case 'breath':return {squeeze:-.046*k,dy:-3*k,gaze:[dir*9*k,-5*k]};
  }
}
