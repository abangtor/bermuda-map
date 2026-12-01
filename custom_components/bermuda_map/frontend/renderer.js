const NS = "http://www.w3.org/2000/svg";
export function svgNode(tag, attrs = {}, text) {
  const node = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
  if (text !== undefined) node.textContent = text;
  return node;
}
const points = ps => ps.map(p => p.join(",")).join(" ");
const title = (node, label) => { node.append(svgNode("title", {}, label)); return node; };
// Architectural symbols in wall-local metres. Swing is a symbol, not door state.
export function drawOpening(wall,opening,{selected=false,touch=false,preview=false,invalid=false}={}){
  const a=wall.points[opening.segment],b=wall.points[opening.segment+1];
  const dx=b[0]-a[0],dy=b[1]-a[1],width=(opening.end-opening.start)*Math.hypot(dx,dy);
  const kind=opening.kind??(opening.passable?"door":"window"),depth=Math.max(.12,wall.thickness),half=depth/2;
  const color=invalid?"#ed6d7e":selected?"#fff":kind==="window"?"#67c7ff":opening.passable?"#39cba4":"#f9b24c";
  const group=svgNode("g",{"data-symbol":kind,transform:`translate(${a[0]+dx*opening.start} ${a[1]+dy*opening.start}) rotate(${Math.atan2(dy,dx)*180/Math.PI})`,...(preview?{"pointer-events":"none",opacity:.75}:{})});
  group.append(svgNode("title",{},`${kind}: ${width.toFixed(2)} m · ${opening.loss} dB · ${opening.passable?"passable":"blocks movement"}`));
  const line=(tag,attrs)=>svgNode(tag,{fill:"none",stroke:color,"stroke-width":1.6,"vector-effect":"non-scaling-stroke",...attrs});
  // A broad transparent hit corridor keeps selection and dragging easy on phones.
  if(!preview)group.append(svgNode("line",{"data-opening-hit":"",x1:0,y1:0,x2:width,y2:0,stroke:"transparent","stroke-width":touch?32:14,"vector-effect":"non-scaling-stroke","pointer-events":"stroke"}));
  const ink=svgNode("g",{"data-opening-ink":"","pointer-events":"none"});
  if(selected)ink.append(line("line",{x1:0,y1:0,x2:width,y2:0,"stroke-width":8,"stroke-opacity":.18}));
  for(const x of [0,width])ink.append(line("line",{x1:x,y1:-half-.04,x2:x,y2:half+.04,"stroke-width":2.5}));
  if(kind==="door"){
    ink.append(line("line",{x1:0,y1:0,x2:width,y2:0,"stroke-opacity":.45,"stroke-width":1,"stroke-dasharray":"4 4"}));
    const door=svgNode("g",{"data-door-orientation":"",transform:`translate(${opening.hinge_flipped?width:0} 0) scale(${opening.hinge_flipped?-1:1} ${opening.swing_flipped?-1:1})`});
    const leaf=Math.min(.045,width/10);
    door.append(line("path",{"data-door-leaf":"",d:`M 0 0 L 0 ${width} L ${leaf} ${width} L ${leaf} 0 Z`}));
    door.append(line("path",{"data-door-swing":"",d:`M ${width} 0 A ${width} ${width} 0 0 1 0 ${width}`,"stroke-width":1,"stroke-opacity":.8}));
    door.append(svgNode("circle",{cx:0,cy:0,r:.035,fill:color}));
    ink.append(door);
  }else if(kind==="window"){
    ink.append(line("rect",{"data-window-frame":"",x:0,y:-half,width,height:depth}));
    for(const y of [-half*.35,half*.35])ink.append(line("line",{"data-window-glazing":"",x1:0,y1:y,x2:width,y2:y,"stroke-width":1}));
  }else ink.append(line("line",{x1:0,y1:0,x2:width,y2:0,"stroke-dasharray":"4 4","stroke-width":1}));
  group.append(ink);return group;
}
// Real transparent wall gaps preserve floor-plan images, unlike painted-over lines.
export function solidWallRanges(wall,segment){
  const cuts=wall.openings.filter(o=>o.segment===segment).sort((a,b)=>a.start-b.start);
  const ranges=[];let cursor=0;
  for(const o of cuts){if(o.start>cursor)ranges.push([cursor,o.start]);cursor=Math.max(cursor,o.end);}
  if(cursor<1)ranges.push([cursor,1]);return ranges;
}
export function defaultView(model,floor){
  const margin=(model.options.outside_margin??0)/100;
  return [-floor.width*margin-.5,-floor.height*margin-.5,
          floor.width*(1+2*margin)+1,floor.height*(1+2*margin)+1];
}
export function draw(svg, model, floor, live, config = {}) {
  svg.replaceChildren();
  const view = config.view ?? defaultView(model,floor);
  svg.setAttribute("viewBox", view.join(" ")); svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `${floor.name} Bluetooth location map. Positions are approximate.`);
  const touch=window.matchMedia("(pointer: coarse)").matches;
  const matrix=svg.getScreenCTM();
  const hitRadius=touch&&matrix?22/Math.max(.01,Math.hypot(matrix.a,matrix.b)):.13;
  const grid = svgNode("pattern", {id: "bm-grid", width: 1, height: 1, patternUnits: "userSpaceOnUse"});
  grid.append(svgNode("path", {d: "M 1 0 L 0 0 0 1", fill: "none", stroke: "#71839c", "stroke-opacity": .18, "stroke-width": .02}));
  const defs = svgNode("defs"); defs.append(grid); svg.append(defs);
  svg.append(svgNode("rect", {x: 0, y: 0, width: floor.width, height: floor.height, fill: "url(#bm-grid)", stroke: "#61758b", "stroke-width": .03}));
  if(model.options.outside_margin>0){
    const v=defaultView(model,floor);
    svg.append(svgNode("rect",{x:v[0]+.5,y:v[1]+.5,width:v[2]-1,height:v[3]-1,
      fill:"none",stroke:"#bc8fe0","stroke-width":.035,"stroke-dasharray":".2 .15","pointer-events":"none"}));
  }
  const bg = floor.background;
  if (bg && config.image) svg.append(svgNode("image", {href: config.image, x: bg.x, y: bg.y,
    width: bg.width, height: bg.height, opacity: bg.opacity, preserveAspectRatio: "none"}));
  for (const [kind, color] of [["walkable", "#4ac7c8"], ["excluded", "#ed6d7e"]]) {
    floor[kind].forEach((ps,index)=>svg.append(svgNode("polygon", {"data-kind":kind,"data-id":index,points: points(ps), fill: color, "fill-opacity": .12, stroke: color, "stroke-width": .04})));
  }
  for (const room of floor.rooms) {
    const group = svgNode("g", {"data-kind": "room", "data-id": room.id});
    group.append(svgNode("polygon", {points: points(room.points), fill: "#6eabe4", "fill-opacity": .07,
      stroke: config.selected?.id === room.id ? "#fff" : "#6eabe4", "stroke-width": .04}));
    const mid = room.points.reduce((a,p) => [a[0]+p[0]/room.points.length,a[1]+p[1]/room.points.length], [0,0]);
    group.append(svgNode("text", {x: mid[0], y: mid[1], fill: "#8eadd1", "font-size": .3, "text-anchor": "middle"}, room.name)); svg.append(group);
  }
  for (const wall of floor.walls) {
    const group = svgNode("g", {"data-kind": "wall", "data-id": wall.id});
    if(touch)group.append(svgNode("polyline",{points:points(wall.points),fill:"none",stroke:"transparent","stroke-width":22,"vector-effect":"non-scaling-stroke","pointer-events":"stroke"}));
    const wallColor=config.selected?.kind==="wall"&&config.selected.id===wall.id?"#fff":"#afbbc9";
    for(let segment=0;segment<wall.points.length-1;segment++){
      const a=wall.points[segment],b=wall.points[segment+1];
      for(const [start,end] of solidWallRanges(wall,segment))group.append(title(svgNode("line",{
        "data-wall-solid":"",x1:a[0]+(b[0]-a[0])*start,y1:a[1]+(b[1]-a[1])*start,
        x2:a[0]+(b[0]-a[0])*end,y2:a[1]+(b[1]-a[1])*end,
        stroke:wallColor,"stroke-width":Math.max(.08,wall.thickness),"stroke-linecap":"butt"}),`${wall.material}: ${wall.loss} dB`));
    }
    for(const [index,opening] of wall.openings.entries()){
      const op=svgNode("g",{"data-kind":"opening","data-id":wall.id,"data-opening":index});
      op.append(drawOpening(wall,opening,{touch,selected:config.selected?.kind==="opening"&&config.selected.id===wall.id&&config.selected.opening===index}));group.append(op);
    }
    svg.append(group);
  }
  for (const scanner of model.scanners.filter(s => s.floor_id === floor.id)) {
    const fresh = (live?.readings ?? []).some(r => r.scanner_id === scanner.id && r.age < model.options.max_age);
    const g = svgNode("g", {"data-kind":"scanner","data-id":scanner.id});
    if(touch)g.append(svgNode("circle",{cx:scanner.x,cy:scanner.y,r:hitRadius,fill:"transparent"}));
    g.append(title(svgNode("rect", {x:scanner.x-.14,y:scanner.y-.14,width:.28,height:.28,rx:.04,
      fill:fresh?"#38cdb3":"#7a8796",stroke:config.selected?.id===scanner.id?"white":"#172738","stroke-width":.05}),`${scanner.name}: ${fresh?"receiving":"no fresh selected target"}`));
    g.append(svgNode("text", {x:scanner.x+.2,y:scanner.y+.1,fill:"#8fcecb","font-size":.23},scanner.name+(scanner.group?` [${scanner.group}]`:"")));svg.append(g);
  }
  for (const target of model.targets.filter(t => t.floor_id === floor.id || live?.positions?.[t.id]?.floor_id === floor.id)) {
    const position = live?.positions?.[target.id]; if (!position) continue;
    const center = position.x !== null && position.x !== undefined ? [position.x,position.y] : position.modes?.[0];
    if (!center) continue;
    const g = svgNode("g", {"data-kind":"target","data-id":target.id,"pointer-events":"none"});
    const color = target.color;
    if (position.uncertainty) g.append(svgNode("circle", {cx:center[0],cy:center[1],r:position.uncertainty,fill:color,"fill-opacity":.07,stroke:color,"stroke-opacity":.35,"stroke-width":.025,"stroke-dasharray":".12 .1"}));
    if (position.trail?.length) g.append(svgNode("polyline", {points:points(position.trail),fill:"none",stroke:color,"stroke-opacity":.4,"stroke-width":.04}));
    if (position.x !== null) g.append(title(svgNode("circle",{cx:center[0],cy:center[1],r:.14,fill:color}),`${target.name}: ${position.status}`));
    else g.append(svgNode("text",{x:center[0],y:center[1],fill:color,"font-size":.4},"?"));
    g.append(svgNode("text",{x:center[0]+.2,y:center[1]-.2,fill:color,"font-size":.3},target.name));svg.append(g);
  }
  if(config.selected){
    const {kind,id}=config.selected;
    const selected=kind==="wall"?floor.walls.find(w=>w.id===id)?.points:kind==="room"?floor.rooms.find(r=>r.id===id)?.points:
      ["walkable","excluded"].includes(kind)?floor[kind][Number(id)]:null;
    selected?.forEach((p,index)=>svg.append(svgNode("circle",{"data-kind":kind,"data-id":id,"data-vertex":index,
      cx:p[0],cy:p[1],r:Math.max(.13,hitRadius),"fill-opacity":touch?.45:1,fill:"#fff",stroke:"#137c88","stroke-width":.04})));
  }
  if (config.draft?.length) {
    svg.append(svgNode("polyline",{points:points(config.draft),fill:"none",stroke:"#ffc563","stroke-width":.06,"stroke-dasharray":".12 .08"}));
    for (const p of config.draft) svg.append(svgNode("circle",{cx:p[0],cy:p[1],r:.08,fill:"#ffc563"}));
  }
}
export function worldPoint(svg,event) {
  const matrix = svg.getScreenCTM(); if (!matrix) return [0,0];
  const p = new DOMPoint(event.clientX,event.clientY).matrixTransform(matrix.inverse()); return [p.x,p.y];
}
