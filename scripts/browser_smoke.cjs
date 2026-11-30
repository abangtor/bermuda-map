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
    await page.route('http://bermuda-map.test/**', async route => {
      const filename=new URL(route.request().url()).pathname.slice(1);
      if(filename==='harness')return route.fulfill({contentType:'text/html',body:'<!doctype html><html><body style="margin:0;height:100vh"></body></html>'});
      if(!/^[a-z]+\.js$/.test(filename))return route.abort();
      return route.fulfill({contentType:'text/javascript',body:await fs.readFile(path.join(frontend,filename),'utf8')});
    });
    await page.goto('http://bermuda-map.test/harness');
    await page.evaluate(async () => {
      await import('/panel.js');await import('/card.js');
      const scanners=[[1,1],[9,1],[1,7]].map(([x,y],i)=>({id:`scanner-${i}`,name:`Scanner ${i}`,floor_id:'ground',x,y,z:1.2,offset:0}));
      const map={schema_version:1,revision:0,name:'Synthetic',options:{max_age:15,resolution:.5,reference_rssi:-65,path_loss:2.5,beacon_height:1,noise:6,max_speed:2,interval:2,entity_interval:10,trail_length:60,allow_viewers:false,floor_loss:12,floor_loss_calibrated:false},
        floors:[{id:'ground',name:'Synthetic floor',width:10,height:8,elevation:0,ha_floor_id:'',background:null,rooms:[],walls:[],walkable:[],excluded:[]}],scanners,
        targets:[{id:'beacon-a',name:'Synthetic beacon',floor_id:'ground',color:'#ffb74d',reference_rssi:-65,calibrated:true}]};
      const live={source_ok:true,map_revision:0,positions:{'beacon-a':{x:4,y:4,floor_id:'ground',status:'tracking',uncertainty:2,age:1,contributors:3,trail:[[3,4],[4,4]]}},readings:scanners.map(s=>({target_id:'beacon-a',scanner_id:s.id,rssi:-65,age:1})),calibration:null};
      const data={map,live,discovered:{scanners,targets:map.targets},is_admin:true,areas:[],floors:[]};
      window.fakeHass={user:{id:'synthetic-admin'},callWS:async message=>{
        if(message.type==='bermuda_map/bootstrap')return structuredClone(data);
        if(message.action==='save'){data.map=structuredClone(message.data.map);data.map.revision++;data.live.map_revision=data.map.revision;return structuredClone(data.map);}
        if(message.action==='import')return structuredClone(message.data.map);
        if(message.action==='export')return structuredClone(data.map);
        return null;
      },connection:{subscribeMessage:async callback=>{callback(structuredClone(live));return ()=>{};}}};
      const panel=document.createElement('bermuda-map-panel');panel.style.height='100vh';panel.hass=window.fakeHass;document.body.append(panel);
    });
    const panel=page.locator('bermuda-map-panel');
    await panel.getByRole('heading',{name:'Bermuda Map',exact:true}).waitFor();
    assert.equal(await panel.locator('svg [data-kind="scanner"]').count(),3);
    assert.equal(await panel.locator('svg [data-kind="target"]').count(),1);
    await panel.getByRole('button',{name:'Wall',exact:true}).click();
    async function clickWorld(x,y){const point=await panel.locator('svg').evaluate((svg,[x,y])=>{
      const p=new DOMPoint(x,y).matrixTransform(svg.getScreenCTM());return {x:p.x,y:p.y};},[x,y]);await page.mouse.click(point.x,point.y);}
    await clickWorld(2,2);await clickWorld(7,2);
    assert.equal(await panel.evaluate(p=>p.draft.length),2);
    await panel.getByRole('button',{name:'Finish shape',exact:true}).click();
    assert.equal(await panel.evaluate(p=>p.error), "");
    assert.equal(await panel.evaluate(p=>p.model.floors[0].walls.length),1);
    await panel.getByRole('button',{name:'Save changes *',exact:true}).click();
    await panel.getByRole('button',{name:'Saved',exact:true}).waitFor();
    assert.equal(await panel.evaluate(p=>p.model.revision),1);
    await page.setViewportSize({width:390,height:844});
    assert.equal(await panel.locator('svg').isVisible(),true);
    await page.evaluate(()=>{
      const card=document.createElement('bermuda-map-card');card.setConfig({title:'Synthetic card'});card.hass=window.fakeHass;document.body.append(card);
    });
    const card=page.locator('bermuda-map-card');await card.getByRole('heading',{name:'Synthetic card'}).waitFor();
    assert.equal(await card.getByRole('button',{name:'Wall',exact:true}).count(),0);
    assert.deepEqual(errors,[]);
    console.log('Synthetic browser smoke passed: panel/card render, wall pointer editing, save roundtrip, mobile layout. Not an actual HA runtime test.');
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
