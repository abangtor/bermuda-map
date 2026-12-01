import {preferenceKey, readPreferences, writePreferences} from "./preferences.js";
import {calibrationProgress, drawCalibration} from "./calibration-ui.js";
import {clone, command, imageBlob, upload, download, el, button, select, field} from "./api.js";
import {draw, drawOpening, svgNode, worldPoint, defaultView} from "./renderer.js";
import {styles} from "./styles.js";
import {actionIcon} from "./icons.js";
import {placeOpening, openingMetrics, resizeOpening} from "./openings.js";
import {wallEndpoint} from "./drawing.js";
import {bindPanelViewport} from "./viewport.js";
import {keepDraft, recoverDraft, forgetDraft} from "./drafts.js";
import {exportBundle, prepareImport, applyImport, MAX_BUNDLE_BYTES} from "./bundle.js";

const TOOLS = [["pan","Pan"],["select","Select / move"],["scanner","Place scanner"],["wall","Wall"],["door","Door"],["window","Window"],["room","Room"],["walkable","Walkable"],["excluded","Exclude"],["scale","Scale image"],["calibrate","Calibration point"]];
const MATERIALS = {drywall:3, brick:7, concrete:12, glass:2, wood:3, custom:4};
const uid = () => crypto.randomUUID?.() ?? [...crypto.getRandomValues(new Uint8Array(16))].map(v=>v.toString(16).padStart(2,"0")).join("");

export class BermudaMapView extends HTMLElement {
  constructor(){
    super();this.attachShadow({mode:"open"});this.readOnly=false;this.tool="pan";this.floorId=null;
    this.images=new Map();this.loadingImages=new Set();this.draft=[];this.undoStack=[];this.redoStack=[];
    this.addEventListener("keydown",event=>this.keyboardShortcut(event));
    this.dirty=false;this.snap=true;this.selected=null;this.view=null;this.error="";this.retry=null;
    this.editGeneration=0;this.saving=false;this.recoveryDraft=null;
    this.preferences={open:{}};this.preferencesKey=null;this.controlsOverride=null;this.sidebarState=null;this.finishingDraft=false;this.lastDrawingClick=null;
    this.openingWidth=.9;this.groupSelection=new Set();this.scannerFilter="";this.wallCursor=null;this.wallControl=false;this.angleLock=false;this.touches=new Map();this.pinching=false;
    this.wallKey=event=>{if(event.key==="Control"&&this.wallCursor){this.wallControl=event.type==="keydown";this.drawWallPreview();}};
    this.wallBlur=()=>{this.openingCursor=null;this.wallCursor=null;this.wallControl=false;this.drawWallPreview();this.drawOpeningPreview();};
    this.authGeneration=0;this.beforeUnload=event=>{if(this.dirty){event.preventDefault();event.returnValue="";}};
  }
  set hass(value){
    const changed=this._hass?.user?.id!==value?.user?.id;
    if(changed&&this._hass){this.savePreferences();forgetDraft(this._hass.connection);}
    this._hass=value;
    if(changed){this.groupSelection.clear();this.scannerFilter="";this.authGeneration++;this.teardown();this.data=null;this.model=null;this.dirty=false;this.undoStack=[];this.redoStack=[];this.recoveryDraft=null;this.controlsOverride=null;this.snap=true;this.angleLock=false;this.preferences={open:{}};this.preferencesKey=null;this.sidebarState=null;this.aside=null;this.clearImages();this.render();}
    if(this.isConnected&&!this.data&&!this.connecting)this.connect();
  }
  get hass(){return this._hass;}
  connectedCallback(){this.viewportCleanup?.();if(!this.readOnly)this.viewportCleanup=bindPanelViewport(this);window.addEventListener("beforeunload",this.beforeUnload);window.addEventListener("keydown",this.wallKey);window.addEventListener("keyup",this.wallKey);window.addEventListener("blur",this.wallBlur);if(this.hass&&!this.unsubscribe)this.connect();}
  disconnectedCallback(){this.viewportCleanup?.();this.viewportCleanup=null;this.savePreferences();this.rememberDraft();window.removeEventListener("beforeunload",this.beforeUnload);window.removeEventListener("keydown",this.wallKey);window.removeEventListener("keyup",this.wallKey);window.removeEventListener("blur",this.wallBlur);this.wallBlur();this.teardown();this.clearImages();}
  acceptLive(live){this.live=live;this.calibrationReceived=performance.now();if(!live?.calibration||live.calibration.capturing)this.calPoint=null;}
  teardown(){this.touches.clear();this.drag=null;this.pinching=false;clearInterval(this.calTimer);this.calTimer=null;this.calPoint=null;this.unsubscribe?.();this.unsubscribe=null;clearTimeout(this.retry);this.retry=null;}
  clearImages(){for(const url of this.images.values())URL.revokeObjectURL(url);this.images.clear();}
  async connect(){
    if(this.connecting||!this.hass)return;this.connecting=true;const authGeneration=this.authGeneration;
    try{
      const data=await this.hass.callWS({type:"bermuda_map/bootstrap"});
      if(!this.isConnected||authGeneration!==this.authGeneration)return;
      this.data=data;this.loadPreferences();if(!this.dirty)this.model=clone(data.map);this.acceptLive(data.live);this.error="";
      if(this.admin&&!this.dirty){
        const draft=recoverDraft(this.hass.connection,this.hass.user.id,data.entry_id);
        if(draft){
          if(draft.map.revision===data.map.revision){this.model=draft.map;this.floorId=draft.floorId;this.dirty=true;this.notice="Restored your unsaved navigation draft (memory only).";}
          else {this.recoveryDraft=draft;this.notice="An unsaved draft exists, but the saved map has changed. Recover explicitly or discard it.";}
        }
      }
      this.floorId=this.floorId??this.model.floors[0].id;
      this.unsubscribe?.();
      const unsubscribe=await this.hass.connection.subscribeMessage(message=>{
        if(authGeneration!==this.authGeneration)return;
        if(message.access_revoked){forgetDraft(this.hass.connection);this.teardown();this.data=null;this.model=null;this.clearImages();this.error="Location access revoked";this.render();return;}
        if(message.unloaded){this.teardown();this.data=null;this.render();this.retry=setTimeout(()=>this.connect(),2500);return;}
        this.acceptLive(message);
        if(message.map_revision!==this.model?.revision&&!this.dirty){this.refresh();return;}
        if(message.map_revision!==this.model?.revision)this.notice="Map changed elsewhere. Reload before saving.";
        this.drawMap();this.updateLive();
      },{type:"bermuda_map/subscribe"});
      if(!this.isConnected||authGeneration!==this.authGeneration){unsubscribe();return;}
      this.unsubscribe=unsubscribe;this.render();
    }catch(error){this.error=error.message??String(error);this.render();if(this.isConnected)this.retry=setTimeout(()=>this.connect(),5000);}
    finally{this.connecting=false;if(authGeneration!==this.authGeneration&&this.isConnected&&!this.data)this.retry=setTimeout(()=>this.connect(),0);}
  }
  async refresh(){
    if(this.refreshing)return;this.refreshing=true;const authGeneration=this.authGeneration;
    try{const data=await this.hass.callWS({type:"bermuda_map/bootstrap"});if(authGeneration!==this.authGeneration||!this.isConnected)return;this.data=data;
      if(!this.dirty){this.model=clone(data.map);this.acceptLive(data.live);this.render();}
    }catch(error){this.fail(error);}finally{this.refreshing=false;}
  }
  fail(error){this.error=error.message??String(error);this.render();}
  get admin(){return this.data?.is_admin&&!this.readOnly;}
  get floor(){return this.model?.floors.find(f=>f.id===this.floorId)??this.model?.floors[0];}
  get unplacedScanners(){const placed=new Set(this.model.scanners.map(s=>s.id));return this.data.discovered.scanners.filter(s=>!placed.has(s.id));}
  get editing(){return this.admin&&this.tool!=="pan";}
  remember(){if(this.notice==="Saved")this.notice="";this.editGeneration++;this.undoStack.push(clone(this.model));if(this.undoStack.length>40)this.undoStack.shift();this.redoStack=[];this.dirty=true;}
  rememberDraft(){if(this.admin&&this.dirty&&this.model)keepDraft(this.hass.connection,this.hass.user.id,this.data.entry_id,this.model,this.floorId);}
  change(action){if(!this.admin)return;this.remember();action();this.rememberDraft();this.render();}
  history(direction){
    const from=direction==="undo"?this.undoStack:this.redoStack,to=direction==="undo"?this.redoStack:this.undoStack;
    if(!from.length)return;
    if(this.notice==="Saved")this.notice="";
    to.push(clone(this.model));this.model=from.pop();this.model.revision=this.data.map.revision;
    this.editGeneration++;this.dirty=true;this.selected=null;this.rememberDraft();this.render();
  }
  async perform(action){try{await action();}catch(error){this.fail(error);}}
  async ask(label,initial=""){
    const dialog=el("dialog");const input=el("input",{value:initial,"aria-label":label});
    dialog.append(el("p",{text:label}),input);this.shadowRoot.append(dialog);
    return new Promise(resolve=>{
      let finished=false;const done=value=>{if(finished)return;finished=true;dialog.close();dialog.remove();resolve(value);};
      dialog.append(el("div",{class:"row"},[button("Cancel",()=>done(null)),button("OK",()=>done(input.value))]));
      dialog.addEventListener("cancel",event=>{event.preventDefault();done(null);});
      input.addEventListener("keydown",event=>{if(event.key==="Enter")done(input.value);});
      dialog.showModal();input.focus();input.select();
    });
  }
  async confirm(label){return (await this.ask(`${label} Type YES to confirm.`))==="YES";}
  keyboardShortcut(event){
    if(!this.admin||event.defaultPrevented||event.altKey||!(event.ctrlKey||event.metaKey)||this.shadowRoot.querySelector("dialog[open]"))return;
    // Keep native text undo/select behaviour inside form controls, including shadow DOM.
    if(event.composedPath().some(node=>node.matches?.("input,textarea,select,[contenteditable]:not([contenteditable=false])")))return;
    const key=event.key.toLowerCase();
    if(!["s","z","y"].includes(key))return;
    event.preventDefault();
    if(key==="s"){if(this.dirty&&!this.saving)this.perform(()=>this.save());}
    else this.history(key==="y"||event.shiftKey?"redo":"undo");
  }
  async save(){
    if(this.saving)return;
    const authGeneration=this.authGeneration,editGeneration=this.editGeneration;
    const submitted=clone(this.model);this.saving=true;this.render();
    try{
      const map=await command(this.hass,"save",{map:submitted,expected_revision:submitted.revision});
      if(authGeneration!==this.authGeneration||!this.isConnected)return;
      this.data.map=clone(map);this.error="";
      if(editGeneration===this.editGeneration){
        this.model=map;this.dirty=false;this.notice="Saved";forgetDraft(this.hass.connection);
      }else{
        this.model.revision=map.revision;this.dirty=true;this.notice="Earlier edits saved; newer changes are still unsaved.";this.rememberDraft();
      }
    }finally{this.saving=false;if(authGeneration===this.authGeneration&&this.isConnected)this.render();}
  }
  resetView(){this.view=null;this.drawMap();}
  zoom(factor,point){
    const f=this.floor;const v=this.view??defaultView(this.model,f);
    const p=point??[v[0]+v[2]/2,v[1]+v[3]/2];
    if(v[2]*factor<1||v[2]*factor>1000)return;
    this.view=[p[0]-(p[0]-v[0])*factor,p[1]-(p[1]-v[1])*factor,v[2]*factor,v[3]*factor];this.drawMap();
  }
  setTool(tool){this.openingCursor=null;if(tool!==this.tool&&["door","window"].includes(tool))this.openingWidth=tool==="window"?1.2:.9;this.wallCursor=null;this.lastDrawingClick=null;this.tool=tool;this.draft=[];this.selected=null;this.render();}
  get controlsVisible(){return !this.readOnly&&(this.controlsOverride??this.model?.options.show_editor_sidebar??true);}
  loadPreferences(){
    if(this.readOnly)return;
    const key=preferenceKey(this.hass.user.id,this.data.entry_id);
    if(this.preferencesKey===key)return;
    this.preferencesKey=key;this.preferences=readPreferences(key);
    this.snap=this.preferences.snap??true;this.angleLock=this.preferences.angleLock??false;
    this.controlsOverride=this.preferences.controlsOverride??null;this.sidebarState=null;this.aside=null;
  }
  sidebarKey(detail){return detail.dataset.section??detail.querySelector("summary")?.textContent;}
  savePreferences(){
    if(!this.preferencesKey||this.readOnly)return;
    const state=this.captureSidebar();
    if(state)this.sidebarState=state;
    this.preferences={open:state?.open??this.preferences.open,snap:this.snap,angleLock:this.angleLock};
    if(typeof this.controlsOverride==="boolean")this.preferences.controlsOverride=this.controlsOverride;
    writePreferences(this.preferencesKey,this.preferences);
  }
  captureSidebar(){
    if(!this.aside?.isConnected)return this.sidebarState;
    return {scroll:this.aside.scrollTop,open:{...this.preferences.open,...this.sidebarState?.open,
      ...Object.fromEntries([...this.aside.querySelectorAll("details")].map(d=>[this.sidebarKey(d),d.open]))}};
  }
  restoreSidebar(state){
    if(!this.aside)return;
    const open={...this.preferences.open,...state?.open};
    for(const detail of this.aside.querySelectorAll("details")){
      detail.open=open[this.sidebarKey(detail)]===true;
      detail.addEventListener("toggle",()=>{if(this.aside?.contains(detail))this.savePreferences();});
    }
    this.aside.scrollTop=state?.scroll??0;
  }
  async finishDraft(){
    if(this.finishingDraft||!this.admin)return;
    const ps=clone(this.draft),tool=this.tool;
    const minimum=tool==="wall"?2:3;
    if(!["wall","room","walkable","excluded"].includes(tool))return;
    if(ps.length<minimum){this.notice=`Add at least ${minimum} different points, then double-click or press Enter.`;this.render();return;}
    this.finishingDraft=true;const authGeneration=this.authGeneration;
    try{
      let name="";if(tool==="room"){name=await this.ask("Room name","Room");if(name===null)return;}
      if(authGeneration!==this.authGeneration||!this.admin)return;
      this.change(()=>{
        if(tool==="wall")this.floor.walls.push({id:uid(),points:ps,material:"drywall",loss:3,thickness:.15,openings:[]});
        else if(tool==="room")this.floor.rooms.push({id:uid(),name,area_id:"",points:ps});
        else this.floor[tool].push(ps);
      });
      this.lastDrawingClick=null;this.draft=[];this.render();
    }finally{this.finishingDraft=false;}
  }
  doubleClick(event){
    if(!this.admin||this.finishingDraft||!this.draft.length||!["wall","room","walkable","excluded"].includes(this.tool))return;
    event.preventDefault();event.stopPropagation();
    // A native double-click contains two pointer-up events. Keep its endpoint only once,
    // including slight pointer jitter when grid snapping is disabled.
    if(this.lastDraftPointAdded&&this.draft.length>1){
      const a=new DOMPoint(...this.draft.at(-2)).matrixTransform(this.svg.getScreenCTM());
      const b=new DOMPoint(...this.draft.at(-1)).matrixTransform(this.svg.getScreenCTM());
      if(Math.hypot(a.x-b.x,a.y-b.y)<=6)this.draft.pop();
    }
    this.perform(()=>this.finishDraft());
  }
  render(){
    this.touches.clear();this.pinching=false;this.drag=null;
    this.sidebarState=this.captureSidebar();
    const root=this.shadowRoot,focused=root.activeElement;
    const restoreFocus=focused===this.svg||focused?.closest(".toolbar,header")&&focused.tagName==="BUTTON";
    const focusLabel=focused?.getAttribute("aria-label");
    root.replaceChildren(el("style",{text:styles}));
    if(!this.model||!this.data){root.append(el("div",{class:"empty",text:this.error||"Connecting to Bermuda Map…"}));return;}
    const shell=el("div",{class:this.readOnly?"card":"panel"});
    const floorSelect=select(this.model.floors.map(f=>[f.id,f.name]),this.floor.id,value=>{this.floorId=value;this.groupSelection.clear();this.scannerFilter="";this.view=null;this.draft=[];this.selected=null;this.render();});
    floorSelect.setAttribute("aria-label","Floor");
    const header=el("header",{},[]);
    if(!this.readOnly)header.append(button("Menu",()=>this.dispatchEvent(new CustomEvent("hass-toggle-menu",{bubbles:true,composed:true})),{class:"header-icon","aria-label":"Toggle Home Assistant menu"}));
    header.append(el("h2",{text:this.config?.title??"Bermuda Map"}),el("label",{class:"floor-picker"},[el("span",{text:"Floor"}),floorSelect]));
    if(!this.readOnly){
      const headerActions=el("div",{class:"header-actions",role:"group","aria-label":"Map settings and save"});
      headerActions.append(button(this.controlsVisible?"Hide controls":"Show controls",()=>{this.controlsOverride=!this.controlsVisible;this.savePreferences();this.render();},{"aria-expanded":String(this.controlsVisible)}));
      if(this.admin)headerActions.append(button(this.saving?"Saving…":this.dirty?"Save changes *":"Saved",()=>this.perform(()=>this.save()),{disabled:!this.dirty||this.saving,class:`save-action ${this.dirty?"unsaved":""}`,title:this.dirty?"Save changes (Ctrl/⌘ S)":"All changes saved"}),
        button("Reload",()=>this.perform(async()=>{if(!this.dirty||await this.confirm("Discard unsaved edits?")){this.dirty=false;this.undoStack=[];this.redoStack=[];this.recoveryDraft=null;forgetDraft(this.hass.connection);await this.refresh();}}),{disabled:this.saving,class:"header-icon"}));
      header.append(headerActions);
    }
    shell.append(header);
    if(this.error)shell.append(el("div",{class:"error",text:this.error}));
    if(this.notice)shell.append(el("div",{class:"notice",text:this.notice}));
    if(this.admin&&this.recoveryDraft)shell.append(el("div",{class:"row"},[
      button("Recover navigation draft",()=>this.perform(async()=>{
        if(await this.confirm("Recover the old draft over the current map? Saving will still be required.")){
          this.remember();this.model=clone(this.recoveryDraft.map);this.model.revision=this.data.map.revision;
          this.recoveryDraft=null;this.notice="Recovered draft; save to commit it.";this.rememberDraft();this.render();
        }
      })),button("Discard navigation draft",()=>{forgetDraft(this.hass.connection);this.recoveryDraft=null;this.notice="Draft discarded";this.render();})]));
    this.finishButton=null;this.removePointButton=null;this.cancelDrawingButton=null;this.draftCount=null;
    const tools=el("div",{class:"toolbar","aria-label":"Map toolbar"});
    tools.append(el("div",{class:"tool-group navigation-tools",role:"group","aria-label":"Map navigation"},[
      button("+",()=>this.zoom(.8),{"aria-label":"Zoom in",title:"Zoom in",class:"icon-only"}),
      button("−",()=>this.zoom(1.25),{"aria-label":"Zoom out",title:"Zoom out",class:"icon-only"}),
      button("Fit",()=>this.resetView(),{title:"Fit entire floor",class:"icon-only"})]));
    if(this.admin){
      const toolbelt=el("div",{class:"toolbelt",role:"group","aria-label":"Drawing tools"});
      const mobileTool=select(TOOLS,this.tool,value=>this.setTool(value));mobileTool.className="mobile-tool";mobileTool.setAttribute("aria-label","Drawing tool");toolbelt.append(mobileTool);
      for(const [tool,label] of TOOLS)toolbelt.append(button(label,()=>this.setTool(tool),{class:`desktop-tool ${this.tool===tool?"active":""}`,icon:tool,"aria-pressed":String(this.tool===tool)}));
      tools.append(toolbelt);
      tools.append(el("div",{class:"tool-group edit-tools",role:"group","aria-label":"Edit history and snapping"},[
        button("Undo",()=>this.history("undo"),{disabled:!this.undoStack.length,class:"icon-only",title:"Undo (Ctrl/⌘ Z)"}),
        button("Redo",()=>this.history("redo"),{disabled:!this.redoStack.length,class:"icon-only",title:"Redo (Ctrl/⌘ Shift Z)"}),
        el("label",{class:"snap-control",title:"Snap new points to a 0.25 metre grid"},[el("input",{type:"checkbox",checked:this.snap,onchange:event=>{this.snap=event.target.checked;this.savePreferences();}}),el("span",{text:"Snap .25 m"})]) ]));
      if(["wall","room","walkable","excluded","scale"].includes(this.tool)){
        const actions=el("div",{class:"drawing-actions",role:"group","aria-label":"Current drawing"});
        if(this.tool==="wall")actions.append(button("Lock 45°",()=>{this.angleLock=!this.angleLock;this.savePreferences();this.render();},{icon:"angle","aria-pressed":String(this.angleLock),class:this.angleLock?"active":""}));
        actions.append(this.draftCount=el("span",{class:"draft-count",text:`${this.draft.length} points`}),
          this.finishButton=button("Finish shape",()=>this.perform(()=>this.finishDraft()),{disabled:true,class:"draft-action primary-action"}),
          this.removePointButton=button("Remove last point",()=>{this.draft.pop();this.lastDrawingClick=null;this.render();},{disabled:true,class:"draft-action compact-action"}),
          this.cancelDrawingButton=button("Cancel drawing",()=>{this.draft=[];this.wallCursor=null;this.lastDrawingClick=null;this.render();},{icon:"close",disabled:true,class:"draft-action compact-action"}));
        tools.append(actions);
      }
    }
    if(!this.readOnly){

      shell.append(tools);
      if(this.admin)shell.append(el("p",{class:"draw-hint",text:this.tool==="scale"?"Tap two points on the image, then enter the real distance · Cancel to start again":["door","window"].includes(this.tool)?"Tap a wall to insert an opening · Select / move to drag or edit it · Set width in controls":["wall","room","walkable","excluded"].includes(this.tool)?"Tap to add points · Finish shape to end · Two fingers to pan / zoom"+(this.tool==="wall"?" · Lock 45° or hold Ctrl to align":""):"One finger to pan or move · Pinch to zoom with two fingers · Hide controls for a larger map"}));
    }
    const canvas=el("div",{class:"canvas"});this.calGuide=el("div",{class:"cal-guide",hidden:""});canvas.append(this.calGuide);this.svg=svgNode("svg",{tabindex:"0",class:"map-svg"});canvas.append(this.svg);
    this.svg.addEventListener("wheel",event=>{event.preventDefault();this.zoom(event.deltaY>0?1.1:.9,worldPoint(this.svg,event));},{passive:false});
    this.svg.addEventListener("dblclick",event=>this.doubleClick(event));
    this.svg.addEventListener("pointerdown",event=>this.pointerDown(event));
    this.svg.addEventListener("pointermove",event=>this.pointerMove(event));
    this.svg.addEventListener("pointerup",event=>this.perform(()=>this.pointerUp(event)));
    this.svg.addEventListener("pointerleave",()=>{this.openingCursor=null;this.wallCursor=null;this.drawWallPreview();this.drawOpeningPreview();});
    this.svg.addEventListener("pointercancel",()=>this.cancelGesture());
    this.svg.addEventListener("lostpointercapture",event=>{if(this.touches.has(event.pointerId))this.cancelGesture();});
    this.svg.addEventListener("keydown",event=>{if(event.key==="Enter"){event.preventDefault();this.perform(()=>this.finishDraft());}if(event.key==="Escape"){this.draft=[];this.selected=null;this.render();}});
    const layout=el("div",{class:this.controlsVisible?"layout":"layout controls-hidden"},[canvas]);
    if(this.controlsVisible){this.aside=el("aside",{"aria-label":"Map controls",tabindex:"0"});this.buildAside();layout.append(this.aside);}
    else {this.aside=null;this.liveStatus=null;this.targetStatus=null;this.matrix=null;this.calStatus=null;}
    shell.append(layout);root.append(shell);this.restoreSidebar(this.sidebarState);this.drawMap();this.updateLive();
    if(restoreFocus){
      const match=[...root.querySelectorAll("header button,.toolbar button")].find(b=>b.getAttribute("aria-label")===focusLabel&&!b.disabled);
      (match??this.svg).focus({preventScroll:true});
    }
  }
  drawMap(){
    if(!this.svg||!this.floor)return;
    const bg=this.floor.background;
    if(bg&&!this.images.has(bg.asset_id)&&!this.loadingImages.has(bg.asset_id)){
      this.loadingImages.add(bg.asset_id);const authGeneration=this.authGeneration;imageBlob(this.hass,bg.asset_id).then(url=>{
        if(!this.isConnected||authGeneration!==this.authGeneration){URL.revokeObjectURL(url);return;}this.images.set(bg.asset_id,url);this.drawMap();
      }).catch(error=>{this.error=error.message;}).finally(()=>this.loadingImages.delete(bg.asset_id));
    }
    draw(this.svg,this.model,this.floor,this.live,{image:bg?this.images.get(bg.asset_id):null,view:this.view,draft:this.draft,selected:this.selected});
    this.drawWallPreview();this.drawOpeningPreview();this.updateCalibration();
    if(this.finishButton)this.finishButton.disabled=!["wall","room","walkable","excluded"].includes(this.tool)||this.draft.length<(this.tool==="wall"?2:3);
    if(this.removePointButton)this.removePointButton.disabled=!this.draft.length;
    if(this.cancelDrawingButton)this.cancelDrawingButton.disabled=!this.draft.length;
    if(this.draftCount)this.draftCount.textContent=`${this.draft.length} ${this.draft.length===1?"point":"points"}`;
  }
  point(event){const p=worldPoint(this.svg,event);return p.map((v,i)=>Math.max(0,Math.min(i?this.floor.height:this.floor.width,this.snap?Math.round(v*4)/4:v)));}
  wallPoint(event){return wallEndpoint(this.point(event),this.draft.at(-1),event.ctrlKey||this.angleLock,this.floor);}
  drawWallPreview(){
    if(!this.svg)return;
    this.svg.querySelector("[data-wall-preview]")?.remove();
    if(!this.admin||this.tool!=="wall"||!this.draft.length||!this.wallCursor||this.finishingDraft)return;
    const point=this.wallPoint({...this.wallCursor,ctrlKey:this.wallControl}),last=this.draft.at(-1);
    const preview=svgNode("g",{"data-wall-preview":"","pointer-events":"none","aria-hidden":"true"});
    preview.append(svgNode("line",{x1:last[0],y1:last[1],x2:point[0],y2:point[1],stroke:"#ffc563","stroke-width":.06,"stroke-dasharray":".12 .08"}),
      svgNode("circle",{cx:point[0],cy:point[1],r:.09,fill:"none",stroke:"#ffc563","stroke-width":.035}));
    this.svg.append(preview);
  }
  drawOpeningPreview(){
    if(!this.svg)return;
    this.svg.querySelector("[data-opening-preview]")?.remove();
    if(!this.admin||!this.openingCursor||!["door","window"].includes(this.tool))return;
    const hit=this.openingAt(this.openingCursor),matrix=this.svg.getScreenCTM();
    if(!hit||hit.distance*Math.hypot(matrix.a,matrix.b)>28)return;
    const preview=drawOpening(hit.wall,hit.opening,{preview:true,invalid:hit.overlap});
    preview.setAttribute("data-opening-preview","");this.svg.append(preview);
  }
  openingAt(event){
    return placeOpening(this.floor.walls,worldPoint(this.svg,event),this.openingWidth,this.tool);
  }
  addOpening(event){
    const hit=this.openingAt(event),matrix=this.svg.getScreenCTM();
    const scale=matrix?Math.hypot(matrix.a,matrix.b):1;
    if(!hit||hit.distance*scale>28)throw new Error("Tap closer to a wall to place the opening");
    if(hit.overlap)throw new Error("An opening already occupies this part of the wall");
    this.openingCursor=null;
    this.change(()=>{hit.wall.openings.push(hit.opening);this.selected={kind:"opening",id:hit.wall.id,opening:hit.wall.openings.length-1};});this.revealSelection();
  }
  hit(event){const node=event.target.closest?.("[data-kind]");return node?{kind:node.dataset.kind,id:node.dataset.id,...(node.dataset.opening!==undefined?{opening:Number(node.dataset.opening)}:{}),...(node.dataset.vertex!==undefined?{vertex:Number(node.dataset.vertex)}:{})}:null;}
  cancelGesture(){
    const edited=this.drag?.remembered;this.drag=null;this.touches.clear();this.pinching=false;this.wallBlur();
    if(edited){this.rememberDraft();this.render();}
  }
  pinchFrame(){
    const [a,b]=[...this.touches.values()];
    return {center:{clientX:(a.clientX+b.clientX)/2,clientY:(a.clientY+b.clientY)/2},distance:Math.max(1,Math.hypot(a.clientX-b.clientX,a.clientY-b.clientY))};
  }
  pointerDown(event){
    if(event.button!==0)return;
    if(event.pointerType==="touch"){
      this.touches.set(event.pointerId,{clientX:event.clientX,clientY:event.clientY});
      this.svg.setPointerCapture(event.pointerId);
      if(this.touches.size>=2){
        if(this.drag?.remembered)this.rememberDraft();
        this.drag=null;this.lastDrawingClick=null;this.pinching=true;this.wallBlur();
        if(this.touches.size===2)this.pinch=this.pinchFrame();return;
      }
    }
    const p=worldPoint(this.svg,event);const hit=this.hit(event);
    this.drag={start:p,last:p,client:[event.clientX,event.clientY],hit,moved:false,remembered:false};
    this.svg.setPointerCapture(event.pointerId);
    if(this.admin&&this.tool==="select"&&hit){this.selected=hit;this.buildAside();this.revealSelection();this.drawMap();}
  }
  pointerMove(event){
    if(this.touches.has(event.pointerId))this.touches.set(event.pointerId,{clientX:event.clientX,clientY:event.clientY});
    if(this.pinching){
      if(this.touches.size!==2)return;
      const next=this.pinchFrame(),anchor=worldPoint(this.svg,this.pinch.center);
      this.zoom(this.pinch.distance/next.distance,anchor);
      const moved=worldPoint(this.svg,next.center),v=this.view??defaultView(this.model,this.floor);
      this.view=[v[0]+anchor[0]-moved[0],v[1]+anchor[1]-moved[1],v[2],v[3]];
      this.pinch=next;this.drawMap();return;
    }
    if(this.admin&&["door","window"].includes(this.tool)){
      this.openingCursor={clientX:event.clientX,clientY:event.clientY};this.drawOpeningPreview();
    }
    if(this.admin&&this.tool==="wall"){
      this.wallCursor={clientX:event.clientX,clientY:event.clientY};this.wallControl=event.ctrlKey;this.drawWallPreview();
    }
    const d=this.drag;if(!d)return;
    if(Math.hypot(event.clientX-d.client[0],event.clientY-d.client[1])<(event.pointerType==="touch"?8:4)&&!d.moved)return;
    d.moved=true;const p=worldPoint(this.svg,event);
    if(this.tool==="pan"||!this.admin){
      const f=this.floor;const v=this.view??defaultView(this.model,f);
      this.view=[v[0]+d.start[0]-p[0],v[1]+d.start[1]-p[1],v[2],v[3]];this.drawMap();return;
    }
    if(this.tool!=="select"||!d.hit||d.hit.kind==="target")return;
    const object=this.selectedObject();if(!object)return;
    if(!d.remembered){this.remember();d.remembered=true;}
    const dx=p[0]-d.last[0],dy=p[1]-d.last[1];d.last=p;
    if(d.hit.kind==="opening"){
      const wall=this.floor.walls.find(w=>w.id===d.hit.id);
      const {width}=openingMetrics(wall,object);
      const hit=placeOpening([wall],p,width,object.kind??"door",object);
      if(hit&&!hit.overlap)Object.assign(object,{segment:hit.opening.segment,start:hit.opening.start,end:hit.opening.end});
    }else if(d.hit.kind==="scanner"){
      object.x=Math.max(0,Math.min(this.floor.width,object.x+dx));object.y=Math.max(0,Math.min(this.floor.height,object.y+dy));
    }else if(d.hit.vertex!==undefined){
      const ps=clone(object.points);ps[d.hit.vertex]=this.point(event);object.points=ps;
    }else object.points=object.points.map(q=>[q[0]+dx,q[1]+dy]);
    this.drawMap();
  }
  async pointerUp(event){
    this.touches.delete(event.pointerId);
    if(this.pinching){if(this.touches.size===2)this.pinch=this.pinchFrame();if(!this.touches.size){this.pinching=false;this.buildAside();}return;}
    const d=this.drag;this.drag=null;if(!d||d.moved){if(d?.remembered){
      const object=this.selectedObject();
      if(this.snap&&object){if(d.hit.kind==="scanner"){object.x=Math.min(this.floor.width,Math.round(object.x*4)/4);object.y=Math.min(this.floor.height,Math.round(object.y*4)/4);}else if(object.points)object.points=object.points.map(p=>p.map(v=>Math.round(v*4)/4));}
      this.rememberDraft();this.render();}return;}
    if(!this.admin)return;
    const p=this.tool==="wall"?this.wallPoint(event):this.point(event);
    if(["wall","room","walkable","excluded"].includes(this.tool)){
      // SVG redraws can replace the browser's native click target. Recognize the
      // pointer pair as well, so mouse double-click and touch double-tap are reliable.
      const previous=this.lastDrawingClick;
      const isDouble=previous&&previous.tool===this.tool&&event.timeStamp-previous.time<500&&
        Math.hypot(event.clientX-previous.x,event.clientY-previous.y)<=6;
      if(isDouble){this.lastDrawingClick=null;await this.finishDraft();return;}
      this.lastDrawingClick={tool:this.tool,time:event.timeStamp,x:event.clientX,y:event.clientY};
      const last=this.draft.at(-1);this.lastDraftPointAdded=!last||Math.hypot(p[0]-last[0],p[1]-last[1])>1e-8;
      if(this.lastDraftPointAdded)this.draft.push(p);
      this.drawMap();return;
    }
    if(["door","window"].includes(this.tool)){this.addOpening(event);return;}
    if(this.tool==="scanner"){
      const available=this.unplacedScanners;
      const id=(available.find(s=>s.id===this.scannerChoice)??available[0])?.id;
      if(!id)throw new Error("Choose an unplaced scanner in the sidebar");
      const device=this.data.discovered.scanners.find(s=>s.id===id);
      this.scannerChoice="";
      this.change(()=>{this.model.scanners.push({id,name:device?.name??id,floor_id:this.floor.id,x:p[0],y:p[1],z:1.2,offset:0});});
    }else if(this.tool==="scale"){
      if(!this.floor.background)throw new Error("Upload a background first");
      this.draft.push(p);this.drawMap();
      if(this.draft.length===2){
        const distance=Math.hypot(this.draft[1][0]-this.draft[0][0],this.draft[1][1]-this.draft[0][1]);
        const answer=await this.ask("Real distance between the two image points (metres)","5");
        const real=Number(answer);
        if(answer!==null&&real>0&&distance>.01)this.change(()=>{const factor=real/distance;this.floor.background.width*=factor;this.floor.background.height*=factor;});
        this.draft=[];this.render();
      }
    }else if(this.tool==="calibrate"){
      if(this.dirty)throw new Error("Save the map before capturing calibration points");
      const session=this.live?.calibration;
      if(!session)throw new Error("Select a beacon and Start guided calibration first");
      if(session.floor_id!==this.floor.id)throw new Error("Switch to the calibration beacon’s floor first");
      if(session.capturing||this.calSending)return;
      this.calPoint={x:p[0],y:p[1],floor_id:this.floor.id};this.updateCalibration();
    }else if(this.tool==="select"){this.selected=d.hit;this.render();this.revealSelection();}
  }
  selectedObject(){
    if(!this.selected)return null;
    const {kind,id}=this.selected;
    if(kind==="walkable"||kind==="excluded"){
      const floor=this.floor,index=Number(id);
      if(!floor[kind][index])return null;
      return {get points(){return floor[kind][index];},set points(value){floor[kind][index]=value;}};
    }
    if(kind==="opening")return this.floor.walls.find(w=>w.id===id)?.openings[this.selected.opening];
    return kind==="scanner"?this.model.scanners.find(s=>s.id===id):kind==="target"?this.model.targets.find(t=>t.id===id):
      this.floor[kind==="wall"?"walls":"rooms"].find(item=>item.id===id);
  }
  updateScannerList(){
    if(!this.aside)return;
    const placed=this.model.scanners.filter(s=>s.floor_id===this.floor.id);
    const chosen=placed.filter(s=>this.groupSelection.has(s.id));
    const query=this.scannerFilter.trim().toLocaleLowerCase();let visible=0;
    for(const row of this.aside.querySelectorAll(".scanner-row")){
      row.hidden=!row.dataset.search.includes(query);if(!row.hidden)visible++;
      row.classList.toggle("group-checked",this.groupSelection.has(row.dataset.scannerId));
    }
    const find=selector=>this.aside.querySelector(selector);
    const count=find("[data-scanner-count]");if(count)count.textContent=`${visible} of ${placed.length} scanners · ${chosen.length} selected`;
    const empty=find("[data-scanner-empty]");if(empty){empty.hidden=visible>0;empty.textContent=placed.length?"No scanners match your search.":"No scanners placed on this floor yet.";}
    const group=find("[data-group-action]");if(group)group.disabled=chosen.length<2;
    const ungroup=find("[data-ungroup-action]");if(ungroup)ungroup.disabled=!chosen.some(s=>s.group);
    const clear=find("[data-clear-selection]");if(clear)clear.disabled=!chosen.length;
  }
  decorateSidebar(){
    for(const detail of [...this.aside.children].filter(n=>n.tagName==="DETAILS")){
      detail.classList.add("sidebar-section");const summary=detail.querySelector("summary");
      const label=summary.textContent;
      const name=detail.hasAttribute("data-selection")?"select":({"Floor & background":"room",Scanners:"scanner","Doors & windows":"door","Tracked beacons":"calibrate","Guided calibration":"calibrate","Solver & privacy":"settings","Import / export & advanced shapes":"download","Live RSSI matrix":"scanner","Live positions":"calibrate"})[label];
      const icon=actionIcon(name);if(icon)summary.prepend(icon);
      const body=el("div",{class:"section-body"});
      for(const node of [...detail.childNodes])if(node!==summary)body.append(node);
      detail.append(body);
    }
  }
  buildAside(){
    if(!this.aside)return;const state=this.captureSidebar();const aside=this.aside;aside.replaceChildren();
    this.liveStatus=el("div",{class:"status sidebar-status"});this.targetStatus=el("div",{class:"list"});aside.append(this.liveStatus);
    if(this.admin)this.buildSelection(aside);
    aside.append(el("details",{},[el("summary",{text:"Live positions"}),this.targetStatus,
      el("p",{class:"hint",text:"Approximate Bluetooth positions—not GPS. Dashed circles show model uncertainty, not a calibrated accuracy guarantee."})]));
    if(!this.admin){this.decorateSidebar();this.updateLive();this.restoreSidebar(state);return;}
    const settings=el("details",{},[el("summary",{text:"Floor & background"})]);
    settings.append(field("Name",this.floor.name,v=>this.change(()=>this.floor.name=v)),
      field("Width m",this.floor.width,v=>this.change(()=>this.floor.width=v),"number",{min:1,max:200,step:.5}),
      field("Height m",this.floor.height,v=>this.change(()=>this.floor.height=v),"number",{min:1,max:200,step:.5}),
      field("Elevation m",this.floor.elevation,v=>this.change(()=>this.floor.elevation=v),"number"),
      el("label",{class:"field"},[el("span",{text:"HA floor"}),select([["","Unlinked"],...this.data.floors.map(f=>[f.id,f.name])],this.floor.ha_floor_id,v=>this.change(()=>this.floor.ha_floor_id=v))]));
    const imageInput=el("input",{type:"file",accept:"image/png,image/jpeg,image/webp",onchange:event=>this.perform(async()=>{
      const file=event.target.files[0];if(!file)return;const asset=await upload(this.hass,file);
      this.change(()=>this.floor.background={asset_id:asset.asset_id,x:0,y:0,width:this.floor.width,height:this.floor.width*asset.height/asset.width,opacity:.5});
    })});settings.append(el("label",{class:"field"},[el("span",{text:"Background"}),imageInput]));
    if(this.floor.background){
      for(const key of ["x","y","width","height","opacity"])settings.append(field(`Image ${key}`,this.floor.background[key],v=>this.change(()=>this.floor.background[key]=v),"number",{step:key==="opacity"?.1:.25}));
      settings.append(button("Remove background",()=>this.change(()=>this.floor.background=null)));
    }
    settings.append(el("div",{class:"row"},[button("Add floor",()=>this.perform(async()=>{
      const name=await this.ask("New floor name","Upper floor");if(!name)return;
      this.change(()=>{const f={id:uid(),name,width:20,height:15,elevation:3,ha_floor_id:"",background:null,rooms:[],walls:[],walkable:[],excluded:[]};this.model.floors.push(f);this.floorId=f.id;this.view=null;});
    })),button("Delete floor",()=>this.perform(async()=>{
      if(this.model.floors.length===1)throw new Error("Keep at least one floor");
      if(await this.confirm("Delete this floor, its scanner placements and target assignments?"))this.change(()=>{
        const id=this.floor.id;this.model.floors=this.model.floors.filter(f=>f.id!==id);this.model.scanners=this.model.scanners.filter(s=>s.floor_id!==id);this.model.targets=this.model.targets.filter(t=>t.floor_id!==id);this.floorId=this.model.floors[0].id;this.view=null;
      });
    }))]));aside.append(settings);
    const scanners=el("details",{},[el("summary",{text:"Scanners"})]);
    const available=this.unplacedScanners;
    if(!available.some(s=>s.id===this.scannerChoice))this.scannerChoice="";
    const picker=select([["",available.length?"Choose unplaced scanner":"All scanners placed"],...available.map(s=>[s.id,s.name])],this.scannerChoice,v=>{this.scannerChoice=v;this.setTool("scanner");});
    picker.setAttribute("aria-label","Unplaced scanners");picker.disabled=!available.length;scanners.append(el("label",{class:"field"},[el("span",{text:"Place scanner"}),picker]));
    scanners.append(el("p",{class:"hint",text:"Only unplaced scanners are listed. Click the map to place one; edit placed scanners below or with Select / move."}));
    const placed=this.model.scanners.filter(s=>s.floor_id===this.floor.id);
    const currentIds=new Set(this.model.scanners.map(s=>s.id));for(const id of this.groupSelection)if(!currentIds.has(id))this.groupSelection.delete(id);
    scanners.append(el("input",{type:"search",class:"scanner-search",value:this.scannerFilter,placeholder:"Search name or group…","aria-label":"Search scanners",oninput:event=>{this.scannerFilter=event.target.value;this.updateScannerList();}}),
      el("div",{class:"scanner-count","data-scanner-count":"",role:"status","aria-live":"polite"}),
      el("div",{class:"row scanner-group-actions"},[
        button("Group selected",()=>this.perform(async()=>{
          const chosen=placed.filter(s=>this.groupSelection.has(s.id));
          if(chosen.length<2)throw new Error("Tick at least two placed scanners first");
          const generation=this.authGeneration;
          const group=await this.ask("Scanner group name",chosen[0].group||"Switch cluster");
          if(generation!==this.authGeneration||!this.admin||!group?.trim())return;
          if(group.trim().length>80)throw new Error("Group names must be 80 characters or less");
          if(this.model.scanners.some(s=>s.group===group.trim()&&s.floor_id!==this.floor.id))throw new Error("Use a different group name on each floor");
          this.change(()=>{chosen.forEach(s=>s.group=group.trim());this.groupSelection.clear();});
        }),{"data-group-action":"",icon:"group"}),
        button("Ungroup selected",()=>this.change(()=>{placed.filter(s=>this.groupSelection.has(s.id)).forEach(s=>s.group="");this.groupSelection.clear();}),{"data-ungroup-action":"",icon:"ungroup"}),
        button("Clear selection",()=>{this.groupSelection.clear();for(const input of this.aside.querySelectorAll(".scanner-row input"))input.checked=false;this.updateScannerList();},{"data-clear-selection":"",icon:"close",class:"icon-only"})]));
    const scannerList=el("div",{class:"scanner-list"});
    for(const scanner of placed){
      const row=el("div",{class:`scanner-row ${this.selected?.kind==="scanner"&&this.selected.id===scanner.id?"scanner-selected":""}`,"data-scanner-id":scanner.id,"data-search":`${scanner.name} ${scanner.group??""}`.toLocaleLowerCase()});
      const check=el("label",{class:"scanner-check",title:`Select ${scanner.name} for grouping`},[
        el("input",{type:"checkbox",checked:this.groupSelection.has(scanner.id),"aria-label":`Group ${scanner.name}`,onchange:event=>{if(event.target.checked)this.groupSelection.add(scanner.id);else this.groupSelection.delete(scanner.id);this.updateScannerList();}})]);
      const edit=button(scanner.name,()=>{this.selected={kind:"scanner",id:scanner.id};this.tool="select";this.render();this.revealSelection();},{class:"scanner-edit",icon:false,title:`Edit ${scanner.name}`,"aria-label":`Edit ${scanner.name}`});
      edit.querySelector("span")?.classList.add("scanner-name");
      if(scanner.group)edit.append(el("span",{class:"scanner-badge",text:scanner.group,title:scanner.group}));
      row.append(check,edit);scannerList.append(row);
    }
    scanners.append(scannerList,el("p",{class:"hint","data-scanner-empty":""}),
      el("details",{class:"help"},[el("summary",{text:"Grouping help"}),el("p",{class:"hint",text:"Tick nearby switches at one location, then Group selected. Search only filters the list; hidden selections remain included in the count and group actions. Clear selection to start again. Each scanner keeps its coordinates and calibration. Do not group different rooms or opposite sides of a wall. You need at least three independent, spread-out locations."})]));

    aside.append(scanners);
    const openings=el("details",{},[el("summary",{text:"Doors & windows"})]);
    openings.append(el("div",{class:"row"},[button("Place door",()=>this.setTool("door"),{icon:"door"}),button("Place window",()=>this.setTool("window"),{icon:"window"})]),
      field("Opening width (m)",this.openingWidth,v=>{this.openingWidth=v;this.drawOpeningPreview();},"number",{min:.1,max:20,step:.1}),
      el("p",{class:"hint",text:"Choose a tool, then tap an existing wall. Openings snap onto that wall, replacing its signal loss. Doors allow movement by default; windows do not. Select an opening to edit its width, position, loss or movement rule."}));
    aside.append(openings);
    const targets=el("details",{},[el("summary",{text:"Tracked beacons"})]);
    for(const target of this.data.discovered.targets){
      const current=this.model.targets.find(t=>t.id===target.id);
      targets.append(el("label",{class:"field tracked-toggle"},[el("span",{text:target.name}),el("input",{type:"checkbox",checked:!!current,onchange:event=>this.change(()=>{
        if(event.target.checked)this.model.targets.push({id:target.id,name:target.name,floor_id:this.floor.id,color:"#ffb74d",reference_rssi:this.model.options.reference_rssi,calibrated:false});
        else this.model.targets=this.model.targets.filter(t=>t.id!==target.id);
      })})]));
    }
    for(const target of this.model.targets){
      const box=el("details",{class:"target-settings","data-section":`target:${target.id}`},[el("summary",{text:target.name}),field("Label",target.name,v=>this.change(()=>target.name=v)),
        select([...(this.model.options.floor_loss_calibrated?[["auto","Automatic (calibrated)"]]:[]),...this.model.floors.map(f=>[f.id,f.name])],target.floor_id??"auto",v=>this.change(()=>target.floor_id=v==="auto"?null:v)),
        field("Color",target.color,v=>this.change(()=>target.color=v),"color"),
        field("Reference RSSI",target.reference_rssi,v=>this.change(()=>{target.reference_rssi=v;target.calibrated=false;}),"number"),
        button("Stop tracking",()=>this.change(()=>this.model.targets=this.model.targets.filter(t=>t.id!==target.id)))]);targets.append(box);
    }
    targets.append(el("p",{class:"hint",text:"Assign a known floor. Automatic floors become available after the separate floor-loss fit. It returns unknown unless there is sufficient comparative receiver coverage."}));aside.append(targets);
    const cal=el("details",{},[el("summary",{text:"Guided calibration"})]);
    cal.append(select([["","Select calibration beacon"],...this.model.targets.filter(t=>t.floor_id===this.floor.id).map(t=>[t.id,t.name])],this.calTarget??"",v=>{this.calTarget=v;}),
      el("p",{class:"hint",text:"Save first. Select your beacon and Start. Mark a spot, move there, then press Start recording. Hold still until the point is confirmed. Repeat at least 5 spots (8–12 across rooms is better), keeping beacon height and orientation consistent. Then Fit and review the errors before Apply."}),
      el("div",{class:"row"},[button("Start",()=>this.perform(async()=>{
        if(this.dirty)throw new Error("Save changes before calibration");const session=await command(this.hass,"calibration/start",{target_id:this.calTarget});this.calPoint=null;this.acceptLive({...this.live,calibration:session});this.notice="";this.setTool("calibrate");
      })),button("Fit",()=>this.perform(async()=>{this.notice="Fitting constrained model…";this.render();const session=await command(this.hass,"calibration/fit");this.calPoint=null;this.acceptLive({...this.live,calibration:session});this.notice="Fit complete; see held-out errors below.";this.render();})),
      button("Fit floor loss",()=>this.perform(async()=>{await command(this.hass,"calibration/floor_fit");this.notice="Floor-loss fit complete. Apply only if validation improved.";this.render();})),
      this.calApply=button("Apply",()=>this.perform(async()=>{await command(this.hass,"calibration/apply");this.dirty=false;this.notice="Calibration applied successfully.";await this.refresh();})),
      button("Cancel",()=>this.perform(async()=>{await command(this.hass,"calibration/cancel");this.acceptLive({...this.live,calibration:null});this.updateCalibration();})),
      button("Revert calibration",()=>this.perform(async()=>{await command(this.hass,"calibration/revert");await this.refresh();}))]));
    this.calStatus=el("pre",{class:"hint"});cal.append(this.calStatus);aside.append(cal);
    const opts=el("details",{},[el("summary",{text:"Solver & privacy"})]);
    for(const [key,value]of Object.entries(this.model.options)){
      if(typeof value==="boolean")opts.append(el("label",{class:"field"},[el("span",{text:({allow_viewers:"Allow signed-in viewers",show_sidebar:"Show in HA sidebar (including admins)",show_editor_sidebar:"Show controls sidebar by default",floor_loss_calibrated:"Floor loss calibrated"})[key]??key}),el("input",{type:"checkbox",checked:value,onchange:event=>this.change(()=>{this.model.options[key]=event.target.checked;if(key==="show_editor_sidebar"){this.controlsOverride=null;this.savePreferences();}})})]));
      else opts.append(field(({outside_margin:"Outside-map margin (%)",tracking_memory:"Tracking stability (s)",reacquire_updates:"Jump confirmation updates"})[key]??key,value,v=>this.change(()=>{this.model.options[key]=v;if(key==="outside_margin")this.view=null;}),"number",{step:["trail_length","reacquire_updates"].includes(key)?1:.25}));
    }
    opts.append(el("p",{class:"hint",text:"Tracking stability reduces jitter at the cost of response delay. Solid walls block movement; add passable door openings. Unreachable jumps need multiple fresh updates and show reacquiring instead of a false location. Wall material/loss controls radio attenuation separately."}));
    opts.append(el("p",{class:"hint",text:"Outside-map margin is experimental and off by default. 100% searches from −100% to 200% on both axes. More cells may require a coarser resolution. Indoor walkable polygons do not exclude the outside margin; excluded regions still apply."}));
    opts.append(el("p",{class:"hint",text:"Viewer access is off by default. Enabling it allows signed-in users to view configured locations and referenced floor plans. Result sensors are disabled by default; enable only those you want HA to expose."}));aside.append(opts);
    const data=el("details",{},[el("summary",{text:"Import / export & advanced shapes"})]);
    data.append(button("Export configuration",()=>this.perform(async()=>download("bermuda-map.json",await command(this.hass,"export")))),
      button("Export with backgrounds",()=>this.perform(async()=>download("bermuda-map.bundle.json",await exportBundle(this.hass)))));
    const imp=el("input",{type:"file",accept:"application/json,.json",onchange:event=>this.perform(async()=>{
      const file=event.target.files[0];if(!file)return;if(file.size>MAX_BUNDLE_BYTES)throw new Error("Import exceeds 30 MiB");
      const hass=this.hass,authGeneration=this.authGeneration,expected=this.model.revision;
      const prepared=await prepareImport(hass,JSON.parse(await file.text()));
      if(authGeneration!==this.authGeneration||!this.isConnected)return;
      const valid=prepared.map;
      if(await this.confirm(`Replace the map with ${valid.floors.length} floors, ${valid.scanners.length} scanners, ${valid.targets.length} targets and ${prepared.images.size} bundled backgrounds?`)){
        const saved=await applyImport(hass,prepared,expected,()=>authGeneration===this.authGeneration&&this.isConnected);
        if(authGeneration!==this.authGeneration||!this.isConnected)return;
        this.model=saved;this.dirty=false;this.undoStack=[];this.redoStack=[];forgetDraft(hass.connection);await this.refresh();
      }
    })});data.append(imp,el("p",{class:"hint",text:"Use Export with backgrounds for portable maps (up to 20 MiB of images). Configuration-only export excludes image bytes; neither includes raw location history. Treat all exports as private."}));
    const raw=el("textarea",{"aria-label":"Floor geometry JSON"});raw.value=JSON.stringify({rooms:this.floor.rooms,walls:this.floor.walls,walkable:this.floor.walkable,excluded:this.floor.excluded},null,2);
    data.append(raw,button("Apply geometry JSON",()=>this.perform(async()=>{
      const input=JSON.parse(raw.value);const candidate=clone(this.model);const f=candidate.floors.find(f=>f.id===this.floor.id);for(const key of ["rooms","walls","walkable","excluded"])if(Array.isArray(input[key]))f[key]=input[key];
      const valid=await command(this.hass,"import",{map:candidate,apply:false});this.change(()=>this.model=valid);
    })));aside.append(data);
    const matrix=el("details",{},[el("summary",{text:"Live RSSI matrix"})]);this.matrix=el("div",{class:"matrix"});matrix.append(this.matrix);aside.append(matrix);
    this.decorateSidebar();this.updateScannerList();this.updateLive();this.restoreSidebar(state);
  }
  revealSelection(){
    const box=this.aside?.querySelector("[data-selection]");
    if(box)this.aside.scrollTop+=box.getBoundingClientRect().top-this.aside.getBoundingClientRect().top;
  }
  buildSelection(aside){
    const item=this.selectedObject();if(!item)return;
    const box=el("details",{"data-selection":""},[el("summary",{text:`Selected ${this.selected.kind}`})]);
    if(this.selected.kind==="scanner"){
      box.append(el("label",{class:"field"},[el("span",{text:"Scanner group"}),select([["","Independent"],...[...new Set(this.model.scanners.filter(s=>s.floor_id===item.floor_id&&s.group).map(s=>s.group))].map(g=>[g,g])],item.group??"",v=>this.change(()=>item.group=v))]));
      for(const key of ["name","x","y","z","offset"])box.append(field(({name:"Name",x:"X (m)",y:"Y (m)",z:"Height (m)",offset:"RSSI offset (dB)"})[key],item[key],v=>this.change(()=>item[key]=v),key==="name"?"text":"number",{step:.25}));
    }else if(this.selected.kind==="wall"){
      box.append(select(Object.keys(MATERIALS),item.material,v=>this.change(()=>{item.material=v;item.loss=MATERIALS[v];})),
        field("Effective loss dB",item.loss,v=>this.change(()=>item.loss=v),"number",{min:0,max:60,step:.5}),
        field("Thickness m",item.thickness,v=>this.change(()=>item.thickness=v),"number",{min:0,max:5,step:.05}));
      box.append(button("Place door",()=>{this.openingWidth=.9;this.setTool("door");},{icon:"door"}),button("Place window",()=>{this.openingWidth=1.2;this.setTool("window");},{icon:"window"}),el("p",{class:"hint",text:"Choose Door or Window and tap its actual position on a wall. Use Select / move to edit or drag an opening."}));
      for(const [index,opening] of item.openings.entries())box.append(button(`Edit ${opening.kind??(opening.passable?"door":"window")} ${index+1}`,()=>{this.selected={kind:"opening",id:item.id,opening:index};this.tool="select";this.render();}));
    }else if(this.selected.kind==="opening"){
      const wall=this.floor.walls.find(w=>w.id===this.selected.id),metrics=openingMetrics(wall,item);
      const edit=(width,center)=>this.perform(async()=>{const values=resizeOpening(wall,item,width,center);this.change(()=>Object.assign(item,values));});
      box.append(el("label",{class:"field"},[el("span",{text:"Type"}),select(["door","window","opening"],item.kind??(item.passable?"door":"window"),v=>this.change(()=>{item.kind=v;item.passable=v!=="window";item.loss=v==="window"?2:0;}))]),
        field("Width (m)",Number(metrics.width.toFixed(3)),v=>edit(v,metrics.center),"number",{min:.1,max:metrics.length,step:.1}),
        field("Centre along segment (m)",Number(metrics.center.toFixed(3)),v=>edit(metrics.width,v),"number",{min:0,max:metrics.length,step:.1}),
        field("Signal loss (dB)",item.loss,v=>this.change(()=>item.loss=v),"number",{min:0,max:60,step:.5}),
        el("label",{class:"field"},[el("span",{text:"Allow movement through"}),el("input",{type:"checkbox",checked:item.passable,onchange:event=>this.change(()=>item.passable=event.target.checked)})]),
        el("p",{class:"hint",text:"Signal loss replaces the wall loss here. Windows block movement by default; passable doors allow the tracker to follow room transitions. Values are effective estimates: tune or calibrate, not physical guarantees."}));
      if((item.kind??(item.passable?"door":"window"))==="door")box.append(
        el("div",{class:"row",role:"group","aria-label":"Door drawing direction"},[
          button("Flip hinge",()=>this.change(()=>item.hinge_flipped=!item.hinge_flipped),{icon:"flipHinge","aria-pressed":String(!!item.hinge_flipped),class:item.hinge_flipped?"active":""}),
          button("Flip swing",()=>this.change(()=>item.swing_flipped=!item.swing_flipped),{icon:"flipSwing","aria-pressed":String(!!item.swing_flipped),class:item.swing_flipped?"active":""})]),
        el("p",{class:"hint",text:"Flip hinge swaps the two ends of this opening. Flip swing mirrors the arc across the wall. Drawing only: neither changes signal loss or movement permission."}));
    }else if(this.selected.kind==="room"){
      box.append(field("Name",item.name,v=>this.change(()=>item.name=v)),select([["","No HA area"],...this.data.areas.map(a=>[a.id,a.name])],item.area_id,v=>this.change(()=>item.area_id=v)));
    }else if(this.selected.kind==="target")return;
    if(item.points){
      const input=el("textarea",{"aria-label":"Selected shape coordinates"});input.value=JSON.stringify(item.points);
      box.append(input,button("Set coordinates",()=>this.perform(async()=>{const ps=JSON.parse(input.value);if(!Array.isArray(ps))throw new Error("Expected coordinate array");const candidate=clone(this.model);const f=candidate.floors.find(f=>f.id===this.floor.id);const kind=this.selected.kind;
      if(kind==="walkable"||kind==="excluded")f[kind][Number(this.selected.id)]=ps;
      else {const key=kind==="wall"?"walls":"rooms";f[key].find(s=>s.id===this.selected.id).points=ps;}const valid=await command(this.hass,"import",{map:candidate,apply:false});this.change(()=>this.model=valid);})));
    }
    box.append(button("Delete selected",()=>this.change(()=>{
      if(this.selected.kind==="opening")this.floor.walls.find(w=>w.id===this.selected.id).openings.splice(this.selected.opening,1);
      else if(this.selected.kind==="scanner")this.model.scanners=this.model.scanners.filter(s=>s!==item);
      else if(["walkable","excluded"].includes(this.selected.kind))this.floor[this.selected.kind].splice(Number(this.selected.id),1);
      else {const key=this.selected.kind==="wall"?"walls":"rooms";this.floor[key]=this.floor[key].filter(s=>s!==item);}this.selected=null;
    })));aside.append(box);
  }
  async startRecording(){
    const p=this.calPoint;if(!p||this.calSending||this.live?.calibration?.capturing)return;
    if(this.dirty)throw new Error("Save the map before recording calibration");
    this.calSending=true;this.updateCalibration();
    try{
      const session=await command(this.hass,"calibration/capture",{x:p.x,y:p.y,duration:12});
      this.calPoint=null;this.acceptLive({...this.live,calibration:session});
    }finally{this.calSending=false;this.updateCalibration();}
  }
  updateCalibration(){
    if(!this.model||!this.svg)return;
    const session=this.admin?this.live?.calibration:null;
    const progress=calibrationProgress(session,this.calPoint,this.calibrationReceived);
    drawCalibration(this.svg,progress,this.floor.id);
    if(this.calGuide){
      this.calGuide.hidden=!progress;
      if(progress){
        const target=this.model.targets.find(t=>t.id===session.target_id);
        let text=`Calibration · ${target?.name??"Beacon"} · ${session.points}/5 points minimum. `;
        text+=session.floor_id!==this.floor.id?"Switch to the beacon’s floor to see the marked spot. ":"";
        text+=progress.message;
        if(!this.calGuideText){this.calGuideText=el("div",{role:"status","aria-live":"polite"});}
        if(this.calGuideText.textContent!==text)this.calGuideText.textContent=text;
        this.calGuide.replaceChildren(this.calGuideText);
        if(progress.phase==="ready")this.calGuide.append(button(this.calSending?"Starting…":"Start recording (12s)",()=>this.perform(()=>this.startRecording()),{disabled:this.calSending}));
        if(progress.phase==="retry"&&progress.point)this.calGuide.append(button("Retry this spot",()=>{this.calPoint={...progress.point};this.updateCalibration();}));
      }
    }
    if(session?.capturing&&this.isConnected&&!this.calTimer)this.calTimer=setInterval(()=>this.updateCalibration(),100);
    else if(!session?.capturing){clearInterval(this.calTimer);this.calTimer=null;}
  }
  updateLive(){
    if(!this.model)return;
    this.updateCalibration();
    if(this.liveStatus)this.liveStatus.textContent=`Bermuda: ${this.live?.source_ok?"connected":"unavailable"} · ${this.live?.readings?.length??0} fresh readings · ${this.dirty?"unsaved edits":"saved"}`;
    if(this.targetStatus){this.targetStatus.replaceChildren();for(const target of this.model.targets){
      const p=this.live?.positions?.[target.id];this.targetStatus.append(el("div",{class:"item"},[
        el("strong",{text:target.name}),el("div",{class:"quality",text:`${p?.status??"no_data"}${p?.outside_map?" (outside map)":""} · ${p?.area??"unknown area"} · ${p?.contributors??0} receivers / ${p?.effective_contributors??p?.receiver_groups??"—"} independent locations · ${p?.age??"—"} s old`}),
        el("div",{class:"quality",text:`Uncertainty: ${p?.uncertainty??"—"} m · RSSI residual: ${p?.residual_rms??"—"} dB`}),
        el("div",{class:"quality",text:p?.tracking_state?`Motion: ${p.tracking_state} · ${p.walls_used??0} walls · max signal loss ${p.wall_loss_max??0} dB${p.recovery_updates?` · jump evidence ${p.recovery_updates}/${this.model.options.reacquire_updates??3}`:""}`:""})]));}}
    if(this.calApply)this.calApply.disabled=!this.live?.calibration?.fit?.improved||!!this.live?.calibration?.capturing;
    if(this.calStatus)this.calStatus.textContent=JSON.stringify(this.live?.calibration??{hint:"No active session. Revert is available until integration reload."},null,2);
    if(this.matrix){
      const table=el("table");table.append(el("tr",{},[el("th",{text:"Beacon / scanner"}),el("th",{text:"dBm"}),el("th",{text:"Age"}),el("th",{text:"Wall loss"}),el("th",{text:"Model residual"}),el("th",{text:"Group / weight"})]));
      for(const reading of this.live?.readings??[]){
        const target=this.model.targets.find(t=>t.id===reading.target_id)?.name??reading.target_id;
        const scanner=this.model.scanners.find(s=>s.id===reading.scanner_id)?.name??reading.scanner_id;
        const diagnostic=this.live?.positions?.[reading.target_id]?.scanner_diagnostics?.find(d=>d.scanner_id===reading.scanner_id);
        table.append(el("tr",{},[el("td",{text:`${target} / ${scanner}`}),el("td",{text:reading.rssi}),el("td",{text:reading.age}),
          el("td",{text:diagnostic?`${diagnostic.wall_loss} dB`:"—"}),el("td",{text:diagnostic?`${diagnostic.residual} dB`:"—"}),el("td",{text:diagnostic?`${diagnostic.group||"Independent"} / ${diagnostic.weight}`:"—"})]));
      }this.matrix.replaceChildren(table);
    }
  }
}
