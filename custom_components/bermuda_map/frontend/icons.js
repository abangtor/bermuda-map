// Bundled stroke icons: no icon font, CDN or HA frontend private imports.
const paths = {
  flipHinge:"M12 2v20M3 7l5 10V7H3zm18 0-5 10V7h5M3 4h5m-5 0 2-2m-2 2 2 2M21 20h-5m5 0-2-2m2 2-2 2",
  flipSwing:"M2 12h20M7 3l10 5H7V3zm0 18 10-5H7v5M4 3v5m0-5-2 2m2-2 2 2M20 21v-5m0 5-2-2m2 2 2-2",
  group:"M3 3h7v7H3zM14 14h7v7h-7zM14 3h7v7h-7zM3 14h7v7H3zM10 6h4M6 10v4m4 4h4m4-8v4",
  ungroup:"M3 3h7v7H3zM14 14h7v7h-7zM14 3h7v7h-7zM3 14h7v7H3zM2 2l20 20",
  close:"M6 6l12 12M18 6L6 18",
  angle:"M4 3v17h17M4 20L20 4M4 13a7 7 0 0 1 7 7",
  pan:"M8 11V5a1.5 1.5 0 0 1 3 0v6m0-4a1.5 1.5 0 0 1 3 0v4m0-3a1.5 1.5 0 0 1 3 0v4m0-2a1.5 1.5 0 0 1 3 0v5c0 4-3 6-6 6h-2c-2 0-3-1-4-3l-4-6c-1-2 1-3 2-2l2 2",
  select:"M5 3l14 9-7 1-3 7z",
  scanner:"M9 14h6v6H9zM12 14V8m-3 2a4 4 0 0 1 6 0M6 7a8 8 0 0 1 12 0",
  door:"M5 21V3h14v18M9 21V5l8-2v18zm5-9h1",
  window:"M3 4h18v16H3zM12 4v16M3 12h18",
  wall:"M3 4h18v16H3zM3 9h18M3 15h18M9 4v5m6 0v6M9 15v5",
  room:"M4 3h16v18h-5m-6 0H4V3m5 18v-5h6v5",
  walkable:"M8 10c-3 0-4 7-1 8s4-7 1-8zm8-5c-3 0-4 7-1 8s4-7 1-8M9 5v1m9 12v1",
  excluded:"M4 4l16 16M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0",
  scale:"M3 8h18v9H3zM7 8v4m4-4v6m4-6v4m4-4v6",
  calibrate:"M12 2v5m0 10v5M2 12h5m10 0h5M19 12a7 7 0 1 1-14 0 7 7 0 0 1 14 0M12 11v2",
  finish:"M4 12l5 5L20 6",
  undo:"M9 5L3 10l6 5M3 10h10a7 7 0 0 1 7 7",
  redo:"M15 5l6 5-6 5m6-5h-10a7 7 0 0 0-7 7",
  zoomIn:"M10 4a6 6 0 1 1 0 12 6 6 0 0 1 0-12m5 11 6 6M7 10h6m-3-3v6",
  zoomOut:"M10 4a6 6 0 1 1 0 12 6 6 0 0 1 0-12m5 11 6 6M7 10h6",
  fit:"M4 9V4h5m6 0h5v5M4 15v5h5m6 0h5v-5",
  settings:"M4 6h16M4 12h16M4 18h16M8 4v4m8 2v4m-6 2v4",
  menu:"M4 6h16M4 12h16M4 18h16",
  save:"M4 3h13l4 4v14H3V3h1m3 0v6h10V3M7 21v-8h10v8",
  reload:"M20 8a9 9 0 1 0 0 8m0-13v5h-5",
  upload:"M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6",
  download:"M12 3v13m-5-5 5 5 5-5M4 17v4h16v-4",
  remove:"M5 6h14M9 6V3h6v3M7 6l1 15h8l1-15M10 10v7m4-7v7",
};
export function actionIcon(name){
  if(!paths[name])return null;
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
  for(const [key,value] of Object.entries({viewBox:"0 0 24 24",class:"action-icon",fill:"none",stroke:"currentColor","stroke-width":1.7,"stroke-linecap":"round","stroke-linejoin":"round","aria-hidden":"true",focusable:"false"}))svg.setAttribute(key,value);
  const path=document.createElementNS(svg.namespaceURI,"path");path.setAttribute("d",paths[name]);svg.append(path);return svg;
}
export function iconForLabel(label){
  return ({"+":"zoomIn","−":"zoomOut",Fit:"fit","Finish shape":"finish","Remove last point":"undo","Cancel drawing":"remove",Undo:"undo",Redo:"redo",Reload:"reload",Menu:"menu",
    "Saved":"save","Saving…":"save","Save changes *":"save","Show controls":"settings","Hide controls":"settings",
    "Export configuration":"download","Export with backgrounds":"download","Delete selected":"remove"})[label];
}
