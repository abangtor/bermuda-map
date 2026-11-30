// The HA custom-panel wrapper may have auto height; percentages alone do not
// establish a scrollport. Bound only the standalone panel, never the dashboard/card/page.
function parentElement(node){return node.parentElement??node.getRootNode()?.host??null;}
export function bindPanelViewport(host){
  let stopped=false,frame=0;
  const ancestors=[];
  for(let node=parentElement(host);node&&ancestors.length<6;node=parentElement(node))ancestors.push(node);
  const update=()=>{
    frame=0;if(stopped||!host.isConnected)return;
    const visual=window.visualViewport;
    let bottom=visual?visual.offsetTop+visual.height:window.innerHeight;
    // Respect a deliberately smaller embedding container too. Do not use the
    // resolved pixel height of an auto-height ancestor: that caused the original
    // content-dependent loop. Typed CSS retains the distinction from "auto".
    for(const node of ancestors){
      const style=getComputedStyle(node);
      const specified=node.computedStyleMap?.().get("height")?.toString()??node.style.height;
      const bounded=specified&&!/^(auto|min-content|max-content|fit-content)$/.test(specified);
      if((bounded||/px$/.test(style.maxHeight))&&node.getBoundingClientRect().height>0)
        bottom=Math.min(bottom,node.getBoundingClientRect().bottom);
    }
    const top=Math.max(0,host.getBoundingClientRect().top);
    // HA can pad its custom-panel wrapper for safe areas. Do not let that padding
    // become a few extra pixels of document scrolling after fitting the child.
    const inset=ancestors.reduce((sum,node)=>{
      const style=getComputedStyle(node);
      return sum+(parseFloat(style.paddingBottom)||0)+(parseFloat(style.borderBottomWidth)||0);
    },0);
    const height=Math.max(0,Math.floor(bottom-top-inset));
    const value=`${height}px`;
    if(host.style.getPropertyValue("--bm-viewport-height")!==value)
      host.style.setProperty("--bm-viewport-height",value);
  };
  const schedule=()=>{if(!stopped&&!frame)frame=requestAnimationFrame(update);};
  host.setAttribute("data-viewport-bound","");
  const observer=new ResizeObserver(schedule);
  for(const node of ancestors)observer.observe(node);
  window.addEventListener("resize",schedule);
  window.addEventListener("scroll",schedule,true);
  window.visualViewport?.addEventListener("resize",schedule);
  window.visualViewport?.addEventListener("scroll",schedule);
  update();
  return ()=>{
    stopped=true;cancelAnimationFrame(frame);observer.disconnect();
    window.removeEventListener("resize",schedule);window.removeEventListener("scroll",schedule,true);
    window.visualViewport?.removeEventListener("resize",schedule);
    window.visualViewport?.removeEventListener("scroll",schedule);
    host.removeAttribute("data-viewport-bound");host.style.removeProperty("--bm-viewport-height");
  };
}
