import {svgNode} from "./renderer.js";

export function calibrationFitMessage(fit) {
  if(!fit)return "";
  const a=fit.before??{}, b=fit.after??{};
  let text=fit.reason??(fit.improved?"Validation improved. You can apply this fit.":
    "Validation did not improve. Add well-separated spots on both sides of walls and fit again.");
  if(a.median_rssi_error!=null&&b.median_rssi_error!=null)
    text+=` Signal error: ${a.median_rssi_error} → ${b.median_rssi_error} dB (lower is better).`;
  if(a.median_position_error!=null&&b.median_position_error!=null)
    text+=` Static position error: ${a.median_position_error} → ${b.median_position_error} m (lower is better).`;
  return text;
}

// Local animation is advisory: only HA can confirm that a point was recorded.
export function calibrationProgress(session, pending, received, now=performance.now()) {
  if(!session)return null;
  const capture=session.capture;
  if(session.capturing){
    const remaining=capture?Math.max(0,capture.remaining-Math.max(0,now-received)/1000):0;
    return {point:capture,phase:"capturing",seconds:Math.ceil(remaining),
      fraction:capture?Math.max(0,Math.min(1,remaining/capture.duration)):0,
      message:remaining>0?`Hold still at the marked spot · ${Math.ceil(remaining)}s remaining`:
        "Keep holding still · waiting for Home Assistant to confirm the recording"};
  }
  if(pending)return {point:pending,phase:"ready",message:"Move to the marked spot with your beacon. When you are there, press Start recording."};
  if(session.fit&&Object.keys(session.fit).length)return {phase:"fit",message:calibrationFitMessage(session.fit)};
  if(session.last_capture)return {point:session.last_point,phase:session.last_capture==="Point recorded"?"recorded":"retry",
    message:session.last_capture==="Point recorded"?`Point ${session.points} recorded. You can move now. Choose another spot${session.points>=5?" or press Fit":" (at least 5 points needed)"}.`:
      `${session.last_capture}. No point saved. Stay here to retry or choose another spot.`};
  return {phase:"choose",message:"Choose a known spot on the map. Then move there with your beacon before starting the recording."};
}

export function drawCalibration(svg, progress, floorId) {
  svg.querySelector("[data-calibration-marker]")?.remove();
  const p=progress?.point;if(!p||p.floor_id!==floorId)return;
  const group=svgNode("g",{"data-calibration-marker":progress.phase,transform:`translate(${p.x} ${p.y})`,"pointer-events":"none"});
  const color=progress.phase==="recorded"?"#38cdb3":"#ffc563";
  group.append(svgNode("circle",{r:.52,fill:"#142437","fill-opacity":.95,stroke:color,"stroke-opacity":.3,"stroke-width":.09}));
  if(progress.phase==="capturing")group.append(svgNode("circle",{r:.52,fill:"none",stroke:color,"stroke-width":.09,pathLength:100,
    "stroke-dasharray":`${progress.fraction*100} 100`,transform:"rotate(-90)","data-calibration-ring":""}));
  group.append(svgNode("text",{"text-anchor":"middle",y:.09,fill:color,"font-size":.28,"font-weight":"bold"},
    progress.phase==="capturing"?`${progress.seconds}s`:progress.phase==="recorded"?"✓":"Here"));
  svg.append(group);
}
