/* Optional single Chromium smoke with a synthetic HA facade; no HA/server required. */
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright-core');
const frontend = path.resolve(__dirname, '../custom_components/bermuda_map/frontend');
(async () => {
  const browser = await chromium.launch({headless:true, executablePath:process.env.CHROMIUM_EXECUTABLE || undefined,
    args:['--no-sandbox']});
  try {
    const page = await browser.newPage({viewport:{width:1280,height:900}});
    page.setDefaultTimeout(10000);
    const errors=[];page.on('pageerror', e=>errors.push(e.message));
    const serve = async route => {
      const filename=new URL(route.request().url()).pathname.slice(1);
      if(filename==='harness')return route.fulfill({contentType:'text/html',body:'<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"></head><body style="margin:0"><div id="ha-header" style="height:56px">Synthetic HA header</div><div id="ha-panel" style="display:block;padding:8px 0;box-sizing:border-box"></div></body></html>'});
      if(!/^[a-z-]+\.js$/.test(filename))return route.abort();
      return route.fulfill({contentType:'text/javascript',body:await fs.readFile(path.join(frontend,filename),'utf8')});
    };
    await page.route('http://bermuda-map.test/**',serve);
    await page.goto('http://bermuda-map.test/harness');
    const setup=async () => {
      await import('/panel.js');await import('/card.js');
      const scanners=[[1,1],[9,1],[1,7]].map(([x,y],i)=>({id:`scanner-${i}`,name:`Scanner ${i}`,floor_id:'ground',x,y,z:1.2,offset:0}));
      const map={schema_version:1,revision:0,name:'Synthetic',options:{max_age:15,resolution:.5,reference_rssi:-65,path_loss:2.5,beacon_height:1,noise:6,max_speed:2,tracking_memory:3,reacquire_updates:3,interval:2,entity_interval:10,trail_length:60,allow_viewers:false,floor_loss:12,floor_loss_calibrated:false},
        floors:[{id:'ground',name:'Synthetic floor',width:10,height:8,elevation:0,ha_floor_id:'',background:null,rooms:[],walls:[],walkable:[],excluded:[]}],scanners,
        targets:[{id:'beacon-a',name:'Synthetic beacon',floor_id:'ground',color:'#ffb74d',reference_rssi:-65,calibrated:true}]};
      const live={source_ok:true,map_revision:0,positions:{'beacon-a':{x:4,y:4,floor_id:'ground',status:'tracking',uncertainty:2,age:1,contributors:3,trail:[[3,4],[4,4]]}},readings:scanners.map(s=>({target_id:'beacon-a',scanner_id:s.id,rssi:-65,age:1})),calibration:null};
      const data={entry_id:"synthetic-entry",map,live,discovered:{scanners,targets:map.targets},is_admin:true,areas:[],floors:[]};
      window.syntheticData=data;window.uploadedAssets=[];
      window.fakeHass={fetchWithAuth:async (url,options={})=>{
        if(options.method==='POST'){window.uploadedAssets.push(options.body);return new Response(JSON.stringify({asset_id:String(window.uploadedAssets.length+1).padStart(32,'0'),width:1,height:1}));}
        if(options.method==='DELETE')return new Response('{}');
        return new Response(Uint8Array.from(atob('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j6uUAAAAASUVORK5CYII='),c=>c.charCodeAt(0)),{headers:{'Content-Type':'image/png'}});
      },user:{id:'synthetic-admin'},callWS:async message=>{
        if(message.type==='bermuda_map/bootstrap')return structuredClone(data);
        if(message.action==='save'){const submitted=structuredClone(message.data.map);if(window.deferSave)await new Promise(resolve=>{window.finishSave=resolve;});data.map=submitted;data.map.revision++;data.live.map_revision=data.map.revision;return structuredClone(data.map);}
        if(message.action==='import'){if(message.data.apply){data.map=structuredClone(message.data.map);data.map.revision++;data.live.map_revision=data.map.revision;return structuredClone(data.map);}return structuredClone(message.data.map);}
        if(message.action==='export')return structuredClone(data.map);
        return null;
      },connection:{subscribeMessage:async callback=>{callback(structuredClone(live));return ()=>{};}}};
      const panel=document.createElement('bermuda-map-panel');panel.hass=window.fakeHass;document.querySelector('#ha-panel').append(panel);
    };
    await page.evaluate(setup);
    const panel=page.locator('bermuda-map-panel');
    await panel.getByRole('heading',{name:'Bermuda Map',exact:true}).waitFor();
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    const viewport=await panel.evaluate(p=>({bottom:p.getBoundingClientRect().bottom,height:p.clientHeight,
      viewport:window.innerHeight,page:document.scrollingElement.scrollHeight}));
    assert.ok(viewport.bottom<=viewport.viewport,`Panel escapes an auto-height HA wrapper: ${JSON.stringify(viewport)}`);
    assert.ok(viewport.page<=viewport.viewport+1,`Parent page overflows: ${JSON.stringify(viewport)}`);
    assert.equal(await panel.locator('svg [data-kind="scanner"]').count(),3);
    assert.equal(await panel.locator('svg [data-kind="target"]').count(),1);
    // First visit collapses every section; actual reload restores browser preferences.
    assert.equal(await panel.locator('aside details[open]').count(),0);
    await panel.getByText('Scanners',{exact:true}).click();
    await panel.locator('.snap-control input').uncheck();
    await panel.getByRole('button',{name:'Wall',exact:true}).click();
    await panel.getByRole('button',{name:'Lock 45°',exact:true}).click();
    await panel.getByRole('button',{name:'Hide controls',exact:true}).click();
    await page.reload();await page.evaluate(setup);
    await panel.getByRole('heading',{name:'Bermuda Map',exact:true}).waitFor();
    assert.equal(await panel.locator('aside').count(),0);
    assert.equal(await panel.locator('.snap-control input').isChecked(),false);
    assert.equal(await panel.evaluate(p=>p.angleLock),true);
    await panel.getByRole('button',{name:'Show controls',exact:true}).click();
    assert.equal(await panel.locator('aside details[open]').count(),1);
    assert.equal(await panel.getByText('Scanners',{exact:true}).evaluate(s=>s.parentElement.open),true);
    // Closing survives redraw and reconnect. Another account/entry starts clean.
    await panel.getByText('Scanners',{exact:true}).click();
    await panel.evaluate(p=>p.render());
    assert.equal(await panel.locator('aside details[open]').count(),0);
    await panel.evaluate(async p=>{
      const original=p.hass;
      p.hass={...original,user:{id:'other-admin'}};
      await new Promise(r=>setTimeout(r,50));
    });
    assert.equal(await panel.evaluate(p=>p.snap),true);
    assert.equal(await panel.locator('aside details[open]').count(),0);
    await panel.evaluate(async p=>{p.hass=window.fakeHass;await new Promise(r=>setTimeout(r,50));});
    assert.equal(await panel.evaluate(p=>p.snap),false);
    const storageChecks=await panel.evaluate(async p=>{
      const {readPreferences,writePreferences,preferenceKey}=await import('/preferences.js');
      const different=readPreferences(preferenceKey(p.hass.user.id,'another-entry'));
      const key=preferenceKey('corrupt','test');localStorage.setItem(key,'not json');
      const corrupt=readPreferences(key);localStorage.removeItem(key);
      const descriptor=Object.getOwnPropertyDescriptor(window,'localStorage');
      Object.defineProperty(window,'localStorage',{configurable:true,get(){throw new Error('Blocked');}});
      try{writePreferences('test',{snap:false});return {different,corrupt,blocked:readPreferences('test')};}
      finally{Object.defineProperty(window,'localStorage',descriptor);}
    });
    assert.deepEqual(storageChecks,{different:{open:{}},corrupt:{open:{}},blocked:{open:{}}});
    await panel.locator('.snap-control input').check();
    await panel.getByRole('button',{name:'Wall',exact:true}).click();
    await panel.getByRole('button',{name:'Lock 45°',exact:true}).click();
    await panel.getByRole('button',{name:'Pan',exact:true}).click();
    // Open only the sections used by the rest of this editing smoke.
    await panel.getByText('Scanners',{exact:true}).click();
    await panel.getByText('Doors & windows',{exact:true}).click();
    // Top controls fit the viewport without a horizontally scrolling toolbar.
    assert.equal(await panel.locator('.drawing-actions').count(),0);
    assert.ok(await panel.locator('.toolbar').evaluate(t=>t.scrollWidth<=t.clientWidth+1));
    assert.ok(await panel.locator('.toolbar').evaluate(t=>[...t.querySelectorAll('button')].filter(b=>b.getBoundingClientRect().width).every(b=>{const r=b.getBoundingClientRect(),p=t.getBoundingClientRect();return r.left>=p.left&&r.right<=p.right;})));
    await panel.evaluate(p=>{
      window.beforeToolbar={map:structuredClone(p.model),notice:p.notice};window.shortcutSaves=0;window.originalSave=p.save;
      p.notice='Saved';p.change(()=>{p.floor.name='Shortcut edit';});
      p.save=async()=>{window.shortcutSaves++;};p.svg.focus();
    });
    assert.equal(await panel.locator('.notice').count(),0); // no stale Saved banner
    await page.keyboard.press('Control+z');
    assert.equal(await panel.evaluate(p=>p.floor.name),'Synthetic floor');
    assert.equal(await panel.evaluate(p=>p.shadowRoot.activeElement===p.svg),true);
    await page.keyboard.press('Control+Shift+z');
    assert.equal(await panel.evaluate(p=>p.floor.name),'Shortcut edit');
    await page.keyboard.press('Control+s');assert.equal(await page.evaluate(()=>window.shortcutSaves),1);
    const nativeUndo=await panel.evaluate(p=>{
      const input=p.shadowRoot.querySelector('aside input:not([type=checkbox])');
      const e=new KeyboardEvent('keydown',{key:'z',ctrlKey:true,bubbles:true,composed:true,cancelable:true});input.dispatchEvent(e);
      return {prevented:e.defaultPrevented,name:p.floor.name};
    });
    assert.deepEqual(nativeUndo,{prevented:false,name:'Shortcut edit'});
    await panel.evaluate(p=>{p.data.is_admin=false;p.render();});
    assert.equal(await panel.getByRole('group',{name:'Drawing tools',exact:true}).count(),0);
    assert.equal(await panel.evaluate(p=>{const e=new KeyboardEvent('keydown',{key:'s',ctrlKey:true,bubbles:true,composed:true,cancelable:true});p.svg.dispatchEvent(e);return e.defaultPrevented;}),false);
    assert.equal(await page.evaluate(()=>window.shortcutSaves),1);
    await panel.evaluate(p=>{p.data.is_admin=true;p.save=window.originalSave;p.model=window.beforeToolbar.map;p.notice=window.beforeToolbar.notice;p.dirty=false;p.undoStack=[];p.redoStack=[];p.render();});
    // Dense scanner lists: no repeated visible Group label, no squeezed names,
    // searchable group badges, explicit hidden selections and live action state.
    await panel.evaluate(p=>{
      window.beforeScannerSidebar=structuredClone(p.model);
      for(let i=3;i<35;i++)p.model.scanners.push({...p.model.scanners[0],id:`dense-${i}`,name:`Wall switch ${i} with an intentionally very long Bluetooth scanner name`,group:'Synthetic cluster'});
      p.render();
    });
    assert.equal(await panel.locator('.scanner-row').count(),35);
    assert.equal(await panel.locator('.scanner-check').first().innerText(),'');
    assert.equal(await panel.getByRole('button',{name:'Group selected',exact:true}).isDisabled(),true);
    assert.equal(await panel.getByRole('button',{name:'Ungroup selected',exact:true}).isDisabled(),true);
    assert.ok(await panel.locator('aside').evaluate(a=>a.scrollWidth<=a.clientWidth+1));
    const scannerSearch=panel.getByRole('searchbox',{name:'Search scanners',exact:true});
    await scannerSearch.fill('Wall switch 34');
    assert.equal(await panel.locator('.scanner-row:visible').count(),1);
    assert.ok(await scannerSearch.evaluate(i=>i.getRootNode().activeElement===i));
    const denseCheck=panel.getByRole('checkbox',{name:'Group Wall switch 34 with an intentionally very long Bluetooth scanner name',exact:true});
    await denseCheck.check();
    assert.equal(await panel.getByRole('button',{name:'Group selected',exact:true}).isDisabled(),true);
    assert.equal(await panel.getByRole('button',{name:'Ungroup selected',exact:true}).isEnabled(),true);
    await scannerSearch.fill('Scanner 0');
    await panel.getByRole('checkbox',{name:'Group Scanner 0',exact:true}).check();
    assert.ok((await panel.locator('[data-scanner-count]').innerText()).includes('2 selected'));
    assert.equal(await panel.getByRole('button',{name:'Group selected',exact:true}).isEnabled(),true);
    await scannerSearch.fill('no-matching-switch');
    assert.equal(await panel.locator('.scanner-row:visible').count(),0);
    assert.ok((await panel.locator('[data-scanner-empty]').innerText()).includes('No scanners match'));
    await panel.getByRole('button',{name:'Clear selection',exact:true}).click();
    assert.equal(await panel.evaluate(p=>p.groupSelection.size),0);
    await scannerSearch.fill('Synthetic cluster');
    assert.equal(await panel.locator('.scanner-row:visible').count(),32);
    await panel.locator('aside').evaluate(a=>{const d=a.querySelector('.scanner-search').closest('details');a.scrollTop+=d.getBoundingClientRect().top-a.getBoundingClientRect().top;});
    await page.screenshot({path:'/tmp/bermuda-map-dev16-scanners.png'});
    await scannerSearch.fill('Wall switch 34');
    await panel.getByRole('button',{name:'Edit Wall switch 34 with an intentionally very long Bluetooth scanner name',exact:true}).click();
    assert.equal(await panel.locator('aside > details').first().getAttribute('data-selection'),'');
    assert.equal(await scannerSearch.inputValue(),'Wall switch 34');
    await page.screenshot({path:'/tmp/bermuda-map-dev16-sidebar.png'});
    await panel.evaluate(p=>{p.model=window.beforeScannerSidebar;p.selected=null;p.scannerFilter='';p.groupSelection.clear();p.render();});
    await panel.getByText('Live positions',{exact:true}).click();
    // Wall/motion diagnostics and tunable stability appear without extra entities.
    await panel.evaluate(p=>{
      const pos=p.live.positions['beacon-a'];pos.tracking_state='map_constrained';pos.walls_used=1;pos.wall_loss_max=12;
      pos.scanner_diagnostics=[{scanner_id:'scanner-0',wall_loss:12,residual:2,noise:6,weight:1}];
      p.updateLive();
      for(const d of p.shadowRoot.querySelectorAll('details'))if(d.querySelector('table'))d.open=true;
    });
    assert.ok((await panel.locator('aside').innerText()).includes('max signal loss 12 dB'));
    // Placement picker excludes every floor, refreshes after placement/undo/removal,
    // and cannot silently relocate a scanner when a stale selection survives.
    const picker=panel.getByRole('combobox',{name:'Unplaced scanners'});
    assert.equal(await picker.isDisabled(),true);
    assert.equal(await picker.locator('option').innerText(),'All scanners placed');
    await panel.evaluate(p=>{
      p.data.discovered.scanners.push({id:'scanner-new',name:'New scanner'});
      p.model.scanners[2].floor_id='upper';p.render();
    });
    assert.deepEqual(await picker.locator('option').allTextContents(),['Choose unplaced scanner','New scanner']);
    await picker.selectOption('scanner-new');await clickWorld(5,5);
    assert.equal(await picker.isDisabled(),true);
    assert.equal(await panel.evaluate(p=>p.scannerChoice),'');
    await panel.evaluate(p=>p.history('undo'));
    assert.deepEqual(await picker.locator('option').allTextContents(),['Choose unplaced scanner','New scanner']);
    await panel.evaluate(p=>{
      p.scannerChoice='scanner-0';
      p.model.scanners=p.model.scanners.filter(s=>s.id!=='scanner-1');p.render();
    });
    assert.deepEqual(await picker.locator('option').allTextContents(),['Choose unplaced scanner','Scanner 1','New scanner']);
    await panel.evaluate(p=>{
      p.model=structuredClone(p.data.map);p.data.discovered.scanners.pop();
      p.undoStack=[];p.redoStack=[];p.dirty=false;p.selected=null;p.render();
    });
    // Calibration: choose first, move, explicitly start, hold, and await server confirmation.
    await panel.evaluate(p=>{
      window.captureCalls=[];window.originalCallWS=p.hass.callWS;
      p.hass.callWS=async message=>{
        if(message.action==='calibration/capture'){
          window.captureCalls.push(message.data);
          if(window.failCapture)throw new Error('Synthetic capture refused');
          return {target_id:'beacon-a',floor_id:'ground',points:0,capturing:true,
            capture:{...message.data,floor_id:'ground',remaining:12}};
        }
        return window.originalCallWS(message);
      };
      p.acceptLive({...p.live,calibration:{target_id:'beacon-a',floor_id:'ground',points:0,capturing:false}});
      p.setTool('calibrate');
    });
    await clickWorld(3,3);
    assert.equal(await page.evaluate(()=>window.captureCalls.length),0);
    assert.ok((await panel.locator('.cal-guide').innerText()).includes('Move to the marked spot'));
    assert.equal(await panel.locator('[data-calibration-marker="ready"]').count(),1);
    await panel.getByRole('button',{name:'Start recording (12s)',exact:true}).click();
    assert.deepEqual(await page.evaluate(()=>window.captureCalls),[{x:3,y:3,duration:12}]);
    assert.equal(await panel.locator('[data-calibration-marker="capturing"] text').textContent(),'12s');
    await clickWorld(6,6);assert.equal(await page.evaluate(()=>window.captureCalls.length),1);
    await panel.evaluate(p=>{p.calibrationReceived=performance.now()-6000;p.updateCalibration();});
    const arc=await panel.locator('[data-calibration-ring]').getAttribute('stroke-dasharray');
    assert.ok(Number(arc.split(' ')[0])<=50&&Number(arc.split(' ')[0])>40);
    await panel.evaluate(p=>{p.calibrationReceived=performance.now()-13000;p.updateCalibration();});
    assert.ok((await panel.locator('.cal-guide').innerText()).includes('waiting for Home Assistant'));
    assert.ok(!(await panel.locator('.cal-guide').innerText()).includes('You can move now'));
    await panel.evaluate(p=>{
      p.acceptLive({...p.live,calibration:{target_id:'beacon-a',floor_id:'ground',points:1,capturing:false,
        last_capture:'Point recorded',last_point:{x:3,y:3,floor_id:'ground'}}});p.drawMap();p.updateLive();
    });
    assert.ok((await panel.locator('.cal-guide').innerText()).includes('You can move now'));
    assert.equal(await panel.evaluate(p=>p.calTimer),null);
    // Wrong floor hides the marker, redraws preserve it, and failed attempts offer a retry.
    await panel.evaluate(p=>{
      p.live.calibration.last_point.floor_id='upper';p.drawMap();
    });
    assert.equal(await panel.locator('[data-calibration-marker]').count(),0);
    await panel.evaluate(p=>{
      p.live.calibration.last_point.floor_id='ground';p.live.calibration.last_capture='Not enough new observations from three scanners; try again';p.drawMap();p.updateLive();
    });
    assert.ok((await panel.locator('.cal-guide').innerText()).includes('No point saved'));
    await panel.getByRole('button',{name:'Retry this spot',exact:true}).click();
    await page.evaluate(()=>{window.failCapture=true;});
    await panel.getByRole('button',{name:'Start recording (12s)',exact:true}).click();
    await panel.locator('.error').filter({hasText:'Synthetic capture refused'}).waitFor();
    assert.equal(await panel.locator('[data-calibration-marker="ready"]').count(),1);
    await panel.evaluate(p=>{
      p.calPoint=null;
      p.acceptLive({...p.live,calibration:{target_id:'beacon-a',floor_id:'ground',points:6,capturing:false,
        fit:{improved:false,reason:'Signal fit improved but positions got worse.',
          before:{median_rssi_error:8,median_position_error:2},after:{median_rssi_error:3,median_position_error:4}}}});
      p.render();
    });
    assert.ok((await panel.locator('.cal-guide').innerText()).includes('Signal fit improved but positions got worse.'));
    assert.ok((await panel.locator('.cal-guide').innerText()).includes('8 → 3 dB'));
    assert.equal(await panel.getByRole('button',{name:'Apply',exact:true,includeHidden:true}).isDisabled(),true);
    await panel.evaluate(p=>{p.live.calibration.fit.improved=true;p.updateLive();});
    assert.equal(await panel.getByRole('button',{name:'Apply',exact:true,includeHidden:true}).isEnabled(),true);
    await panel.evaluate(p=>{
      p.hass.callWS=window.originalCallWS;p.error='';p.acceptLive({...p.live,calibration:null});p.render();
    });
    assert.equal(await panel.locator('[data-calibration-marker]').count(),0);
    assert.equal(await panel.locator('.cal-guide').isVisible(),false);
    await panel.getByRole('button',{name:'Wall',exact:true}).click();
    async function clickWorld(x,y,double=false){const point=await panel.locator('svg.map-svg').evaluate((svg,[x,y])=>{
      const p=new DOMPoint(x,y).matrixTransform(svg.getScreenCTM());return {x:p.x,y:p.y};},[x,y]);if(double)await page.mouse.dblclick(point.x,point.y);else await page.mouse.click(point.x,point.y);
      const inspector=panel.locator('details[data-selection]');
      if(await inspector.count()&&!await inspector.evaluate(d=>d.open))await inspector.locator('summary').click();
    }
    await clickWorld(2,2);
    assert.equal(await panel.getByRole('button',{name:'Remove last point',exact:true}).isEnabled(),true);
    assert.equal(await panel.getByRole('button',{name:'Cancel drawing',exact:true}).isEnabled(),true);
    assert.equal(await panel.locator('.draft-count').innerText(),'1 point');
    async function moveWorld(x,y){const point=await panel.locator('svg.map-svg').evaluate((svg,[x,y])=>{
      const p=new DOMPoint(x,y).matrixTransform(svg.getScreenCTM());return {x:p.x,y:p.y};},[x,y]);await page.mouse.move(point.x,point.y);}
    async function previewPoint(){return panel.locator('[data-wall-preview] line').evaluate(line=>[Number(line.getAttribute('x2')),Number(line.getAttribute('y2'))]);}
    await moveWorld(7,2.75);
    assert.deepEqual(await previewPoint(),[7,2.75]);
    assert.equal(await panel.evaluate(p=>p.draft.length),1); // hover never commits
    await page.keyboard.down('Control');
    assert.deepEqual(await previewPoint(),[7,2]); // key change without mouse motion
    await moveWorld(2.75,6);assert.deepEqual(await previewPoint(),[2,6]);
    await moveWorld(5,4.5);assert.deepEqual(await previewPoint(),[4.75,4.75]);
    // Grid-off and floor-edge clipping must preserve exact angles in all octants.
    const geometry=await page.evaluate(async()=>{
      const {wallEndpoint}=await import('/drawing.js');const floor={width:10,height:8};
      return {octants:[[9,5],[9,7],[5,7],[1,7],[1,5],[1,1],[5,1],[9,1]].map(p=>wallEndpoint(p,[5,4],true,floor)),
        edge:wallEndpoint([10,6],[9,4],true,floor),free:wallEndpoint([3.13,4.27],[2,2],false,floor)};
    });
    for(const [x,y] of geometry.octants){const dx=x-5,dy=y-4;assert.ok(dx===0||dy===0||Math.abs(dx)===Math.abs(dy));}
    assert.deepEqual(geometry.edge,[10,5]);assert.deepEqual(geometry.free,[3.13,4.27]);
    await page.keyboard.up('Control');
    await panel.evaluate(p=>p.snap=false);await moveWorld(5.13,4.27);
    const unsnapped=await previewPoint();assert.ok(Math.abs(unsnapped[0]-5.13)<1e-6);assert.ok(Math.abs(unsnapped[1]-4.27)<1e-6);
    await panel.evaluate(p=>p.snap=true);await moveWorld(7,2.75);
    await page.keyboard.down('Control');await clickWorld(7,2.75,true);await page.keyboard.up('Control');
    assert.equal(await panel.evaluate(p=>p.draft.length),0);
    assert.equal(await panel.evaluate(p=>p.floor.walls[0].points.length),2);
    assert.deepEqual(await panel.evaluate(p=>p.floor.walls[0].points),[[2,2],[7,2]]);
    assert.equal(await panel.locator('[data-wall-preview]').count(),0);
    // Cancelling or switching tools removes the transient segment without a saved wall.
    await clickWorld(3,3);await moveWorld(4,4);assert.equal(await panel.locator('[data-wall-preview]').count(),1);
    await panel.locator('svg.map-svg').focus();await page.keyboard.press('Escape');
    assert.equal(await panel.locator('[data-wall-preview]').count(),0);
    assert.equal(await panel.evaluate(p=>p.floor.walls.length),1);
    assert.ok(await panel.getByRole('button',{name:'Wall',exact:true}).locator('svg.action-icon').count());
    // Separate settings scrollport must never drag the map or the containing page away.
    const mapTop=await panel.locator('svg.map-svg').evaluate(svg=>svg.getBoundingClientRect().top);
    await panel.locator('aside').evaluate(aside=>{aside.scrollTop=350;});
    await panel.evaluate(p=>p.change(()=>p.floor.name='Scroll test'));
    assert.ok(await panel.locator('aside').evaluate(aside=>aside.scrollTop)>=300);
    const side=await panel.locator('aside').boundingBox();
    await page.mouse.move(side.x+side.width/2,side.y+side.height/2);await page.mouse.wheel(0,500);
    assert.equal(await panel.locator('svg.map-svg').evaluate(svg=>svg.getBoundingClientRect().top),mapTop);
    assert.equal(await page.evaluate(()=>document.scrollingElement.scrollTop),0);
    // Restore this temporary edit so the existing save/undo assertions retain their meaning.
    await panel.evaluate(p=>{p.model.floors[0].name='Synthetic floor';p.undoStack.pop();});
    assert.equal(await panel.evaluate(p=>p.error), "");
    assert.equal(await panel.evaluate(p=>p.model.floors[0].walls.length),1);
    await panel.getByRole('button',{name:'Save changes *',exact:true}).click();
    await panel.getByRole('button',{name:'Saved',exact:true}).waitFor();
    assert.equal(await panel.evaluate(p=>p.model.revision),1);
    // Save must not discard edits made while the request is pending; undo keeps current revision.
    await panel.getByRole('button',{name:'Undo',exact:true}).click();
    assert.equal(await panel.evaluate(p=>p.model.revision),1);
    await page.evaluate(()=>{
      const p=document.querySelector('bermuda-map-panel');window.deferSave=true;
      p.change(()=>p.floor.name='Before save');window.pendingSave=p.save();
    });
    await page.waitForFunction(()=>Boolean(window.finishSave));
    await panel.evaluate(p=>p.change(()=>p.floor.name='Newer unsaved edit'));
    await page.evaluate(async()=>{window.deferSave=false;window.finishSave();await window.pendingSave;});
    assert.equal(await panel.evaluate(p=>p.floor.name),'Newer unsaved edit');
    assert.equal(await panel.evaluate(p=>p.dirty),true);
    assert.equal(await panel.evaluate(p=>p.model.revision),2);
    // A new panel instance on the same authenticated connection recovers an unsaved SPA draft.
    await page.evaluate(()=>{
      document.querySelector('bermuda-map-panel').remove();
      const p=document.createElement('bermuda-map-panel');p.hass=window.fakeHass;document.querySelector('#ha-panel').append(p);
    });
    await panel.getByRole('heading',{name:'Bermuda Map',exact:true}).waitFor();
    assert.equal(await panel.evaluate(p=>p.floor.name),'Newer unsaved edit');
    assert.equal(await panel.evaluate(p=>p.dirty),true);
    await panel.getByRole('button',{name:'Save changes *',exact:true}).click();
    await panel.getByRole('button',{name:'Saved',exact:true}).waitFor();
    await panel.getByRole('button',{name:'Exclude',exact:true}).click();
    for(const point of [[2,4],[4,4],[4,6]])await clickWorld(...point);
    await panel.locator('svg.map-svg').focus();await page.keyboard.press('Enter');
    await panel.getByRole('button',{name:'Select / move',exact:true}).click();
    await clickWorld(3.5,4.5);
    assert.equal(await panel.locator('svg [data-kind="excluded"][data-vertex]').count(),3);
    const vertex=panel.locator('svg [data-kind="excluded"][data-vertex="0"]');
    const handle=await vertex.boundingBox();
    await page.mouse.move(handle.x+handle.width/2,handle.y+handle.height/2);await page.mouse.down();
    const moved=await panel.locator('svg.map-svg').evaluate(svg=>{const p=new DOMPoint(1.75,3.75).matrixTransform(svg.getScreenCTM());return {x:p.x,y:p.y};});
    await page.mouse.move(moved.x,moved.y);await page.mouse.up();
    assert.deepEqual(await panel.evaluate(p=>p.floor.excluded[0][0]),[1.75,3.75]);
    await panel.getByRole('button',{name:'Delete selected',exact:true}).click();
    assert.equal(await panel.evaluate(p=>p.floor.excluded.length),0);
    // Group real controls, then place/edit/drag typed openings on an actual polyline.
    await panel.evaluate(p=>{
      window.beforeGroups={map:structuredClone(p.model),saved:structuredClone(p.data.map)};
      p.floor.walls=[{id:'typed-wall',points:[[1,2],[9,2],[9,7]],material:'concrete',loss:12,thickness:.15,openings:[]}];
      p.setTool('pan');
    });
    await panel.getByRole('checkbox',{name:'Group Scanner 0',exact:true}).check();
    await panel.getByRole('checkbox',{name:'Group Scanner 1',exact:true}).check();
    await panel.getByRole('button',{name:'Group selected',exact:true}).click();
    await panel.getByRole('textbox',{name:'Scanner group name',exact:true}).fill('Switch pair');
    await panel.getByRole('button',{name:'OK',exact:true}).click();
    assert.deepEqual(await panel.evaluate(p=>p.model.scanners.slice(0,2).map(s=>s.group)),['Switch pair','Switch pair']);
    await panel.getByRole('button',{name:'Door',exact:true}).click();
    await moveWorld(4,2);
    assert.equal(await panel.locator('[data-opening-preview] [data-door-swing]').count(),1);
    await clickWorld(4,2);
    assert.equal(await panel.evaluate(p=>p.floor.walls[0].openings[0].passable),true);
    await panel.getByRole('button',{name:'Window',exact:true}).click();
    await clickWorld(9,5);
    assert.deepEqual(await panel.evaluate(p=>{const o=p.floor.walls[0].openings[1];return [o.kind,o.segment,o.loss,o.passable];}),['window',1,2,false]);
    // Architectural ink follows true width and wall orientation; floor image gaps are
    // geometry cuts, not opaque background-coloured strokes. No map migration needed.
    assert.equal(await panel.locator('[data-kind="opening"] [data-door-swing]').count(),1);
    assert.equal(await panel.locator('[data-kind="opening"] [data-door-leaf]').count(),1);
    assert.equal(await panel.locator('[data-kind="opening"] [data-window-frame]').count(),1);
    assert.equal(await panel.locator('[data-kind="opening"] [data-window-glazing]').count(),2);
    assert.equal(await panel.locator('[data-kind="wall"] [data-wall-solid]').count(),4);
    const symbols=await panel.evaluate(async p=>{
      const {drawOpening,solidWallRanges}=await import('/renderer.js');
      const wall=p.floor.walls[0];
      const windowNode=p.svg.querySelector('[data-symbol="window"]');
      const legacy=drawOpening({...wall,points:[[5,5],[2,2]]},{segment:0,start:0,end:.5,loss:2,passable:false});
      const generic=drawOpening(wall,{segment:0,start:0,end:.1,kind:'opening',loss:0,passable:true});
      return {rotation:windowNode.getAttribute('transform'),width:Number(windowNode.querySelector('rect').getAttribute('width')),
        legacyKind:legacy.dataset.symbol,legacyRotation:legacy.getAttribute('transform'),
        genericArcs:generic.querySelectorAll('[data-door-swing]').length,
        ranges:solidWallRanges({openings:[{segment:0,start:.5,end:.7},{segment:0,start:0,end:.2},{segment:0,start:.7,end:1}]},0)};
    });
    assert.ok(symbols.rotation.endsWith('rotate(90)'));
    assert.ok(Math.abs(symbols.width-1.2)<1e-8);
    assert.equal(symbols.legacyKind,'window');assert.ok(symbols.legacyRotation.endsWith('rotate(-135)'));
    assert.equal(symbols.genericArcs,0);assert.deepEqual(symbols.ranges,[[.2,.5]]);
    await panel.getByRole('button',{name:'Select / move',exact:true}).click();
    await clickWorld(4,2);
    const orientation=()=>panel.locator('[data-symbol="door"] [data-door-orientation]').evaluate(g=>{
      const m=g.transform.baseVal.consolidate().matrix;return [m.a,m.d,m.e,m.f];
    });
    const originalDoor=await panel.evaluate(p=>structuredClone(p.floor.walls[0].openings[0]));
    assert.deepEqual(await orientation(),[1,1,0,0]);
    await panel.getByRole('button',{name:'Flip hinge',exact:true}).click();
    let mirror=await orientation();assert.deepEqual(mirror.slice(0,2),[-1,1]);assert.ok(Math.abs(mirror[2]-.9)<1e-6);
    await panel.getByRole('button',{name:'Flip swing',exact:true}).click();
    mirror=await orientation();assert.deepEqual(mirror.slice(0,2),[-1,-1]);
    await panel.getByRole('button',{name:'Flip hinge',exact:true}).click();
    assert.deepEqual(await orientation(),[1,-1,0,0]);
    await panel.getByRole('button',{name:'Flip swing',exact:true}).click();
    assert.deepEqual(await orientation(),[1,1,0,0]);
    assert.deepEqual(await panel.evaluate(p=>{const {hinge_flipped,swing_flipped,...physical}=p.floor.walls[0].openings[0];return physical;}),originalDoor);
    await panel.getByRole('button',{name:'Flip hinge',exact:true}).click();
    await panel.getByRole('button',{name:'Flip swing',exact:true}).click();
    assert.equal(await panel.getByRole('button',{name:'Flip hinge',exact:true}).getAttribute('aria-pressed'),'true');
    assert.equal(await panel.getByRole('button',{name:'Flip swing',exact:true}).getAttribute('aria-pressed'),'true');
    await panel.getByRole('button',{name:'Undo',exact:true}).click();
    assert.equal(await panel.evaluate(p=>p.floor.walls[0].openings[0].swing_flipped),false);
    await panel.getByRole('button',{name:'Redo',exact:true}).click();
    assert.equal(await panel.evaluate(p=>p.floor.walls[0].openings[0].swing_flipped),true);
    await page.screenshot({path:'/tmp/bermuda-map-dev13-architectural.png'});
    await panel.getByRole('button',{name:'Select / move',exact:true}).click();
    await clickWorld(9,5);
    assert.equal(await panel.evaluate(p=>p.selected.kind),'opening');
    await panel.getByLabel('Signal loss (dB)',{exact:true}).fill('4');
    await panel.getByLabel('Signal loss (dB)',{exact:true}).press('Tab');
    assert.equal(await panel.evaluate(p=>p.floor.walls[0].openings[1].loss),4);
    await panel.getByLabel('Width (m)',{exact:true}).fill('1.6');
    await panel.getByLabel('Width (m)',{exact:true}).press('Tab');
    assert.ok(await panel.evaluate(p=>{const o=p.floor.walls[0].openings[1];return Math.abs((o.end-o.start)*5-1.6)<1e-8;}));
    await clickWorld(4,2);await page.mouse.down();await moveWorld(5,2);await page.mouse.up();
    assert.ok(await panel.evaluate(p=>{const o=p.floor.walls[0].openings[0];return Math.abs((o.start+o.end)/2-.5)<1e-6;}));
    await panel.getByRole('button',{name:'Delete selected',exact:true}).click();
    assert.equal(await panel.evaluate(p=>p.floor.walls[0].openings.length),1);
    await panel.getByRole('button',{name:'Undo',exact:true}).click();
    assert.equal(await panel.evaluate(p=>p.floor.walls[0].openings.length),2);
    await panel.evaluate(p=>p.save());
    assert.equal(await panel.evaluate(p=>p.data.map.scanners[0].group),'Switch pair');
    assert.equal(await panel.evaluate(p=>p.data.map.floors[0].walls[0].openings[1].kind),'window');
    assert.deepEqual(await panel.evaluate(p=>{const o=p.data.map.floors[0].walls[0].openings[0];return [o.hinge_flipped,o.swing_flipped];}),[true,true]);
    await panel.evaluate(p=>{p.model=window.beforeGroups.map;p.data.map=window.beforeGroups.saved;p.selected=null;p.dirty=false;p.undoStack=[];p.redoStack=[];p.setTool('pan');});
    // Portable bundles use only authenticated existing APIs and rewrite uploaded image IDs.
    const portable=await page.evaluate(async()=>{
      const {exportBundle,prepareImport,applyImport}=await import('/bundle.js');
      const old='1'.repeat(32);window.syntheticData.map.floors[0].background={asset_id:old,x:0,y:0,width:5,height:5,opacity:.5};
      const exported=await exportBundle(window.fakeHass);
      const prepared=await prepareImport(window.fakeHass,exported);
      const saved=await applyImport(window.fakeHass,prepared,window.syntheticData.map.revision);
      return {count:Object.keys(exported.assets).length,old,newId:saved.floors[0].background.asset_id,uploads:window.uploadedAssets.length};
    });
    assert.equal(portable.count,1);assert.equal(portable.uploads,1);assert.notEqual(portable.newId,portable.old);
    // A genuinely bounded smaller parent must be respected, without depending on it.
    await page.evaluate(()=>{document.querySelector('#ha-panel').style.height='620px';});
    await page.waitForFunction(()=>{const p=document.querySelector('bermuda-map-panel'),parent=p.parentElement;return p.getBoundingClientRect().bottom<=parent.getBoundingClientRect().bottom;});
    assert.ok(await panel.evaluate(p=>p.clientHeight<=604));
    await page.evaluate(()=>{document.querySelector('#ha-panel').style.height='auto';});
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    // Header/safe-area changes and resize must update the standalone bound height.
    await page.evaluate(()=>{document.querySelector('#ha-header').style.height='96px';});
    await page.waitForFunction(()=>document.scrollingElement.scrollHeight<=window.innerHeight+1);
    assert.ok(await panel.evaluate(p=>p.getBoundingClientRect().bottom<=window.innerHeight));
    await page.evaluate(()=>{document.querySelector('#ha-header').style.height='56px';});
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    await page.setViewportSize({width:390,height:844});
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    assert.equal(await panel.locator('svg.map-svg').isVisible(),true);
    assert.ok(await panel.evaluate(p=>p.getBoundingClientRect().bottom<=window.innerHeight));
    await panel.getByRole('button',{name:'Hide controls',exact:true}).click();
    assert.equal(await panel.locator('aside').count(),0);
    const expanded=await panel.locator('svg.map-svg').boundingBox();
    await panel.getByRole('button',{name:'Show controls',exact:true}).click();
    const compact=await panel.locator('svg.map-svg').boundingBox();
    assert.ok(expanded.height>compact.height);
    assert.equal(await page.evaluate(()=>document.scrollingElement.scrollHeight<=window.innerHeight+1),true);
    await page.evaluate(()=>{
      const card=document.createElement('bermuda-map-card');card.setConfig({title:'Synthetic card'});card.hass=window.fakeHass;document.body.append(card);
    });
    const card=page.locator('bermuda-map-card');await card.getByRole('heading',{name:'Synthetic card'}).waitFor();
    assert.equal(await card.getByRole('button',{name:'Wall',exact:true}).count(),0);
    assert.equal(await card.evaluate(c=>c.hasAttribute('data-viewport-bound')),false);
    // Actual browser-emulated touch events, not mouse events with a narrow viewport.
    const touchPage=await browser.newPage({viewport:{width:390,height:844},hasTouch:true,isMobile:true});
    touchPage.on('pageerror',e=>errors.push(e.message));
    await touchPage.route('http://bermuda-map.test/**',serve);
    await touchPage.goto('http://bermuda-map.test/harness');
    const mobileData=await panel.evaluate(p=>structuredClone(p.data));
    await touchPage.evaluate(async data=>{
      await import('/panel.js');data.map.floors[0].background=null;
      const p=document.createElement('bermuda-map-panel');
      p.hass={user:{id:'touch-admin'},callWS:async()=>structuredClone(data),connection:{subscribeMessage:async cb=>{cb(structuredClone(data.live));return ()=>{};}}};
      document.querySelector('#ha-panel').append(p);
    },mobileData);
    const mobile=touchPage.locator('bermuda-map-panel');
    await mobile.getByRole('combobox',{name:'Drawing tool'}).waitFor();
    assert.equal(await mobile.locator('aside details[open]').count(),0);
    await mobile.getByText('Scanners',{exact:true}).tap();
    await mobile.getByRole('searchbox',{name:'Search scanners',exact:true}).fill('Scanner 0');
    const touchCheck=mobile.getByRole('checkbox',{name:'Group Scanner 0',exact:true});
    await touchCheck.tap();
    await touchPage.waitForFunction(()=>document.querySelector('bermuda-map-panel').groupSelection.has('scanner-0'));
    assert.ok(await touchCheck.evaluate(i=>{const r=i.closest('.scanner-check').getBoundingClientRect();return r.width>=40&&r.height>=44;}));
    await mobile.getByRole('button',{name:'Clear selection',exact:true}).tap();
    await touchPage.waitForFunction(()=>document.querySelector('bermuda-map-panel').groupSelection.size===0);
    assert.equal(await mobile.evaluate(p=>p.groupSelection.size),0);
    await mobile.getByRole('searchbox',{name:'Search scanners',exact:true}).fill('');
    assert.ok(await mobile.locator('aside').evaluate(a=>a.scrollWidth<=a.clientWidth+1));
    await mobile.getByRole('combobox',{name:'Drawing tool'}).selectOption('wall');
    await mobile.getByRole('button',{name:'Lock 45°',exact:true}).tap();
    assert.equal(await mobile.getByRole('button',{name:'Lock 45°',exact:true}).getAttribute('aria-pressed'),'true');
    const mobilePoint=async(x,y)=>mobile.locator('svg.map-svg').evaluate((svg,point)=>{const p=new DOMPoint(...point).matrixTransform(svg.getScreenCTM());return {x:p.x,y:p.y};},[x,y]);
    for(const xy of [[2,2],[4,3]]){const pt=await mobilePoint(...xy);await touchPage.touchscreen.tap(pt.x,pt.y);}
    const draft=await mobile.evaluate(p=>structuredClone(p.draft));
    assert.equal(draft.length,2);assert.ok(Math.abs((draft[1][0]-draft[0][0])-(draft[1][1]-draft[0][1]))<1e-6);
    assert.equal(await mobile.getByRole('button',{name:'Finish shape',exact:true}).isEnabled(),true);
    const wallCount=await mobile.evaluate(p=>p.floor.walls.length);
    await mobile.getByRole('button',{name:'Finish shape',exact:true}).tap();
    assert.equal(await mobile.evaluate(p=>p.floor.walls.length),wallCount+1);
    const pt=await mobilePoint(3,3);await touchPage.touchscreen.tap(pt.x,pt.y);
    await mobile.getByRole('button',{name:'Remove last point',exact:true}).tap();
    assert.equal(await mobile.evaluate(p=>p.draft.length),0);
    // Pinch/pan while in wall mode must never add points or mutate geometry.
    const cdp=await touchPage.context().newCDPSession(touchPage);
    const rect=await mobile.locator('svg.map-svg').boundingBox();
    const cx=rect.x+rect.width/2,cy=rect.y+rect.height/2;
    const originalView=await mobile.evaluate(p=>(p.view??p.svg.getAttribute('viewBox').split(' ').map(Number)));
    const originalGeometry=await mobile.evaluate(p=>JSON.stringify(p.model));
    const fingers=(distance,dx=0)=>[{id:1,x:cx-distance/2+dx,y:cy},{id:2,x:cx+distance/2+dx,y:cy}];
    await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:fingers(60)});
    await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:fingers(110,12)});
    await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
    assert.ok(await mobile.evaluate((p,width)=>p.view[2]<width*.8,originalView[2]));
    assert.equal(await mobile.evaluate(p=>p.draft.length),0);
    assert.equal(await mobile.evaluate(p=>JSON.stringify(p.model)),originalGeometry);
    assert.equal(await mobile.evaluate(p=>p.touches.size),0);
    // Cancellation must not leave a pinch active or generate a phantom endpoint.
    await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:fingers(60)});
    await cdp.send('Input.dispatchTouchEvent',{type:'touchCancel',touchPoints:[]});
    assert.equal(await mobile.evaluate(p=>p.pinching),false);
    assert.equal(await mobile.evaluate(p=>p.touches.size),0);
    await mobile.getByRole('button',{name:'Fit',exact:true}).tap();
    await mobile.getByRole('combobox',{name:'Drawing tool'}).selectOption('pan');
    const beforePan=await mobile.evaluate(p=>p.svg.getAttribute('viewBox'));
    await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{id:1,x:cx,y:cy}]});
    await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{id:1,x:cx+35,y:cy+20}]});
    await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
    assert.notEqual(await mobile.evaluate(p=>p.svg.getAttribute('viewBox')),beforePan);
    assert.equal(await mobile.getByRole('button',{name:'Show controls',exact:true}).count(),0);
    assert.ok(await mobile.getByRole('button',{name:'Hide controls',exact:true}).evaluate(b=>b.getBoundingClientRect().height>=44));
    assert.ok(await mobile.locator('svg.map-svg').evaluate(s=>s.getBoundingClientRect().height>180));
    await mobile.locator('aside').evaluate(a=>{a.scrollTop=400;});
    assert.equal(await touchPage.evaluate(()=>document.scrollingElement.scrollTop),0);
    assert.ok(await touchPage.evaluate(()=>document.scrollingElement.scrollHeight<=innerHeight+1));
    assert.ok(await touchPage.evaluate(()=>document.scrollingElement.scrollWidth<=innerWidth+1));
    // Touch placement uses the same wall projection, not inaccurate grid snapping.
    await mobile.evaluate(p=>{p.floor.walls=[{id:'touch-openings',points:[[2,2],[8,2]],material:'brick',loss:7,thickness:.15,openings:[]}];p.resetView();});
    await mobile.getByRole('combobox',{name:'Drawing tool'}).selectOption('door');
    const doorPoint=await mobilePoint(5,2);await touchPage.touchscreen.tap(doorPoint.x,doorPoint.y);
    assert.equal(await mobile.evaluate(p=>p.floor.walls[0].openings[0].kind),'door');
    await mobile.getByRole('combobox',{name:'Drawing tool'}).selectOption('select');
    await touchPage.touchscreen.tap(doorPoint.x,doorPoint.y);
    assert.equal(await mobile.evaluate(p=>p.selected.kind),'opening');
    await mobile.locator('details[data-selection] > summary').tap();
    await mobile.getByRole('button',{name:'Flip hinge',exact:true}).tap();
    await mobile.getByRole('button',{name:'Flip swing',exact:true}).tap();
    assert.deepEqual(await mobile.evaluate(p=>{const o=p.floor.walls[0].openings[0];return [o.hinge_flipped,o.swing_flipped];}),[true,true]);
    assert.ok(await touchPage.evaluate(()=>document.scrollingElement.scrollHeight<=innerHeight+1));
    assert.ok(await mobile.locator('.toolbar').evaluate(t=>t.scrollWidth<=t.clientWidth+1));
    assert.ok(await mobile.locator('header').evaluate(t=>t.scrollWidth<=t.clientWidth+1));
    assert.equal(await mobile.locator('.drawing-actions').count(),0);
    await touchPage.screenshot({path:'/tmp/bermuda-map-mobile.png'});
    await touchPage.setViewportSize({width:844,height:390});
    await touchPage.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
    const mapRect=await mobile.locator('svg.map-svg').boundingBox(),asideRect=await mobile.locator('aside').boundingBox();
    assert.ok(asideRect.x>=mapRect.x+mapRect.width-1,'Landscape controls should sit beside the map');
    assert.ok(await touchPage.evaluate(()=>document.scrollingElement.scrollHeight<=innerHeight+1));
    await touchPage.close();
    assert.deepEqual(errors,[]);
    console.log('Synthetic browser smoke passed: collapsed defaults, persisted section/snap/angle/controls across real reload, account/entry isolation, corrupt/blocked storage fallback, collapsed mobile defaults; 35-scanner sidebar search/filter/hidden-selection/actions/long-name containment and touch controls, first-position inspector, four door hinge/swing combinations, mirror undo/redo/save/touch, compact grouped toolbar, contextual drawing state, shortcut save/undo/redo and focus, native text editing/viewer guards, architectural SVG door swing/leaves, framed double glazing, real wall cuts, rotated/legacy symbols, matching previews, receiver grouping, door/window place/edit/drag/undo/save and touch placement, calibration ready/countdown/confirmation/retry, panel/card render, shape editing, save race/undo, navigation recovery, portable backgrounds, live wall preview/Ctrl angle snap, double-click/Enter finish, auto-height/padded HA wrapper, header resize, independent scrolling, icons, collapsible controls, mobile layout, real emulated-touch pinch/pan/cancel, angle lock, point removal, touch drawing, portrait/landscape containment, card sizing isolation. Not an actual HA runtime test.');
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
