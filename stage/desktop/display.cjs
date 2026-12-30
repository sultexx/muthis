// One global physical point identifies the capture monitor. Its marks are already local.
function monitor(screen, point) {
  if (Array.isArray(point) && point.length===2 && point.every(v=>Number.isSafeInteger(v) && Math.abs(v)<=32768)) {
    const {x,y}=screen.screenToDipPoint({x:point[0],y:point[1]});
    const display=screen.getAllDisplays().find(({bounds:b})=>
      x>=b.x && y>=b.y && x<b.x+b.width && y<b.y+b.height);
    if (display) return display;
  }
  return screen.getPrimaryDisplay();
}
module.exports={monitor};
