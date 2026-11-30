// Openings are attached to a real wall segment, using metre controls in the UI.
export function placeOpening(walls,point,width,kind="door",exclude=null){
  if(!Number.isFinite(width)||width<=0)throw new Error("Opening width must be positive");
  let best=null;
  for(const wall of walls)for(let segment=0;segment<wall.points.length-1;segment++){
    const a=wall.points[segment],b=wall.points[segment+1],dx=b[0]-a[0],dy=b[1]-a[1];
    const length=Math.hypot(dx,dy);if(length<.05)continue;
    const half=Math.min(width,length)/length/2;
    const center=Math.max(half,Math.min(1-half,((point[0]-a[0])*dx+(point[1]-a[1])*dy)/(length*length)));
    const start=center-half,end=center+half;
    const distance=Math.hypot(point[0]-a[0]-center*dx,point[1]-a[1]-center*dy);
    if(!best||distance<best.distance)best={wall,distance,opening:{kind,segment,start,end,loss:kind==="window"?2:0,passable:kind!=="window"}};
  }
  if(best)best.overlap=best.wall.openings.some(o=>o!==exclude&&o.segment===best.opening.segment&&o.start<best.opening.end-1e-9&&o.end>best.opening.start+1e-9);
  return best;
}
export function openingMetrics(wall,opening){
  const a=wall.points[opening.segment],b=wall.points[opening.segment+1];
  const length=Math.hypot(b[0]-a[0],b[1]-a[1]);
  return {length,width:(opening.end-opening.start)*length,center:(opening.start+opening.end)*length/2};
}
export function resizeOpening(wall,opening,width,center){
  const {length}=openingMetrics(wall,opening);
  if(!Number.isFinite(width)||width<=0||width>length||center<width/2||center>length-width/2)throw new Error("Opening must fit within its wall segment");
  const start=(center-width/2)/length,end=(center+width/2)/length;
  if(wall.openings.some(o=>o!==opening&&o.segment===opening.segment&&o.start<end-1e-9&&o.end>start+1e-9))throw new Error("Openings cannot overlap");
  return {start,end};
}
