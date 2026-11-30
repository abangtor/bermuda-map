const NS = "http://www.w3.org/2000/svg";
export function svgNode(tag, attrs = {}, text) {
  const node = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
  if (text !== undefined) node.textContent = text;
  return node;
}
const points = ps => ps.map(p => p.join(",")).join(" ");
const title = (node, label) => { node.append(svgNode("title", {}, label)); return node; };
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
    group.append(title(svgNode("polyline", {points: points(wall.points), fill: "none", stroke: config.selected?.kind === "wall" && config.selected.id === wall.id ? "#fff" : "#afbbc9",
      "stroke-width": Math.max(.08,wall.thickness), "stroke-linejoin": "round"}), `${wall.material}: ${wall.loss} dB`));
    for (const [index,opening] of wall.openings.entries()) {
      const a = wall.points[opening.segment], b = wall.points[opening.segment+1];
      const start = a.map((v,i) => v + (b[i]-v)*opening.start), end = a.map((v,i) => v + (b[i]-v)*opening.end);
      const kind=opening.kind??(opening.passable?"door":"window");
      const op=svgNode("g",{"data-kind":"opening","data-id":wall.id,"data-opening":index});
      const selected=config.selected?.kind==="opening"&&config.selected.id===wall.id&&config.selected.opening===index;
      op.append(svgNode("line",{x1:start[0],y1:start[1],x2:end[0],y2:end[1],stroke:"transparent","stroke-width":touch?32:14,"vector-effect":"non-scaling-stroke","pointer-events":"stroke"}));
      op.append(title(svgNode("line", {x1:start[0],y1:start[1],x2:end[0],y2:end[1],stroke:selected?"#fff":kind==="window"?"#67c7ff":opening.passable?"#39cba4":"#f9b24c","stroke-width":Math.max(.15,wall.thickness+.04),...(kind==="window"?{"stroke-dasharray":".12 .06"}:{})}),`${kind}: ${opening.loss} dB · ${opening.passable?"passable":"blocks movement"}`));
      group.append(op);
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
