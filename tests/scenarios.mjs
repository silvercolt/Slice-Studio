import {chatAccess} from './chat.mjs'
import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'

async function actionableAlerts({page,go,text,click,stl,printing,monitor,vision}){
 await page.addInitScript(()=>{
  const text='Offset is outside the bounds of the DataView'
  const queue=[{id:'notice:workspace:'+text,text,at:1,level:1,action:'workspace'}]
  localStorage.setItem('slice-studio.notifications.77',JSON.stringify({queue,live:{},finished:[],first:true}))
 })
 await go()
 await text('#name','Twist cup.stl')
 await text('#body77','could not read the preview')
 assert.doesNotMatch(await page.textContent('#body77'),/DataView/)
 await click('#fold77')
 await click('#ack77')
 const truncated=Buffer.alloc(94)
 truncated.writeUInt32LE(30,80)
 await page.setInputFiles('#file',{name:'broken.stl',mimeType:'model/stl',buffer:truncated})
 await text('#body77','Workspace · Model preview')
 await text('#body77','broken.stl')
 await text('#body77','binary STL')
 await text('#name','Twist cup.stl')
 const chooser=page.waitForEvent('filechooser')
 await click('#action77')
 await (await chooser).setFiles({name:'fixed.stl',mimeType:'model/stl',buffer:stl})
 await text('#name','fixed.stl')
 await click('#fold77')
 await click('#ack77')
 printing('printing')
 Object.assign(vision,{enabled:true,stale:false,job:monitor.controlId,status:'Possible strand buildup',streak:2,advice:'Inspect for tangled strands near the nozzle'})
 await click('[data-tab="monitor"]')
 await text('#body77','Local AI suggestion')
 await text('#body77','Inspect for tangled strands')
 vision.job='other'
 const refreshed=page.waitForResponse(r=>r.url().endsWith('/api/vision'))
 await click('#mrefresh')
 await refreshed
 await page.waitForFunction(()=>!document.querySelector('#body77').textContent.includes('Local AI suggestion'))
 await text('#body77','Review the latest camera frame')
}

async function workspace({go,page,click,text,submitted,last,stl,j,state}){
 await go()
 await text('#name','Twist cup.stl')
 assert.match(await page.textContent('#dims'),/×/)
 await click('#reset')
 await click('[data-slot="2"]')
 await page.setInputFiles('#file',{name:'sample.stl',mimeType:'model/stl',buffer:stl})
 await text('#name','sample.stl')
 await click('#slice')
 await text('#result','Slice review')
 assert.equal(await page.isDisabled('#stage'),true)
 assert.equal(submitted('slice')[0].query.get('slot'),'2')
 await click('[data-slot="1"]')
 const sliced=page.waitForResponse(r=>r.url().includes('/api/slice?slot=1'))
 await click('#slice')
 await sliced
 await page.waitForSelector('#slice:enabled')
 await text('#result','Slice diagnostics')
 assert.equal(submitted('slice').length,2)
 const command=submitted('slice').at(-1)
 assert.equal(command.headers['x-digest'],createHash('sha256').update(stl).digest('hex'))
 assert.deepEqual(JSON.parse(command.headers['x-profile']),j.spool)
 await click('[data-layers]')
 await text('.qr66','Layer 1 / 3')
 await click('[aria-label="Next layer"]')
 await text('.qr66','Layer 2 / 3')
 await click('.qr66 [aria-pressed=false]')
 await text('.qnote','Bottom view')
 await click('.qr66 [aria-pressed=true]')
 await text('.qnote','Top view')
 await click('[aria-label="Previous layer"]')
 await text('.qr66','Layer 1 / 3')
 await click('[data-layers]')
 const download=page.waitForEvent('download')
 await click('#download')
 assert.match((await download).suggestedFilename(),/\.gcode$/)
 await click('#stage')
 await click('#no')
 assert.equal(submitted('stage').length,0)
 await click('#stage')
 await click('#yes')
 await text('#stage','Staged')
 assert.deepEqual(last('stage'),{id:j.id,hash:j.hash,reviewed:true})
 assert.equal(submitted('approval/approve-start').length,0)
 state.reject.slice='Slicer busy'
 const rejected=page.waitForResponse(r=>r.url().includes('/api/slice?')&&r.status()===400)
 await click('#slice')
 await rejected
 await page.waitForSelector('#slice:enabled')
 assert.ok(await page.isEnabled('#upload'))
 await text('#stage','Staged')
}
async function library({go,page,tab,text,click,last,submitted,state}){
 await go()
 await tab('library')
 await click('#add')
 await page.selectOption('#mat','PETG')
 await text('#limits','240')
 for(const [field,value] of Object.entries({brand:'Sample',product:'Blue',nozzle:'250',bed:'75'})){
   await page.fill('#form [name='+field+']',value)
 }
 state.reject.save='Invalid swatch'
 await page.locator('#form').evaluate(f=>f.requestSubmit())
 await text('#formError','Invalid swatch')
 delete state.reject.save
 await page.locator('#form').evaluate(f=>f.requestSubmit())
 await page.waitForSelector('#edit',{state:'hidden'})
 assert.equal(last('save').bed,75)
 assert.equal(last('save').material,'PETG')
 await click('[data-assign]')
 await click('#no')
 assert.equal(submitted('assign').length,0)
 await click('[data-assign]')
 await click('#yes')
 await page.waitForSelector('#studio:visible')
 assert.deepEqual(last('assign'),{slot:1,key:'PLA'})
}
async function history({go,page,click,text,id,j,submitted,last,state}){
 state.jobs[0].upload=j.filename
 await page.setViewportSize({width:390,height:860})
 await go('?jobs')
 await text('.job91','Printed')
 await page.fill('#search66','missing')
 await text('#jobs','No matching jobs')
 await page.fill('#search66','')
 await click('.job91 summary')
 await text('.body91','Possible lift')
 await page.waitForSelector('.body91 .camera91:visible')
 assert.ok(await page.isDisabled('[data-print]'))
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
 await click('[data-play]')
 await page.waitForFunction(()=>Number(document.querySelector('.job91 input').value)<1000)
 await click('[data-play]')
 await page.locator('.job91 input').evaluate(el=>{el.value=10000;el.dispatchEvent(new Event('input'))})
 await text('.job91 output','100%')
 await click('[data-restage]')
 await click('#yes')
 await page.waitForSelector('[data-print]:enabled')
 assert.equal(last('jobs91/'+id+'/restage').hash,j.hash)
 assert.equal(submitted('approval/approve-start').length,0)
 await text('#jobs','Restaged')
 await page.setViewportSize({width:1360,height:900})
 await click('details[open] [data-delete]')
 assert.equal(await page.isChecked('#details input'),false)
 assert.ok(await page.isDisabled('#details input'))
 const deleted=page.waitForResponse(r=>r.url().endsWith('/delete'))
 await click('#yes')
 await deleted
 await text('#jobs','Printed')
 await text('#count66','1 of 1')
 const removal=last('jobs91/'+'b'.repeat(32)+'/delete')
 assert.ok(removal.confirmed&&removal.removeLocal)
 assert.equal(removal.printer,undefined)
 await click('.job91 summary')
 await click('[data-delete]')
 await page.waitForSelector('#details input:enabled')
 await text('#details',j.filename)
 assert.equal(await page.isChecked('#details input'),false)
 await page.check('#details input')
 await click('#no')
 assert.equal(submitted('jobs91/'+id+'/delete').length,0)
 await click('[data-delete]')
 await page.waitForSelector('#details input:enabled')
 assert.equal(await page.isChecked('#details input'),false)
 await click('#no')
 await click('[data-view]')
 await page.waitForSelector('#studio:visible')
 await text('#source','Saved slice')
}
async function rawLayers({state,go,page,text,click,stl}){
 state.latest={raw:'r12',name:'print.gcode',stageAt:1700000000}
 await goRaw(page)
 await page.waitForSelector('#slice:enabled')
 await text('#source','Sample model')
 assert.ok(await page.isVisible('[data-slot]'))
 assert.ok(await page.isEnabled('#slice'))
 await click('#latest66')
 await text('#result','Retained G-code')
 await text('#toolmodel66','3D toolpath')
 await click('#toolmodel66 button')
 await text('#rawLayers66','Layer 1 / 3')
 await click('#backToSlice')
 await text('#source','Sample model')
 assert.ok(await page.isVisible('#slice'))
 assert.equal(await page.locator('[data-slot]').count(),4)
 await click('#latest66')
 await text('#result','Retained G-code')
 await page.setInputFiles('#file',{name:'new.stl',mimeType:'model/stl',buffer:stl})
 await text('#name','new.stl')
 assert.ok(await page.isHidden('#toolmodel66'))
 async function goRaw(p){await p.goto('https://studio.test/#'+'1'.repeat(64))}
}
async function colors({go,page,text,click,last,submitted,multi,state}){
 await go()
 const file={name:'two.3mf',mimeType:'model/3mf',buffer:Buffer.from('multipart fixture')}
 await page.setInputFiles('#file',file)
 await page.waitForSelector('#picker88[open]')
 await page.selectOption('#colors88 select:last-of-type >> nth=1','1')
 await click('#picker88 [value=slice]')
 await page.waitForSelector('#slice:enabled')
 assert.equal(submitted('multi88/import').length,1)
 await page.setInputFiles('#file',file)
 await click('#picker88 [value=slice]')
 await text('#result','Multicolor review')
 assert.equal(submitted('multi88/import').at(-1).query.get('slots'),'[1,2]')
 await click('[data-layers]')
 await text('.qr66','T1 · Slot 2')
 await click('#slice')
 await click('#picker88 [value=slice]')
 await page.waitForSelector('#slice:enabled')
 assert.deepEqual(last('multi88/reslice').slots,[1,2])
 const fileEvent=page.waitForEvent('download')
 await click('#project88')
 assert.match((await fileEvent).suggestedFilename(),/\.3mf$/)
}
async function confirmInspection(page,click){
 assert.ok(await page.isDisabled('#acceptApproval'))
 await page.check('#plateOk')
 await page.check('#spoolOk')
 assert.ok(await page.isDisabled('#acceptApproval'))
 await page.check('#personOk')
 await click('#acceptApproval')
}
async function approval({go,page,click,text,last,id,j,filename,routes,submitted}){
 await go('?approve')
 await text('#feedback84','View layers')
 assert.ok(await page.isDisabled('#push84'))
 await click('#view84')
 await text('#layers84','Layer 1')
 await page.check('#ok84')
 await click('#push84')
 await text('#approvalMessage','Upload verified')
 assert.equal(last('staged/'+id+'/upload').confirmed,true)
 assert.equal(submitted('approval/approve-start').length,0)
 await click('#checkApproval')
 await text('#approvalSummary',j.hash)
 await confirmInspection(page,click)
 await text('#approvalInfo','Start accepted')
 assert.deepEqual(last('approval/approve-start'),{filename,action:'start',token:'review',sha256:j.hash,inspected:true,supervising:true,startNow:true})
 assert.ok(await page.isHidden('#approvalDialog'))
}
async function badReceipt({go,page,text,click,routes,id,submitted}){
 routes['staged/'+id+'/upload'].sha256='f'.repeat(64)
 await go('?approve')
 await click('#view84')
 await page.check('#ok84')
 await click('#push84')
 await text('#feedback84','could not be verified')
 assert.ok(await page.isDisabled('#push84'))
 assert.equal(submitted('approval/review').length,0)
 assert.equal(submitted('approval/approve-start').length,0)
 await click('#closeApproval')
}
async function paused({go,page,click,text,printing,last,submitted,monitor}){
 printing('paused')
 monitor.pauseInfo={reason:'Filament tangle'}
 await go('?monitor')
 await text('#reason82','tangle')
 await click('#jobActions69 .primary')
 await text('#acceptApproval','Approve one resume')
 await confirmInspection(page,click)
 await text('#approvalInfo','Still paused')
 assert.equal(last('approval/approve').action,'resume')
 assert.equal(last('approval/approve').startNow,false)
 assert.equal(submitted('approval/approve-start').length,0)
}
async function monitorControls({go,page,click,text,printing,monitor,show,submitted,last,state,vision}){
 await go('?monitor')
 await click('#checkPlate64')
 await text('#plateResult64','Inspect')
 await page.waitForSelector('#mimg:visible')
 printing('printing')
 await click('#mrefresh')
 await text('#mood82','Problem')
 await click('#jobActions69 .cancel-operation')
 await click('#no')
 assert.equal(submitted('print-control').length,0)
 await click('#jobActions69 button:first-child')
 await click('#yes')
 await text('#jobResult69','Control accepted')
 assert.deepEqual(last('print-control'),{action:'pause',controlId:monitor.controlId,mode:'printing',confirmed:true})
 await show('History')
 await click('.run65')
 await text('#runBody65','Model and settings')
 await click('#close65')
 await show('Live')
 monitor.stale=true
 await click('#mrefresh')
 await text('#mstatus','no fresh readings')
 assert.equal(await page.locator('#jobActions69 button').count(),0)
 state.reject.monitor='Lost connection'
 await click('#mrefresh')
 await text('#mstatus','Disconnected')
}
async function detection({go,page,click,text,last,show,printing,vision}){
 printing('printing')
 vision.incident.box=[.1,.1,.5,.6]
 await go('?monitor')
 await click('#miss87')
 await page.waitForSelector('#save87:enabled')
 await click('#save87')
 await page.waitForSelector('#review87',{state:'hidden'})
 assert.equal(last('detection-feedback').kind,'strand')
 await click('#false87')
 await page.waitForSelector('#save87:enabled')
 await click('#save87')
 await page.waitForSelector('#review87',{state:'hidden'})
 assert.equal(last('detection-feedback').kind,'false')
 await click('#vproof')
 await text('#vproof','Hide detection')
 await click('#vproof')
 await page.waitForSelector('#vphoto',{state:'hidden'})
 await show('Detection')
 await click('#training70 summary')
 await text('#learning70','1 saved checks')
 await click('[data-tag=lift]')
 await text('#reply70','Saved')
 assert.equal(last('learning/10').label,'lift')
 await click('#preferences summary')
 await click('#openSettings')
 await click('#vpolicy')
 await click('#no')
 await click('#vpolicy')
 const change=page.waitForResponse(r=>r.url().endsWith('/channels/automatic'))
 await click('#yes')
 await change
 await page.waitForSelector('#confirm',{state:'hidden'})
 assert.equal(last('channels/automatic').confirm,true)
}
async function referenceChange({go,page,text,click,picture,state,last}){
 state.rows=[]
 state.review={inspection74:{image:picture.toString('base64'),digest:'a'.repeat(64)}}
 await go('?approve')
 await click('#checkApproval')
 await text('#approvalMessage','Lower camera view changed')
 assert.equal(await page.locator('img#platePreview').count(),1)
 assert.equal(await page.locator('#platePreview').count(),1)
 for(const id of ['plateOk','spoolOk','personOk'])await page.check('#'+id)
 assert.ok(await page.isDisabled('#acceptApproval'))
 await page.check('#replace74')
 await click('#acceptApproval')
 await text('#approvalInfo','Start accepted')
 const start=last('approval/approve-start')
 assert.equal(start.replaceReference,true)
 assert.equal(start.imageDigest,state.review.inspection74.digest)
}

async function toolMapping({go,page,text,click,j,multi,state,submitted,last}){
 const observed=['slot1','slot0']
 state.rows=[{...j,multi,canMap:true,observed,blocked:'Wrong tool mapping'}]
 await go('?approve')
 await text('#mapText89','T0 → slot 2')
 page.once('dialog',dialog=>dialog.dismiss())
 await click('#apply89')
 assert.equal(submitted('staged/'+j.id+'/map-tools').length,0)
 page.once('dialog',dialog=>dialog.accept())
 const updated=page.waitForResponse(r=>r.url().endsWith('/map-tools'))
 await click('#apply89')
 await updated
 assert.deepEqual(last('staged/'+j.id+'/map-tools'),{confirmMapping:true,observed,hash:j.hash})
 assert.equal(submitted('staged/'+j.id+'/upload').length,0)
}

async function requestBoundaries({page,go,click,text,j,submitted,state,gets}){
 await go()
 state.latest={...j,raw:'../monitor',stageAt:j.at}
 await click('#latest66')
 await text('#body77','Invalid retained toolpath')
 assert.equal(gets.filter(x=>x.startsWith('toolpath66')).length,0)
 await click('#ack77')
 state.latest={...j,id:'../box',stageAt:j.at}
 await click('#latest66')
 await text('#body77','Invalid saved job')
 assert.equal(gets.filter(x=>x.startsWith('file/')).length,0)
 await click('#ack77')
 state.csrf=null
 await click('#slice')
 await text('#body77','Missing request token')
 assert.equal(submitted('slice').length,0)
 assert.ok(await page.isEnabled('#slice'))
 state.csrf='fresh token'
 await click('#slice')
 await text('#result','Slice review')
 assert.equal(submitted('slice')[0].headers['x-csrftoken'],state.csrf)
}

async function historyLink({go,page,click,text,past}){
 past.printed=past.id
 past.unavailable=true
 await go('?run='+past.id+'&end='+past.at)
 await text('#runBody65','Model and settings')
 await click('#runBody65 button')
 await page.waitForSelector('#history:visible')
 await page.waitForFunction(()=>document.getElementById('filter66').value==='past')
 assert.equal(await page.inputValue('#search66'),past.id)
}

async function workspaceReconnect({page,go,text}){
 let attempts=0
 await page.route('**/api/box',route=>{
   attempts++
   return attempts===1?route.abort('failed'):route.fallback()
 })
 await go()
 await text('#name','Twist cup')
 assert.equal(attempts,2)
 assert.equal(await page.textContent('#badge78'),'0')
}

async function workspaceNavigation({page}){
 await page.clock.install()
 let attempts=0
 await page.route('**/api/box',async route=>{
   attempts++
   await page.evaluate(()=>window.dispatchEvent(new Event('pagehide')))
   await route.abort('failed')
 })
 const failed=page.waitForEvent('requestfailed',r=>r.url().endsWith('/api/box'))
 await page.goto('https://studio.test/#'+'1'.repeat(64))
 await failed
 await page.evaluate(()=>window.dispatchEvent(new Event('pagehide')))
 await page.clock.runFor(800)
 assert.equal(attempts,1)
 assert.equal(await page.textContent('#badge78'),'0')
}

async function workspaceOffline({page,text}){
 let attempts=0
 await page.route('**/api/box',route=>{
   attempts++
   return route.abort('failed')
 })
 await page.goto('https://studio.test/#'+'1'.repeat(64))
 await text('#body77','Cannot load printer profiles')
 assert.equal(attempts,2)
 assert.equal(await page.textContent('#badge78'),'1')
}

async function browserDiagnostics({page,go,text}){
 await page.addInitScript(()=>{
   const reg={
     update:async()=>{throw new TypeError('Worker update unavailable')},
     getNotifications:async()=>[],
     pushManager:{getSubscription:async()=>({})}
   }
   Object.defineProperty(window,'Notification',{value:{permission:'granted'}})
   Object.defineProperty(navigator,'serviceWorker',{value:{getRegistration:async()=>reg}})
 })
 await go()
 await page.waitForFunction(()=>document.getElementById('deliverycheck').textContent.length>0)
 assert.equal(await page.textContent('#badge78'),'0')
 await text('#deliverycheck','Permission granted')
 await text('#deliverycheck','update unavailable')
 await go()
 await text('#deliverycheck','update unavailable')
 assert.equal(await page.textContent('#badge78'),'0')
}

async function partialBrowserChecks({page,go,text}){
 await page.addInitScript(()=>{
   const reg={
     update:async()=>{},
     pushManager:{getSubscription:async()=>({})}
   }
   Object.defineProperty(window,'Notification',{value:{permission:'granted'}})
   Object.defineProperty(window,'caches',{value:{match:async()=>{throw new TypeError('No storage')}}})
   Object.defineProperty(navigator,'serviceWorker',{value:{getRegistration:async()=>reg}})
   const queue=['browser-checks','notice:jobs:Job deleted.','printer'].map(id=>({id,at:1,text:id,level:1,action:'settings'}))
   localStorage.setItem('slice-studio.notifications.77',JSON.stringify({queue,live:{},finished:[],first:true}))
 })
 await go()
 await text('#deliverycheck','Notification count unavailable')
 await text('#deliverycheck','Last push receipt unavailable')
 assert.equal(await page.textContent('#badge78'),'1')
 await text('#body77','printer')
}

async function notifications({page,go,click,last,text}){
 // Stub only the browser's permission and subscription boundary. No real subscription is created.
 await page.addInitScript(()=>{
   let active=null
   const reg={
     update:async()=>{},getNotifications:async()=>[],
     showNotification:async()=>{},
     pushManager:{
       getSubscription:async()=>active,
       subscribe:async()=>{active={toJSON:()=>({endpoint:'https://notify.test/id'}),unsubscribe:async()=>{active=null}};return active}
     }
   }
   Object.defineProperty(window,'Notification',{value:{permission:'granted',requestPermission:async()=>'granted'}})
   Object.defineProperty(navigator,'serviceWorker',{value:{register:async()=>reg,getRegistration:async()=>reg,ready:Promise.resolve(reg)}})
 })
 await go()
 await click('#preferences summary')
 await click('#openSettings')
 await text('#emailstate','Email')
 await page.setViewportSize({width:390,height:800})
 assert.ok(await page.locator('#viewSettings .auto').evaluate(el=>el.scrollWidth<=el.clientWidth))
 assert.doesNotMatch(await page.innerText('#lastdelivery'),/undefined/)
 await click('#mauto')
 assert.ok(await page.isChecked('#mauto'))
 await click('#closeSettings')
 assert.ok(await page.isVisible('#studio'))
 await click('#preferences summary')
 await click('#openSettings')
 assert.ok(await page.isChecked('#mauto'))
 await click('#enablepush')
 await text('#pushresult','Subscription saved')
 assert.equal(last('channels/subscribe').endpoint,'https://notify.test/id')
 await text('#enablepush','Unsubscribe')
 await click('#enablepush')
 await text('#pushresult','Unsubscribed')
 assert.deepEqual(last('channels/unsubscribe'),last('channels/subscribe'))
}

async function alerts({page,go,monitor,text,click,at,printing,vision,picture,state}){
 monitor.alerts={hot:{level:'error',text:'Nozzle temperature'}}
 monitor.checked=at
 await go('?monitor')
 await text('#body77','Nozzle temperature')
 await click('#action77')
 assert.equal(await page.getAttribute('#fold77','aria-expanded'),'false')
 await click('#fold77')
 await click('#ack77')
 await text('#badge78','0')
 monitor.alerts={}
 monitor.history.unshift({id:'a3',name:'Old.gcode',at:at+1,status:'completed'})
 monitor.events=[{at:at+2,level:'warning',text:'Feed path'}]
 await click('#mrefresh')
 await text('#body77','Feed path')
 await text('#badge78','2')
 await click('#ack77')
 await text('#body77','Print completed')
 await click('#ack77')
 state.gcode='; thumbnail begin 272x272 100\n; '+picture.toString('base64')+'\n; thumbnail end'
 printing('printing')
 Object.assign(vision,{status:'Monitoring',streak:0,score:.02})
 await click('#mrefresh')
 await text('#mood82','Stable')
 await page.waitForSelector('.plate67 img')
 monitor.jobSize=123
 monitor.tracking={job:'a'.repeat(32),slot:1}
 vision.streak=1
 await click('#mrefresh')
 await text('#mood82','Watching')
 await page.waitForSelector('.plate67 img')
}
async function setupGuide({go,page,click,text,posts}){
 await go()
 const menu=page.locator('#preferences summary')
 await menu.press('Enter')
 assert.deepEqual(await page.locator('#preferences button').allTextContents(),['Setup Wizard','Settings'])
 await page.keyboard.press('Escape')
 assert.equal(await page.isVisible('#openGuide'),false)
 await menu.click()
 await click('.brand')
 assert.equal(await page.isVisible('#openSettings'),false)
 const next=async()=>{
  await click('#guideNext')
  await page.waitForSelector('#guideNext:enabled',{state:'attached'})
 }
 const visible=()=>page.locator('#setupGuide').innerText()
 await click('#preferences summary')
 await click('#openGuide')
 await text('#guidePosition','Step 1 of 3')
 assert.ok(await page.isDisabled('#guideBack'))
 await next()
 await next()
 assert.match(await visible(),/bash studio hub demo/)
 await next()
 await page.waitForSelector('#setupGuide',{state:'hidden'})
 assert.equal(await page.isVisible('#setupGuide'),false)
 await page.setViewportSize({width:390,height:800})
 await click('#preferences summary')
 await click('#openGuide')
 await click('[value="lan"]')
 await click('[value="source"]')
 await text('#guidePosition','Step 1 of 6')
 await next()
 await next()
 assert.match(await visible(),/MOONRAKER_URL/)
 await next()
 assert.match(await visible(),/bash studio build/)
 await page.keyboard.press('Escape')
 await click('#preferences summary')
 await click('#openGuide')
 await text('#guideHeading','Prepare the connector')
 await next()
 assert.match(await visible(),/--verified-empty/)
 await next()
 assert.match(await visible(),/STUDIO_VISION=0/)
 await click('#guideBack')
 await click('#guideReset')
 await click('[value="vision"]')
 await text('#guidePosition','Step 1 of 7')
 for(let step=1;step<=5;step++)await next()
 assert.match(await visible(),/bash studio hub vision/)
 assert.match(await visible(),/STUDIO_VISION=1/)
 assert.ok(await page.locator('#setupGuide').evaluate(el=>el.scrollWidth<=el.clientWidth))
 await next()
 assert.match(await visible(),/bash studio hub up/)
 await click('#guideClose')
 assert.deepEqual(posts.filter(p=>p.key!=='setup'),[])
}
async function settingsPage({page,go,click,text,state,last,posts}){
 await go()
 await text('#healthLabel','Partial')
 await click('#healthButton')
 await text('#serviceList','Running')
 state.health.evidence={detector:{age:48}}
 state.health.detector='Stale'
 await click('#checkServices')
 await text('#serviceList','Last report 48s ago')
 await text('#healthLabel','Check')
 state.health.detector='Idle'
 await click('#checkServices')
 await text('#serviceList','Idle')
 await text('#serviceList','Unverified')
 await text('#baseline','Alerts only')
 assert.deepEqual(posts,[])
 const devices=page.locator('.settingsPanels [data-printer-settings]')
 await devices.getByText('Test printer and camera').click()
 await devices.getByLabel('Printer name').fill('Printer A')
 await devices.getByLabel('Enable this printer').check()
 await devices.getByLabel('I verified the printer and camera in person').check()
 await devices.getByText('Add printer').click()
 await text('.settingsPanels [data-printer-settings]','Printer enabled.')
 assert.equal(last('fleet').label,'Printer A')
 await click('#viewSettings [data-hardware] button')
 await text('#viewSettings [data-hardware] p','Hardware saved')
 assert.deepEqual(last('hardware'),{profile:'plus4',revision:1,digest:'a'})
 await page.fill('#printerLabel','My studio')
 await page.check('#mauto')
 await page.selectOption('#cadence','30')
 await click('#savePreferences')
 await text('#preferenceResult','Preferences saved')
 assert.deepEqual(last('preferences'),{revision:1,label:'My studio',refresh:30})
 await page.reload()
 await click('#preferences summary')
 await click('#openSettings')
 await page.waitForSelector('#savePreferences:enabled')
 assert.equal(await page.inputValue('#printerLabel'),'My studio')
 assert.equal(await page.inputValue('#cadence'),'30')
 state.reject.preferences='Preferences changed elsewhere.'
 await click('#savePreferences')
 await text('#preferenceResult','changed elsewhere')
 delete state.reject.preferences
 await click('#reloadPreferences')
 await page.waitForSelector('#savePreferences:enabled')
 state.reject.health='Offline'
 await click('#checkServices')
 await text('#serviceList','Unknown')
 await text('#healthLabel','Check')
 delete state.reject.health
 state.health={mode:'Demo'}
 await click('#checkServices')
 await text('#healthLabel','Demo')
 await click('#closeSettings')
 assert.ok(await page.isVisible('#studio'))
}
async function resumeSetup({go,page,state,click,text,posts}){
 state.setup.state='new'
 await go()
 await click('#resumeGuide')
 await click('[value="lan"]')
 await click('[value="source"]')
 await click('#guideNext')
 await text('#guideHeading','Check the host')
 await page.reload()
 await text('#resumeGuide','Resume setup')
 await click('#resumeGuide')
 await text('#guidePosition','Step 2 of 6')
 await click('#guideBack')
 await text('#guideHeading','Choose your installation')
 assert.ok(await page.isChecked('[value="source"]'))
 await click('#guideClose')
 await click('#skipGuide')
 await page.waitForSelector('#setupPrompt',{state:'hidden'})
 await page.reload()
 await page.waitForSelector('#slice:enabled',{state:'attached'})
 assert.equal(await page.isVisible('#setupPrompt'),false)
 await click('#preferences summary')
 await click('#openGuide')
 state.reject.setup='Changed in another session'
 await click('#guideNext')
 await text('#guideMessage','Changed in another session')
 assert.ok(posts.every(p=>p.key==='setup'))
}
const pairFrame=async(page,reverse=false)=>page.evaluate(flip=>{
  const canvas=document.createElement('canvas')
  canvas.width=640
  canvas.height=480
  const ctx=canvas.getContext('2d')
  ctx.fillStyle='white'
  ctx.fillRect(flip?320:0,0,320,480)
  return canvas.toDataURL('image/jpeg').split(',')[1]
 },reverse)
async function calibration({go,page,state,click,text,posts}){
 state.setup={revision:1,target:'lan',images:'source',state:'active',step:4}
 await go()
 await click('#resumeGuide')
 await page.setViewportSize({width:390,height:800})
 state.snapshot=await pairFrame(page)
 const first=state.snapshot
 const second=await pairFrame(page,true)
 const file=buffer=>({name:'plate.jpg',mimeType:'image/jpeg',buffer:Buffer.from(buffer,'base64')})
 await page.fill('#expectedPrinter','Other')
 await click('#verifyPrinter')
 await text('#printerMatch','Wrong printer')
 assert.ok(await page.isDisabled('#emptyCapture'))
 await page.fill('#expectedPrinter','Plus4')
 await click('#verifyPrinter')
 await text('#printerMatch','Hostname matched')
 await click('#emptyCapture')
 await text('#frameMessage','Frame checked')
 await click('#alternateCapture')
 await text('#frameMessage','unchanged')
 assert.ok(await page.isDisabled('#emptyVerified'))
 state.snapshot=second
 await click('#alternateCapture')
 await text('#frameMessage','Two views checked')
 assert.ok(await page.isDisabled('#downloadPair'))
 await page.check('#emptyVerified')
 const downloaded=page.waitForEvent('download')
 await click('#downloadPair')
 const pair=await downloaded
 assert.equal(pair.suggestedFilename(),'slice-calibration.json')
 const stream=await pair.createReadStream()
 let payload=''
 for await(const chunk of stream)payload+=chunk
 assert.deepEqual(JSON.parse(payload),{confirmed:true,empty:first,alternate:second})
 await page.fill('#expectedPrinter','Other')
 assert.ok(await page.isDisabled('#downloadPair'))
 await page.setInputFiles('#emptyFile',file('AAAA'))
 await text('#frameMessage','JPEG')
 await page.setInputFiles('#emptyFile',file(first))
 await text('#frameMessage','Frame checked')
 await page.setInputFiles('#alternateFile',file(second))
 await text('#frameMessage','Two views checked')
 assert.ok(await page.locator('#setupGuide').evaluate(el=>el.scrollWidth<=el.clientWidth))
 await click('#guideClose')
 await click('#preferences summary')
 await click('#openGuide')
 assert.ok(await page.isDisabled('#emptyVerified'))
 assert.ok(posts.every(p=>p.key==='setup/check'))
}
async function initialReferences({go,page,state,click,text,last}) {
 state.setup={revision:1,target:'lan',images:'source',state:'active',step:4}
 state.direct=true
 await go()
 await click('#resumeGuide')
 await page.fill('#expectedPrinter','Plus4')
 const capture=async()=>{
   await click('#verifyPrinter')
   await text('#printerMatch','Hostname matched')
   assert.ok(await page.isHidden('#manualPair'))
   assert.ok(await page.isHidden('#downloadPair'))
   for(const key of ['empty','alternate']){
    state.snapshot=await pairFrame(page,key==='alternate')
    await click('#'+key+'Capture')
    await text('#frameMessage',key==='empty'?'Frame checked':'Two views checked')
   }
   assert.ok(await page.isDisabled('#installPair'))
   await page.check('#emptyVerified')
 }
 await capture()
 state.reject['setup/calibrate']='Printer busy'
 await click('#installPair')
 await text('#frameMessage','Printer busy')
 assert.ok(await page.isDisabled('#installPair'))
 delete state.reject['setup/calibrate']
 await capture()
 await click('#installPair')
 await text('#frameMessage','First references installed')
 const data=last('setup/calibrate')
 assert.equal(data.confirmed,true)
 assert.equal(data.expected,'Plus4')
 assert.equal(data.empty.proof,'captured')
 assert.ok(await page.isDisabled('#installPair'))
}
async function components({page,go,click,text,state,last,posts}){
 await go()
 await click('#healthButton')
 await text('#visionStatus','Ready to install')
 await text('#advisorStatus','Install Detect Agent first')
 assert.equal(await page.isVisible('#advisorInstall'),false)
 await click('#visionInstall')
 await click('#no')
 assert.deepEqual(posts,[])
 state.components.vision='blocked'
 await click('#refreshComponents')
 await text('#visionStatus','Printer busy')
 await text('#visionInstall','Retry')
 for(const component of ['vision','advisor']){
   await click('#'+component+'Install')
   await click('#yes')
   await text('#'+component+'Status','Installed')
   assert.deepEqual(last('components'),{component,confirm:true})
 }
 state.reject.components='Manager unavailable'
 await click('#refreshComponents')
 await text('#componentResult','Manager unavailable')
}

async function fleetOverview({page,go,tab,click,text,routes,state}) {
 const a={id:'a',label:'Bench A',mode:'printing',job:'111111111111',name:'<em>test</em>.gcode',progress:23.8,detector:'Reporting',age:3,alerts:1}
 const b={id:'b',label:'Bench B',mode:'offline',age:1,alerts:0,detector:'Unknown'}
 routes['fleet/status']={current:'a',printers:[a,b]}
 await go()
 await tab('monitor')
 await text('#fleetCards [data-current=true]',a.name)
 assert.equal(await page.locator('#fleetCards em').count(),0)
 assert.equal(await page.locator('#fleetCards progress').getAttribute('value'),'23.8')
 await text('#fleetGuide','1 of 2')
 await text('#fleetHealth','1 of 2')
 await text('#fleetCards','offline')
 Object.assign(a,{mode:'paused',job:''})
 b.mode='unavailable'
 await click('#mrefresh')
 await text('#fleetCards','Waiting for verified job')
 await text('#fleetCards','No fresh data')
 Object.assign(a,{job:'222222222222',progress:null})
 b.mode='disabled'
 await click('#mrefresh')
 await text('#fleetCards','Job 222222222222')
 assert.equal(await page.locator('#fleetCards progress').count(),0)
 state.reject['fleet/status']='offline'
 await click('#mrefresh')
 await text('#fleetCards','overview unavailable')
 assert.equal(await page.locator('#fleetCards article').count(),0)
}

function prepareCore(state, picture) {
 state.core=true
 state.direct=true
 state.setup.state='new'
 state.snapshot=picture.toString('base64')
 state.health.ready=true
 state.health.advisor='Disabled'
}

async function coreGuide({go,page,state,click,text,last,picture,submitted}) {
 prepareCore(state,picture)
 await go()
 const next=()=>click('#guideNext')
 await text('#guideHeading','Confirm printer')
 await text('#guidePosition','Step 1 of 3')
 await text('#coreIdentity','Alpha')
 await text('#coreCameraStatus','Verify')
 await next()
 await text('#guideMessage','Confirm')
 assert.equal(submitted('fleet').length,0)
 await page.check('#coreMatch')
 await next()
 await text('#guideHeading','Check materials and camera')
 assert.equal(last('fleet').enabled,true)
 await text('#coreSpools','PLA 1')
 await text('#coreCalibration','verified')
 assert.ok(await page.isHidden('#frameReview'))
 assert.equal(await page.locator('#setupGuide pre:visible').count(),0)
 await page.check('#coreMaterials')
 await next()
 await text('#guidePosition','Step 3 of 3')
 await text('#coreResult','ready')
 await click('#coreOptions summary')
 await text('#visionStatus','Ready to install')
 await click('#visionInstall')
 await click('#yes')
 await text('#visionStatus','Installed')
 state.health.detector='Stale'
 state.health.ready=false
 await click('#coreRetry')
 await text('#coreChecks','Stale')
 await next()
 await text('#guideMessage','Check')
 state.health.ready=true
 state.health.detector='Idle'
 await next()
 await page.locator('#setupGuide').waitFor({state:'hidden'})
 assert.equal(last('setup').state,'finished')
 assert.equal(submitted('setup/calibrate').length,0)
 await page.reload()
 await text('#coreSettings','Ready')
 assert.ok(await page.isHidden('#setupGuide'))
 await click('#healthButton')
 await click('#settingsGuide')
 await text('#guideHeading','Confirm printer')
 await click('#guideClose')
 assert.equal(submitted('fleet').length,1)
}

async function coreResume({go,page,state,click,text,submitted,picture}) {
 prepareCore(state,picture)
 state.setup={revision:1,target:'vision',images:'source',step:6,state:'active'}
 state.registered={id:'a'.repeat(32),label:'Alpha',hostname:'Plus4',origin:'https://studio.test',revision:1,version:2,enabled:true}
 state.health.connector='Waiting for calibration'
 state.health.ready=false
 await page.setViewportSize({width:390,height:800})
 await go()
 await click('#resumeGuide')
 await text('#guidePosition','Step 2 of 3')
 await text('#printerMatch','Hostname matched')
 assert.equal(await page.inputValue('#expectedPrinter'),'Plus4')
 assert.equal(await page.locator('#setupGuide pre:visible').count(),0)
 assert.ok(await page.locator('#setupGuide').evaluate(el=>el.scrollWidth<=el.clientWidth))
 await page.check('#coreMaterials')
 await click('#guideNext')
 await text('#guideMessage','calibration')
 for(const key of ['empty','alternate']){
  state.snapshot=await pairFrame(page,key==='alternate')
  await click('#'+key+'Capture')
  await text('#frameMessage',key==='empty'?'Frame checked':'Two views checked')
 }
 await page.check('#emptyVerified')
 await click('#installPair')
 await text('#frameMessage','First references installed')
 state.health.connector='Running'
 state.health.ready=true
 await click('#guideNext')
 await text('#coreResult','ready')
 assert.equal(submitted('fleet').length,0)
 assert.equal(submitted('setup/calibrate').length,1)
 state.registered.version++
 await click('#guideNext')
 await text('#guideMessage','changed')
 assert.ok(await page.isVisible('#setupGuide'))
 await page.keyboard.press('Escape')
 await click('#healthButton')
 state.health.slicer='Unknown'
 await click('#checkServices')
 await text('#coreSettings','administrator')
 await click('#coreRepair')
 await text('#guideHeading','Check readiness')
 assert.equal(submitted('components').length,0)
}

async function coreRepair({go,page,state,text,click,picture,submitted,box}){
 prepareCore(state,picture)
 state.setup.state='active'
 state.setup.step=4
 state.setup.target='lan'
 state.registered={id:'a'.repeat(32),label:'Alpha',hostname:'Plus4',origin:'https://studio.test',revision:1,version:1,enabled:true}
 state.components.vision='interrupted'
 await go()
 await click('#resumeGuide')
 await text('#coreCalibration','verified')
 await page.check('#coreMaterials')
 box.slots[0].product='Different spool'
 await click('#guideNext')
 await text('#guideMessage','changed')
 await click('#coreReload')
 await text('#coreSpools','Different spool')
 await page.check('#coreMaterials')
 await click('#guideNext')
 await text('#coreResult','ready')
 await click('#coreOptions summary')
 await text('#visionStatus','interrupted')
 await text('#visionInstall','Retry')
 await click('#coreFix')
 await text('#coreSettings','Ready')
 await page.waitForSelector('#viewSettings:visible')
 await click('#settingsGuide')
 await text('#guideHeading','Check materials and camera')
 await text('#coreCalibration','verified')
 assert.ok(!await page.isChecked('#coreMaterials'))
 await page.check('#coreMaterials')
 await click('#guideNext')
 await text('#coreResult','ready')
 state.reject['setup/check']='Offline'
 await click('#guideNext')
 await text('#guideMessage','retry')
 assert.notEqual(state.setup.state,'finished')
 delete state.reject['setup/check']
 await click('#guideNext')
 await page.locator('#setupGuide').waitFor({state:'hidden'})
 assert.equal(state.setup.state,'finished')
 assert.equal(submitted('components').length,0)
}

async function coreUnavailable({go,page,state,text,click,picture,submitted}){
 prepareCore(state,picture)
 state.health={mode:'Demo',ready:true}
 await go()
 await text('#coreCameraStatus','Retry')
 assert.ok(await page.isDisabled('#coreMatch'))
 await click('#guideClose')
 state.reject.fleet='Disconnected'
 await page.reload()
 await click('#preferences summary')
 await click('#openGuide')
 await text('#guideHeading','Setup unavailable')
 assert.equal(await page.locator('#setupGuide pre:visible').count(),0)
 assert.ok(await page.isHidden('#guideNext'))
 assert.equal(submitted('setup').length,0)
}

async function coreOffline({go,page,state,text,click,picture,submitted}){
 prepareCore(state,picture)
 state.reject['setup/check']='Unavailable'
 await go()
 await text('#coreCameraStatus','Retry')
 assert.ok(await page.isDisabled('#coreMatch'))
 delete state.reject['setup/check']
 await click('#coreTest')
 await text('#coreCameraStatus','Verify')
 await page.check('#coreMatch')
 state.reject.fleet='Disconnected'
 await click('#guideNext')
 await text('#guideMessage','retry')
 assert.equal(submitted('fleet').length,0)
 delete state.reject.fleet
 await click('#guideClose')
 await click('#skipGuide')
 await page.locator('#setupPrompt').waitFor({state:'hidden'})
 assert.equal(state.setup.state,'skipped')
}

export const checks=[actionableAlerts,chatAccess,coreGuide,coreResume,coreRepair,coreUnavailable,coreOffline,initialReferences,fleetOverview,components,calibration,resumeSetup,settingsPage,setupGuide,detection,referenceChange,toolMapping,requestBoundaries,historyLink,workspaceReconnect,workspaceNavigation,workspaceOffline,browserDiagnostics,partialBrowserChecks,notifications,alerts,workspace,library,history,rawLayers,colors,approval,badReceipt,paused,monitorControls]
