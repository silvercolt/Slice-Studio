import {closeMenu,installGuide} from './setup.js'
import {componentPanel} from './components.js'
import {refreshFleet} from './fleet-overview.js'
import {installSettings} from './settings.js'
import {createMonitorCard,legacy67,title67} from './monitor-card.js'
import {setup} from './viewer.js?v=88'
import {installAlerts} from './center79.js'
const $=id=>document.getElementById(id)
if(location.protocol==='https:')document.querySelector('footer').firstChild.textContent='Slice Studio  /  v1.6.0'
const candidate=location.hash.slice(1)||sessionStorage.getItem('session')||''
const key=/^[0-9a-f]{64}$/.test(candidate)?candidate:''
history.replaceState(null,'','/'+location.search)
sessionStorage.setItem('session',key)
const fmt=val=>String(val).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;")
const color=c=>/^#[a-f0-9]{6}$/i.test(c)?c:'#cccccc'
const duration=t=>t>=3600?Math.floor(t/3600)+'h '+Math.floor(t%3600/60)+'m':Math.floor(t/60)+'m '+t%60+'s'
const swatch=c=>'<svg class="swatch" aria-hidden="true" viewBox="0 0 10 10"><circle cx="5" cy="5" r="5" fill="'+color(c)+'"/></svg>'
let box,slot,model,job,view,working=false,version=0
const alerts77=installAlerts(async(action,s)=>{
 if(action==='copy'){
  if(s?.mode!=='paused'||s.stale||!s.online||Number($('approvalInfo').dataset.until)<=Date.now()||$('approvalInfo').dataset.resume!==s.name)throw Error('Check the current print state before requesting a resume.')
  await navigator.clipboard.writeText('I’m at the printer. Resume now.')
  alerts77.flash('Resume request copied. Paste it into chat when ready.',0,'monitor')
  return
 }
 if(action==='model'||action==='project')return $('file').click()
 const page={workspace:'studio',jobs:'history',slice:'history',library:'library'}[action]
 if(page){await tab(page);window.scrollTo(0,0);return}
 if(action==='settings')return showSettings()
 if($('monitor').hidden)await tab('monitor')
 view72(({history:'History',detection:'Detection'})[action]||'Live')
 if(action==='retry')await updateMonitor()
 if(['review','approval','resume'].includes(action)&&isLAN){
  if(action==='resume'&&(!s?.controlId||s.mode!=='paused'||s.stale||!s.online))throw Error('Refresh Monitor to check the paused job.')
  await openApproval66('',action==='resume'?s.controlId:null)
  return
 }
 if(['camera','snapshot'].includes(action))await snapshot()
 const id=({history:'viewHistory',detection:'viewDetection',temps:'mtemps',sensors:'msensors',camera:'mframe',snapshot:'mframe',plate:'checkPlate64'})[action]
 let target=$(id||'mstatus')
 if(id==='mtemps'||id==='msensors')target=target.parentElement
 if(!target?.getClientRects().length)target=$('mstatus')
 target.scrollIntoView({block:'center'})
})
function note(msg=''){
 if(!msg||msg==='Loading retained toolpath…')return
 const saved=/^Updated local slot|^Staged on/.test(msg)
 alerts77.flash(msg,saved?0:1,/slot/i.test(msg)?'library':/staged|job/i.test(msg)?'jobs':'workspace')
}
function reportError(err,area){
 if(err instanceof InterruptedRead)return
 const action=err?.alertArea||area
 const message=err?.message||'The dashboard could not complete this action.'
 if(typeof action==='string')alerts77.flash(message,1,action)
 else note(message)
}
const onFailure=area=>error=>reportError(error,area)
function act(fn,area){return async e=>{try{note();await fn(e)}catch(err){reportError(err,area)}}}
function modelError(name,reason,area){
 const label=String(name||'Selected file').split(/[\\/]/).pop().replace(/[\r\n]/g,' ').slice(0,96)
 return Object.assign(new Error(label+' · '+reason),{alertArea:area})
}
function previewBuffer(buf,name,area){
 if(buf.byteLength>=84){
  const count=new DataView(buf).getUint32(80,true)
  if(count>0&&84+50*count===buf.byteLength)return buf
  const header=new TextDecoder().decode(buf.slice(0,80))
  if(/^solid(?:\s|$)/.test(header.trimStart())&&!header.includes('\0')){
   const start=new Uint8Array(buf,0,80).indexOf(115)
   if(start>=0)return buf.slice(start)
  }
 }
 throw modelError(name,'The STL is incomplete or has an invalid triangle count.',area)
}
// Only accept known relative routes. Reject dot segments, backslashes, encoded
// separators and other input that a browser could normalize into a different API.
const routes=new Set([
 'fleet','components','health','hardware','preferences','setup','setup/check','box','jobs','past66','save','slice','stage','assign','print-control','vision','monitor',
 'fleet/status','setup/calibrate','chat/access',
 'detection-feedback','staged/latest','staged-review','learning','channels',
 'channels/manual','channels/automatic','channels/subscribe','channels/unsubscribe',
 'multi88/import','multi88/reslice','multi88/stage','approval/paused','approval/list',
 'approval/review','approval/approve','approval/approve-start','approval/plate'
])
function endpoint(path){
 const [route]=path.split('?',1)
 if(!routes.has(route)&&
    !/^file\/[a-f0-9]{32}\/(?:output\.gcode|input\.stl)$/.test(route)&&
    !/^staged\/[a-f0-9]{32}(?:\/(?:map-tools|upload))?$/.test(route)&&
    !/^review-job\/[a-f0-9]{32}$/.test(route)&&
    !/^jobs91\/(?:run\/[a-f0-9]{64}|(?:[a-f0-9]{32}|s?[a-f0-9]{64})\/(?:restage|delete|review-delete))$/.test(route)&&
    !/^learning\/[0-9]{1,19}(?:\/photo)?$/.test(route)&&
    !/^multi88\/[a-f0-9]{32}\/project$/.test(route)&&
    !/^run\/[a-fA-F0-9]{1,16}$/.test(route))throw Error('Unexpected dashboard route.')
 const url=new URL('/api/'+path,location.origin)
 if(url.origin!==location.origin||url.pathname!=='/api/'+route||url.hash)throw Error('Invalid dashboard request.')
 return url
}
const targetGeneration=document.querySelector('meta[name="studio-target"]')?.content
const reviewed=row=>row.reviewScope?{'X-Review':row.reviewScope}:{}
let pendingToken
async function csrfHeader(){
 if(!pendingToken){
  pendingToken=fetch('/api/csrf',{headers:{'X-Session':key},redirect:'error',cache:'no-store'})
   .then(async r=>{
    if(!r.ok)throw Error('Session unavailable. Reopen the launcher.')
    const {token}=await r.json()
    if(typeof token!=='string'||!token)throw Error('Missing request token.')
    return token
   }).finally(()=>{pendingToken=null})
 }
 return pendingToken
}
// Only retry read-only workspace loads. An interrupted write has an unknown outcome.
let leaving=false
window.addEventListener('pagehide',()=>{leaving=true})
window.addEventListener('pageshow',()=>{leaving=false})
class InterruptedRead extends Error {}

async function workspaceRead(url,options,resource){
 try{
  return await fetch(url,options)
 }catch(error){
  if(!(error instanceof TypeError))throw error
 }
 await new Promise(resolve=>setTimeout(resolve,400))
 if(leaving)throw new InterruptedRead()
 try{
  return await fetch(url,options)
 }catch(error){
  if(leaving)throw new InterruptedRead()
  throw new Error('Cannot load '+resource+'. Check your connection and refresh Slice Studio.',{cause:error})
 }
}

function workspaceResource(path){
 if(path==='box')return 'printer profiles'
 if(path==='staged/latest')return 'the latest staged file'
 if(path.startsWith('file/'))return 'the saved model'
 if(path.startsWith('staged/'))return 'staging details'
 if(path.startsWith('review-job/'))return 'the review'
 return ''
}

function dashboardRequest(path,url,request){
 const options={...request,redirect:'error'}
 const resource=request.method?'':workspaceResource(path)
 return resource?workspaceRead(url,options,resource):fetch(url,options)
}

async function api(path,body,headers={}){
 const url=endpoint(path)
 const request={headers:{'X-Session':key,...headers}}
 if(body&&box?.hardware)request.headers['X-Hardware-Revision']=String(box.hardware.revision)
 if(path==='components'||path==='hardware'||path==='health'||path==='preferences'||path==='setup')request.signal=AbortSignal.timeout(8000)
 if(path==='fleet/status')request.signal=AbortSignal.timeout(8000)
 if(path==='setup/calibrate')request.signal=AbortSignal.timeout(23000)
 if(path==='setup/check')request.signal=AbortSignal.timeout(12000)
 if(body&&targetGeneration)request.headers['X-Studio-Target']=targetGeneration
 if(body){request.headers['X-CSRFToken']=await csrfHeader();request.method='POST';if(body instanceof ArrayBuffer)request.body=body;else{request.body=JSON.stringify(body);request.headers['Content-Type']='application/json'}}
 const response=await dashboardRequest(path,url,request)
 if(!response.ok)throw Error((await response.json().catch(()=>({}))).error||'Server unavailable. Check the launcher.')
 return path.startsWith('file/')?response.arrayBuffer():response.json()
}
function confirmAction(q,d,option){
 $('question').textContent=q;$('details').textContent=d
 if(option)$('details').append(option)
 $('confirm').showModal()
 return new Promise(resolve=>{
 const done=val=>{$('confirm').close();resolve(val)}
 $('yes').onclick=()=>done(true);$('no').onclick=$('confirm').oncancel=()=>done(false)
 })
}

let seenStage88=0
function toolList88(m){
 return m.tools.map((s,i)=>'<div class="line">'+swatch(s.rgb)+'<div class="grow"><strong>T'+i+' · Slot '+s.slot+' · '+m.grams[i]+' g</strong><small>'+fmt(m.runs.filter(r=>r.tool===i).map(r=>r.name).join(', '))+'</small><small>'+fmt(s.brand+' '+s.product)+' · '+s.nozzle+' °C'+(box?.live?.[s.slot]?.match&&box.slots[s.slot-1].rgb===s.rgb?'':' · Verify spool')+'</small></div></div>').join('')
}
function hardwarePreview(j){
 const selected=box?.hardware
 const item=j?.hardware||selected
 $('hardwarePlate').textContent=item?.plate||'Check settings'
 $('hardwarePreview').textContent=item?item.nozzle+' mm nozzle · '+item.diameter+' mm filament':'Verify printer hardware'
 if(j?.hardware&&j.hardware.revision!==selected?.revision)$('hardwarePreview').textContent+=' · Hardware changed, slice again'
 $('libraryHardware').textContent=selected?'QIDI Box · '+selected.diameter+' mm · '+selected.plate:'Check printer hardware'
}
function display88(j){
 hardwarePreview(j)
 const m=j.multi
 $('slots').innerHTML=toolList88(m)
 $('boxstate').textContent='Saved tool assignments · verify mapping before printing'
 $('temps').textContent=m.tools.map(s=>s.nozzle).join(' / ')+' °C · bed '+m.tools[0].bed+' °C'
 $('height88').textContent='0.08 mm · Fine'
 $('source').textContent=j.staged?'Staged · Multicolor':'Multicolor · Saved'
 $('slice').disabled=working
}
function review88(j){
 const m=j.multi,r=$('result')
 display88(j)
 r.innerHTML='<div class="row"><h2>Multicolor review</h2><small>'+m.layers+' layers · '+m.changes+' changes</small></div><p>Verify '+m.tools.map((s,i)=>'T'+i+' → slot '+s.slot).join(' · ')+'. Review every spool and the layers before uploading. Starting the printer requires separate approval.</p><div class="actions"><button id="project88">Download sliced 3MF</button><button class="outline" id="download">Download G-code</button><button id="stage" class="outline">Stage in Workspace</button></div><details><summary>Slice log</summary><p>'+j.warnings.map(fmt).join('<br>')+'</p></details>'
 $('project88').onclick=act(async()=>{
   const res=await fetch(endpoint('multi88/'+j.id+'/project'),{headers:{'X-Session':key},redirect:'error'})
   if(!res.ok)throw Error('Project verification failed.')
   save88(await res.blob(),j.name.replace(/\.(stl|3mf)$/i,'')+'.3mf')
 })
 $('download').onclick=act(async()=>save88(new Blob([await api('file/'+j.id+'/output.gcode')]),j.name.replace(/\.(stl|3mf)$/i,'')+'.gcode'))
 $('stage').onclick=act(async()=>{
   if(working||!await confirmAction('Stage this multicolor project?','Make this the latest Workspace project on Slice Studio. No printer upload, mapping change or print.'))return
   await api('multi88/stage',{id:j.id,hash:j.hash,reviewed:true})
   await latest66(true)
 })
 restore66()
 $('slice').textContent='Reslice in color'
 $('slice').nextElementSibling.textContent='Review Box slots and create a new 0.08 mm slice. The original stays saved.'
}
function save88(blob,name){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(blob);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
}
async function select88(parts,n,defaults){
 const d=$('picker88')
 $('colors88').innerHTML=Array.from({length:n},(_,i)=>'<label class="tool-picker">T'+i+' · '+fmt(parts.filter(r=>r.tool===i).map(r=>r.name).join(', '))+'<select aria-label="T'+i+' slot">'+box.slots.map(s=>'<option value="'+s.slot+'" '+(defaults[i]===s.slot?'selected':'')+'>Slot '+s.slot+' · '+fmt(s.brand+' '+s.product+' '+s.rgb)+' · '+s.nozzle+' °C</option>').join('')+'</select></label>').join('')
 d.returnValue='';d.showModal()
 await new Promise(resolve=>d.addEventListener('close',resolve,{once:true}))
 if(d.returnValue!=='slice')return null
 const slots=[...d.querySelectorAll('select')].map(s=>+s.value)
 if(new Set(slots).size!==n)throw Error('Each tool needs a different slot.')
 return slots
}
async function run88(f){
 if(working)return
 const original=job
 working=true
 $('slice').disabled=$('upload').disabled=$('refresh').disabled=true
 try{
  let slots,buf,url
  if(f){
   if(f.size>67108864)throw Error('Select a multipart 3MF under 64 MiB.')
   buf=await f.arrayBuffer()
   url='multi88/import?name='+encodeURIComponent(f.name)
   const q=await api(url,buf,{'Content-Type':'application/octet-stream'})
   slots=await select88(q.parts,q.number,[1,2,3,4])
  }else{
   const m=original.multi
   slots=await select88(m.runs,m.tools.length,m.tools.map(s=>s.slot))
  }
  if(!slots)return
  $('slice').textContent='Slicing colors…'
  const j=f?await api(url+'&slots='+encodeURIComponent(JSON.stringify(slots)),buf,{'Content-Type':'application/octet-stream'}):await api('multi88/reslice',{id:original.id,hash:original.hash,slots})
  working=false
  await openJob66(j)
 }finally{
  working=false;$('upload').disabled=$('refresh').disabled=false
  $('slice').disabled=!model
  $('slice').textContent=job?.multi?'Reslice in color':job?'Slice again  →':'Slice model  →'
 }
}

function choose(n){
 if(job?.multi){display88(job);return}
 hardwarePreview(job)
 const fallbackHeight=box.hardware?.profile==="plus4"?"0.16 mm · Optimal":"Selected preset"
 $("height88").textContent=job?.settings?.height?job.settings.height+" mm":fallbackHeight
 slot=n
 const s=box.slots[slot-1]
 view.color(s.rgb)
 $('temps').textContent=s.nozzle+' °C / '+s.bed+' °C'
 $('slots').innerHTML=box.slots.map(s=>{
 const l=box.live?.[s.slot]
 return '<button aria-pressed="'+(s.slot===slot)+'" data-slot="'+s.slot+'" class="slot '+(s.slot===slot?'chosen':'')+'"><span>0'+s.slot+'</span>'+swatch(s.rgb)+'<span>'+fmt(s.brand+' '+s.product)+'<small>'+(!l?'Local profile':!l.match?'Box mismatch':l.assigned_T0?'Mapped to T0':'Slot '+s.slot)+'</small></span><b class="tick">'+(s.slot===slot?'✓':'')+'</b></button>'
 }).join('')
 document.querySelectorAll('[data-slot]').forEach(el=>el.onclick=()=>{if(working)return;choose(+el.dataset.slot);result()})
 $('slice').disabled=working||!model||box.hardware===null
}
function result(){
 if(!job&&!$('toolmodel66').hidden)return
 clear66()
 $('time').textContent=job?duration(job.seconds):'—'
 $('grams').textContent=job?job.grams+' g':'—'
 const r=$('result');r.hidden=!job
 if(!job){restore66();return}
 if(job.multi){review88(job);return}
 const j=job,s=j.spool
 if(s&&slot===s.slot)view.color(s.rgb)
 const same=s&&s.slot===slot&&JSON.stringify(s)===JSON.stringify(box.slots[slot-1])
 const ready=same&&box.live?.[slot]?.match&&box.live[slot].assigned_T0
 r.innerHTML='<div class="row"><h2>Slice review</h2><small>'+fmt(j.id.slice(0,8))+' · '+Math.ceil(j.bytes/1024)+' KB</small></div><p>'+fmt(s?'Slot '+s.slot+' · '+s.brand+' '+s.product+' · '+s.nozzle+' °C / '+s.bed+' °C':'Legacy job')+' · '+fmt(duration(j.seconds))+' · '+fmt(j.grams)+' g</p>'+
 (!same?'<p>Estimates are for this saved job. Slice again to apply the selected profile.</p>':!ready?'<p>Check the physical spool, dashboard and T0 mapping before staging.</p>':'')+
 diagnostics(j)+(j.warnings.length?'<details><summary>Raw slicer messages ('+j.warnings.length+')</summary><p>'+j.warnings.map(fmt).join('<br>')+'</p></details>':'')+
 '<p>Inspect the STL above and check the toolpath in Layers. Download the G-code for full QIDI Studio review.</p><div class="actions"><button id="download" class="outline">Download G-code</button><button class="outline" id="stage" '+(ready?'':'disabled')+'>Stage reviewed file</button></div>'
 $('download').onclick=act(async()=>{const b=await api('file/'+j.id+'/output.gcode');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([b]));a.download=j.name.replace(/\.stl$/i,'').replace(/[^A-Za-z0-9_-]+/g,'-').slice(0,56)+'.gcode';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)})
 $('stage').onclick=act(async()=>{if(await confirmAction('Stage this reviewed file?','Confirm you reviewed the toolpath and verified the spool in slot '+s.slot+'. This copies G-code into Slice Studio staging only.')){await api('stage',{id:j.id,hash:j.hash,reviewed:true});await latest66(true);note('Staged on Slice Studio. Inspect the layers before upload.')}})
 restore66()
}
async function refresh(){
 const data=await api('box')
 box=data
 $('boxstate').textContent=!box.live?'Offline · Local profiles only':Object.values(box.live).filter(l=>l.match).length+' of 4 profiles match the dashboard'
 $('storage').textContent=(box.free/1073741824).toFixed(2)+' GiB available on the server'
 choose(slot||box.slots.find(s=>box.live?.[s.slot]?.assigned_T0)?.slot||1)
 result()
 $('profiles').innerHTML=Object.entries(box.library).map(([k,s])=>'<div class="line">'+swatch(s.rgb)+'<div class="grow"><strong>'+fmt(s.brand+' '+s.product)+'</strong><small>'+fmt(s.box_material+' · '+s.diameter_mm+' mm · '+s.plate+' · '+s.nozzle+' °C / '+s.bed+' °C · '+s.rgb)+'</small></div><select aria-label="Assign to slot">'+[1,2,3,4].map(n=>'<option value="'+n+'" '+(n===slot?'selected':'')+'>Slot '+n+'</option>').join('')+'</select><button class="outline" data-assign="'+fmt(k)+'">Assign</button></div>').join('')
 document.querySelectorAll('[data-assign]').forEach(el=>el.onclick=act(async()=>{
  const n=+el.previousElementSibling.value,k=el.dataset.assign,p=box.library[k]
  if(await confirmAction('Change local slot '+n+'?',p.brand+' '+p.product+' will replace the slicer preset. Physical Box settings and tool mapping stay unchanged.')){
   await api('assign',{slot:n,key:k});slot=n;await refresh();await tab('studio');note('Updated local slot '+n+'. Verify the dashboard and physical spool.')
  }
 }))
 $('colors').innerHTML=Object.entries(box.palette).map(([i,c])=>'<option value="'+Number(i)+'">'+Number(i)+' · '+fmt(c)+'</option>').join('')
}
function show(buf,name,source,j=null){
 if(working)return
 const area=j?'jobs':'model'
 const geometry=previewBuffer(buf,name,area)
 let dims
 try{dims=view.load(geometry,j?.multi)}catch(error){
  const reason=/units|dimensions/.test(error.message)?'Check STL units and dimensions.':'Could not read the model geometry.'
  throw modelError(name,reason,area)
 }
 auto66=false;showing66=j?.id||'';clear66()
 version++
 model={buf,name}
 job=j
 $('name').textContent=name
 $('source').textContent=source
 $('dims').textContent=dims
 if(box)choose(j?.spool?.slot||slot)
 result()
}
async function openFile(f){
 if(!f)return
 if(/\.3mf$/i.test(f.name)){
  try{return await run88(f)}catch(error){
   if(error instanceof InterruptedRead || error.alertArea)throw error
   const message=error instanceof RangeError ? 'Could not read the 3MF project.' : error.message
   throw modelError(f.name,message,'project')
  }
 }
 if(!/\.stl$/i.test(f.name)||f.size>67108864||f.size<84)throw modelError(f.name,'Choose a valid STL up to 64 MiB.','model')
 let b
 try{b=await f.arrayBuffer()}catch{throw modelError(f.name,'Could not read this file. Choose an accessible local copy.','model')}
 show(b,f.name,'Local model')
}
import {mountToolpath} from './pathreview66.js?v=88'
import {mountToolmodel} from './toolmodel66.js'
let clean66,model66,auto66=true,showing66='',serial66=0,request66=0
const stageButton66=$('latest66'),panel66=$('result')
const original66=$('studio').querySelector('.layout')

const direct66=new URLSearchParams(location.search).get('review')
function clear66(){
 serial66++
 if(clean66)clean66()
 if(model66)model66()
 clean66=model66=null
 original66.hidden=false;original66.style.display=''
 $('toolmodel66').hidden=true
 $('toolmodel66').replaceChildren()
}
function restore66(){
 const r=$('result')
 if(!job){
  $('infill').textContent='15%'
  $('slice').textContent='Slice model  →'
  $('slice').nextElementSibling.textContent='Generates G-code for review only.'
  return
 }
 const j=job,s=j.spool,seq=serial66
 const match=()=>seq===serial66&&job===j
 $('slice').textContent='Slice again  →'
 $('slice').nextElementSibling.textContent='Creates a new slice using the current slot and default 15% infill.'
 $('infill').textContent=j.settings?.infill||'Saved settings'
 if(j.staged){$('stage').disabled=true;$('stage').textContent='Staged ✓'}
 const box66=document.createElement('div')
 box66.className='review66'
 box66.innerHTML='<small class="label" data-summary>Checking saved slice…</small><div class="actions"><button class="outline" data-layers>View layers</button><button class="primary" data-send hidden>Upload for review</button></div><div data-status role="status"></div><div data-canvas hidden></div>'
 r.insertBefore(box66,r.querySelector('p')?.nextSibling||null)
 const find=q=>box66.querySelector('[data-'+q+']'),status=find('status'),send=find('send'),canvas=find('canvas'),toggle=find('layers')
 let inspected=false
 toggle.onclick=act(async()=>{
  if(clean66){canvas.hidden=!canvas.hidden;toggle.textContent=canvas.hidden?'View layers':'Hide layers';return}
  toggle.disabled=true;status.textContent='Reading verified G-code…'
  try{
   const b=await api('file/'+j.id+'/output.gcode')
   if(!match())return
   canvas.hidden=false;clean66=mountToolpath(canvas,b,j.multi)||(()=>{});toggle.textContent='Hide layers'
   inspected=!!canvas.querySelector('canvas')
   status.textContent=''
  }finally{toggle.disabled=false}
 })
 act(async()=>{
  const info=await api('staged/'+j.id)
  if(!match())return
  const p=info.settings||{}
  $('infill').textContent=[p.infill,p.pattern].filter(Boolean).join(' ')||'—'
  find('summary').textContent=[info.staged?'Staged on Slice Studio':'Saved slice',p.height&&p.height+' mm',p.walls&&p.walls+' walls',p.infill&&p.infill+' '+p.pattern].filter(Boolean).join('  ·  ')
  if(info.hash!==j.hash){$('stage').disabled=true;send.hidden=true;status.textContent='Saved file changed. Reopen the job.';alerts77.flash(status.textContent,2,'jobs');return}
  if(!info.staged)return
  $('source').textContent='Staged · '+j.id.slice(0,8)
  $('stage').textContent='Staged ✓';$('stage').disabled=true
  if(j.multi&&!isLAN){status.textContent='Open the secure Slice Studio dashboard to send this project.';return}
  if((!s&&!j.multi)||!isLAN)return
  let receipt=info.receipt
  function actions(){
    if(receipt?.filename){
      status.textContent='Uploaded. Review the file and plate before starting.'
      send.hidden=false;send.disabled=false;send.textContent='Review this upload'
      send.onclick=act(async()=>{await tab('monitor');await openApproval66(receipt.filename)})
    }else if(receipt){
      send.hidden=true;status.textContent='Upload status uncertain. Check Monitor and printer files before retrying.'
      alerts77.flash(status.textContent,1,'monitor')
    }
  }
  if(receipt){actions();return}
  send.hidden=false
  send.textContent=j.multi?'Review slots & send':'Review staged slice'
  status.textContent=j.multi?'Check all tool mappings and preview layers before sending. Upload does not start printing.':'Accept the saved settings to upload this slice for printer review.'
  send.onclick=act(async()=>{await tab('monitor');await openApproval66('',null,j.id)})
 })().catch(reportError)
}
let opening88=false
async function openJob66(j,follow=false){
 if(working)return
 const token=++request66,v=version
 if(!follow){auto66=false;seenStage88=Math.max(seenStage88,Date.now()/1000)}
 if(!/^[a-f0-9]{32}$/.test(j.id))throw Error('Invalid saved job identifier.')
 let b
 try{b=await api('file/'+j.id+'/input.stl')}catch(error){
  if(error instanceof InterruptedRead)throw error
  throw modelError(j.name,'Could not load the saved model. Refresh Jobs to check its availability.','jobs')
 }
 if(token!==request66||working||version!==v)return
 if(!follow){opening88=true;try{await tab('studio')}finally{opening88=false}}
 show(b,j.name,j.printed?'Print #'+j.printed:j.staged?'Staged job':'Saved slice',j)
 showing66=j.id;auto66=follow
 if(!follow)scrollTo(0,0)
}
async function latest66(forced=false){
 if(working||(!forced&&!auto66&&!job))return
 const v=version
 const {job:j}=await api('staged/latest')
 if(v!==version||working||(!forced&&!auto66&&!job))return
 // A view-only toolpath must never replace an editable workspace during polling.
 if(j?.raw&&!forced)return
 const stamp=j?.stageAt||0
 if(!forced&&!auto66&&stamp<=seenStage88)return
 seenStage88=Math.max(seenStage88,stamp)
 if(j&&(j.id!==showing66||forced||(!job?.staged&&!j.raw))){
  if(j.raw)return raw66(j,true)
  await openJob66({...j,staged:true},true)
 }else if(!j&&forced)note('No staged file found.')
}
stageButton66.onclick=act(()=>latest66(true))
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!$('studio').hidden&&(auto66||job)&&!document.querySelector('dialog[open]'))act(()=>latest66())().catch(reportError)})
function locate66(j){
 const input=document.createElement('input')
 input.type='file';input.accept='.gcode'
 input.onchange=act(async()=>{
  const f=input.files?.[0]
  if(!f)return
  let alt=j.name
  try{alt=decodeURIComponent(j.name.replaceAll('+',' '))}catch{}
  if(![j.name,alt].includes(f.name)||!f.size||f.size>134217728||(j.originalSize&&j.originalSize!==f.size)){
   throw Error('Choose the original G-code named '+j.name+(j.originalSize?' ('+j.originalSize.toLocaleString()+' bytes)':'')+'. Maximum size is 128 MiB.')
  }
  const data=await f.arrayBuffer()
  if(new Uint8Array(data).includes(0))throw Error('Expected text G-code.')
  await raw66(j,false,data)
 })
 input.click()
}
async function raw66(j,follow=false,local=null){
 if(working)return
 const token=++request66,v=version
 if(!follow)auto66=false
 let b=local
 if(!b){
 note('Loading retained toolpath…')
 const id=String(j.raw)
 if(!/^(?:s[a-f0-9]{64}|j[a-f0-9]{32}|r[a-fA-F0-9]{1,16})$/.test(id))throw Error('Invalid retained toolpath identifier.')
 const r=await workspaceRead('/api/toolpath66/'+encodeURIComponent(id),{headers:{'X-Session':key},redirect:'error'},'the retained toolpath')
 if(!r.ok)throw Error((await r.json().catch(()=>({}))).error||'Toolpath no longer available.')
 b=await r.arrayBuffer()
 }
 if(token!==request66||working||version!==v)return
 if(!follow)await tab('studio')
 const previous=model&&{...model,job,source:$('source').textContent}
 clear66();version++;model=job=null;auto66=false;showing66=j.id||j.raw
 original66.hidden=true;original66.style.display='none'
 $('name').textContent=j.name
 panel66.hidden=false
 panel66.innerHTML='<h2>Retained G-code</h2><p>View only. No matching original STL was retained. Printer history is matched by filename and file size.</p><button id="backToSlice" class="outline">Back to slicing</button><div id="rawLayers66"></div>'
 $('backToSlice').onclick=act(async()=>{
  if(previous)return show(previous.buf,previous.name,previous.source,previous.job)
  const before=version
  const sample=await workspaceRead('/static/twist.stl',{},'the sample model').then(r=>r.arrayBuffer())
  if(before===version)show(sample,'Twist cup.stl','Sample model')
 })
 if(local){panel66.querySelector('h2').textContent='Local G-code · print #'+j.printed;panel66.querySelector('p').textContent='View only. This local copy stays in your browser. The original print checksum is unavailable.'}
 const host=$('toolmodel66');host.hidden=false
 try{model66=mountToolmodel(host,b)}catch{host.textContent='3D view unavailable. See layers below.'}
 clean66=mountToolpath($('rawLayers66'),b)
 note();if(!follow)scrollTo(0,0)
}
import {createJobs} from './jobs91.js?v=1.6.0'
const jobs=createJobs({$,api,key,fmt,swatch,duration,confirmAction,act,reportError,openJob66,raw66,locate66,title67,legacy67,
 review:async id=>{await tab('monitor');await openApproval66('',null,id)},
 sequence:()=>++request66,current:n=>n===request66})
function drawJobs66(){jobs.draw()}
$('mobile73').onchange=e=>view72(e.target.value)
function view72(name){
 $('mobile73').value=name
 for(const b of document.querySelectorAll('[data-view72]')){
  const selected=b.dataset.view72===name
  b.setAttribute('aria-pressed',String(selected))
  $('view'+b.dataset.view72).hidden=!selected
 }
}
for(const b of document.querySelectorAll('[data-view72]'))b.onclick=()=>view72(b.dataset.view72)
async function tab(id){
 if(working)throw Error('Wait for slicing to finish.')
 for(const el of document.querySelectorAll('main > section'))el.hidden=el.id!==id
 for(const b of document.querySelectorAll('[data-tab]'))b.classList.toggle('active',b.dataset.tab===id)
 if(id==='monitor'){view72('Live');snapshot().catch(onFailure('snapshot'));status61().catch(onFailure('settings'))}
 updateMonitor().catch(onFailure('monitor'))
 if(id==='history')await jobs()
 if(id==='studio'&&(auto66||job)&&!direct66&&!opening88)await latest66()
 if(id==='library')await refresh()
}
document.querySelectorAll('[data-tab]').forEach(el=>el.onclick=act(()=>tab(el.dataset.tab)))
$('reload').onclick=act(jobs);$('refresh').onclick=act(refresh);$('manage').onclick=act(()=>tab('library'))
$('reset').onclick=()=>view.reset()
$('upload').onclick=()=>$('file').click()
$('file').onchange=act(e=>{const f=e.target.files[0];e.target.value='';return openFile(f)},'model')
window.ondragover=e=>{e.preventDefault();$('drop').hidden=false}
window.ondragleave=e=>{if(!e.relatedTarget)$('drop').hidden=true}
window.ondrop=act(async e=>{e.preventDefault();$('drop').hidden=true;if(working)return;await tab('studio');await openFile(e.dataTransfer.files[0])},'model')
$('slice').onclick=act(async()=>{
 if(working||!model)return
 if(job?.multi)return run88()
 working=true
 $('slice').disabled=$('upload').disabled=$('refresh').disabled=true
 $('slice').textContent='Slicing on Slice Studio…'
 try{
 const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',model.buf))].map(v=>v.toString(16).padStart(2,'0')).join('')
 job=await api('slice?slot='+slot+'&name='+encodeURIComponent(model.name),model.buf,{'Content-Type':'application/octet-stream','X-Profile':JSON.stringify(box.slots[slot-1]),'X-Digest':hash})
 $('source').textContent='Sliced model';result();$('result').scrollIntoView({behavior:'smooth',block:'nearest'})
 }finally{working=false;$('slice').disabled=$('upload').disabled=$('refresh').disabled=false;$('slice').textContent='Slice model  →'}
},'slice')
function ranges(){
 const pla=$('mat').value==='PLA', f=$('form').elements
 const a=pla?[190,240,0,65]:[240,270,60,90]
 ;[f.nozzle.min,f.nozzle.max,f.bed.min,f.bed.max]=a
 $('limits').textContent='Use spool label settings within '+a[0]+'–'+a[1]+' °C nozzle and '+a[2]+'–'+a[3]+' °C bed. Confirm the plate and filament diameter above.'
}
$('mat').onchange=ranges
$('add').onclick=act(()=>{if(!$('colors').options.length)throw Error('Connect the Box to read its color palette.');$('form').reset();ranges();$('formError').textContent='';$('edit').showModal()})
$('close').onclick=()=>$('edit').close()
$('form').onsubmit=async e=>{
 e.preventDefault()
 const data=Object.fromEntries(new FormData(e.target))
 for(const k of ['color','bed','nozzle'])data[k]=Number(data[k])
 try{await api('save',data);$('edit').close();await refresh()}catch(err){$('formError').textContent=err.message}
}
act(async()=>{try{view=setup($('model'))}catch{
  $('guide').textContent='Enable WebGL to rotate the preview.'
  $('reset').hidden=true
  const {STLLoader}=await import('./STLLoader.js')
  view={color(){},load(buf){const g=new STLLoader().parse(buf);g.computeBoundingBox();const {min,max}=g.boundingBox;const dims=['x','y','z'].map(k=>max[k]-min[k]);g.dispose();if(!dims.every((n,i)=>Number.isFinite(n)&&n>0&&n<=[305,305,280][i]))throw Error('Check STL dimensions.');return dims.map(n=>+n.toFixed(1)).join(' × ')}}
 }
 const v=version
 await refresh()
 if(v!==version||working)return
 if(direct66){
  if(!/^[a-f0-9]{32}$/.test(direct66))throw Error('Invalid review link.')
  const data=await api('review-job/'+direct66)
  if(v===version)await openJob66(data.job)
 }else{
  await latest66()
  if(v===version&&!model&&!showing66){
   const b=await workspaceRead('/static/twist.stl',{},'the sample model').then(r=>r.arrayBuffer())
   if(v===version){show(b,'Twist cup.stl','Sample model');auto66=true}
  }
 }
 if(location.search==='?jobs')await tab('history')
})().catch(reportError)
setInterval(()=>{if((auto66||job)&&!working&&!document.hidden&&!$('studio').hidden&&!document.querySelector('dialog[open]'))latest66().catch(reportError)},8000)

// V6: read-only monitor
const mtab=document.querySelector('[data-tab=monitor]')
const mdate=t=>t?new Date(t*1000).toLocaleString([], {month:'short',day:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit'}):'—'
const mline=(l,r,kind='')=>'<div class="mitem '+kind+'"><span>'+l+'</span><b>'+r+'</b></div>'
const monitorCard=createMonitorCard({$,fmt,key,mline,reportError})

let busy69=false
function resumeStatus76(s,lost){
 const el=$('approvalInfo')
 if(!el.dataset.resume||lost)return
 const name=el.dataset.resume
 if(s.mode!=='paused'||s.name!==name||s.position!==Number(el.dataset.position)){
  el.textContent=s.mode==='printing'&&s.name===name?'Resumed · '+title67(name):''
  delete el.dataset.resume
  return
 }
 const until=Number(el.dataset.until)
 const nozzle=s.temps?.find(x=>x.label==='Nozzle')
 el.textContent=nozzle?.target>0?'Printer still paused · Nozzle target '+nozzle.target+' °C. If you requested resume, wait for motion and verify progress before retrying.':
 Date.now()>=until?'Resume approval expired. Inspect the print and review again.':
 'Still paused · Final step in chat. Say “I’m at the printer. Resume now” before '+new Date(until).toLocaleTimeString()+'. Stay at the printer until printing continues.'
}
function controls69(s,lost){
 resumeStatus76(s,lost)
 const host=$('jobActions69')
 host.replaceChildren()
 if(lost||!isLAN||!['printing','paused'].includes(s.mode))return
 if(!s.controlId){host.textContent='Waiting for verified job identity. Use the printer controls if needed.';return}
 if(s.mode==='paused'){
  const resume=document.createElement('button')
  resume.className='primary'
  resume.style.width='auto'
  resume.textContent='Review resume'
  resume.disabled=busy69
  resume.onclick=()=>openApproval66('',s.controlId)
  host.append(resume)
 }
 for(const action of (s.mode==='paused'?['cancel']:['pause','cancel'])){
  const cancel=action==='cancel'
  const button=document.createElement('button')
  button.type='button'
  button.className='outline'
  button.textContent=cancel?'Cancel print':'Pause print'
  if(cancel)button.classList.add('cancel-operation')
  button.disabled=busy69
  button.onclick=async()=>{
   if(busy69)return
   busy69=true
   const msg=$('jobResult69')
   try{
    $('no').textContent='Go back'
    $('yes').textContent=button.textContent
    if(!await confirmAction(button.textContent+'?',s.name+(cancel?' · This ends this print permanently.':' · Inspect the printer before resuming.')))return
    host.replaceChildren()
    msg.textContent='Waiting for printer confirmation…'
    const result=await api('print-control',{action,controlId:s.controlId,mode:s.mode,confirmed:true})
    msg.textContent=result.message
   }catch(e){msg.textContent=e.message+' Check the Plus4 before retrying.'}
   finally{$('no').textContent='Cancel';$('yes').textContent='Confirm';busy69=false;updateMonitor().catch(onFailure('monitor'))}
  }
  host.append(button)
 }
}
const badge82=$('badge82')
let latest82,expiry82,refresh82
function reading82(s,v){
 const neutral=reason=>['quiet','Checks unavailable',reason]
 if(!s.online||s.stale)return neutral('Printer connection lost')
 const alerts=Object.values(s.alerts||{})
 const fault=alerts.find(a=>a.level==='error')
 if(fault)return ['problem','Problem',fault.text]
 if(s.mode==='paused'){
  const why=s.pauseInfo?.reason||''
  if(/camera detected|tangle|runout|clog|printer reported/i.test(why))return ['problem','Problem',why]
  return ['quiet','Paused','Camera checks on hold']
 }
 if(s.phase==='startup')return ['quiet','Preparing','Waiting for the first layer']
 if(!v||v.stale||!v.at||s.good-v.at>45||/unavailable|offline/i.test(v.status))return neutral('Check the camera and print')
 const reason=({lift:'Possible lift',shift:'Possible part movement',strand:'Possible loose filament',detail:'Possible loose strands'})[v.kind]||'Possible defect'
 if(v.streak>=(v.needed||2)||/pause blocked|pause unconfirmed/i.test(v.status))return ['problem','Problem',reason+' · Inspect the print']
 if(v.streak>0||v.track?.state==='shift')return ['watch','Watching',reason+' · Checking again']
 if(v.status==='Possible lift pattern')return ['watch','Watching','Prior lift · inspect bed adhesion']
 if(v.status==='Possible strand buildup'||v.status==='Possible displacement')return ['watch','Watching',v.status+' · Check the print']
 if(v.adaptive?.unusual||/unusual/i.test(v.status))return ['watch','Watching','Scan differs from past prints']
 if(alerts.length)return ['watch','Watching',alerts[0].text]
 if(v.limited||v.status==='Limited visibility'||['obscured','unavailable','duplicate'].includes(v.track?.state))return ['quiet','Limited visibility','Inspect the print in person']
 if(/^Waiting/.test(v.status))return ['quiet','Waiting',v.status]
 if(v.status!=='Monitoring'||v.streak!==0||!Number.isFinite(v.score))return neutral(v.status||'Waiting for a fresh scan')
 return ['stable','Stable','No issue detected']
}
function draw82([tone,label,reason]){
 badge82.hidden=false
 badge82.dataset.tone=tone
 if($('mood82').textContent!==label)$('mood82').textContent=label
 if($('reason82').textContent!==reason)$('reason82').textContent=reason
}
// This read-only graph projection never participates in print or pause decisions.
let history85,valid85=0
async function experience85(host,file){
 if(!host)return
 file=(file||'').replace(/^\.cache\//,'')
 if(host.dataset.source===file&&Date.now()<Number(host.dataset.until))return
 host.dataset.source=file
 host.dataset.until=Date.now()+90000
 host.hidden=true
 if(!file||!crypto.subtle)return
 try{
  if(!history85||Date.now()>=valid85){
   valid85=Date.now()+90000
   history85=fetch('/static/experience85.json',{cache:'no-store'}).then(r=>r.ok?r.json():{})
  }
  const key=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(file))),x=>x.toString(16).padStart(2,'0')).join('')
  const stats=(await history85)[key]
  if(!stats||host.dataset.source!==file)return
  const parts=[]
  if(stats.runs)parts.push(stats.completed+' of '+stats.runs+' recorded runs completed',stats.cancelled+' cancelled',stats.errors+' errors')
  if(stats.strand+stats.lift+stats.good)parts.push('Reviewed frames: '+stats.strand+' loose filament, '+stats.lift+' lift, '+stats.good+' clear')
  if(!parts.length)return
  host.textContent='Same model · '+parts.join(' · ')+'. Settings may differ.'
  host.hidden=false
 }catch{ /* Missing history never blocks the real-time monitor. */ }
}

function setupFeedback87(){
 const dialog=$('review87'),save=$('save87'),pick=$('frame87'),photo=$('image87'),msg=$('message87')
 let job,seq=0,rows=[],clear=false,url,busy=false
 function reset(){
  ++seq;save.disabled=true;photo.hidden=true
  if(url)URL.revokeObjectURL(url)
  url=null
 }
 dialog.onclose=reset
 $('back87').onclick=()=>dialog.close()
 async function display(){
  reset()
  const id=seq,row=rows.find(x=>x.key===pick.value)
  if(!row)return
  msg.textContent='Loading frame…'
  try{
   const {image}=await api('detection-feedback?job='+job+'&key='+row.key)
   if(id!==seq)return
   url=URL.createObjectURL(new Blob([Uint8Array.from(atob(image),x=>x.charCodeAt(0))],{type:'image/jpeg'}))
   photo.src=url
   await photo.decode()
   if(id!==seq)return
   msg.textContent=row.name+' · '+row.reason
   photo.hidden=false;save.disabled=false
  }catch(e){if(id===seq)msg.textContent=e.message}
 }
 async function open(clearView){
  if(busy)return
  reset();clear=clearView
  const id=seq
  $('title87').textContent=clear?'Flag a false positive':'Report a missed detection'
  $('choice87').hidden=true
  $('kind87').value='strand'
  $('type87').hidden=clear
  $('note87').textContent=clear?'Confirm the print looked normal in this frame.':'Choose a frame that shows the defect.'
  save.textContent=clear?'Mark as normal':'Report defect'
  job=latest82?.controlId
  msg.textContent=job?'Finding recent checks…':'Waiting for a verified print. Reopen feedback after the next update.'
  dialog.showModal()
  if(!job)return
  try{
   const result=await api('detection-feedback?job='+job)
   if(id!==seq)return
   rows=result.frames.filter(x=>!clear||x.warning)
   if(!rows.length){msg.textContent=clear?'No unreviewed warnings for this print in recent checks. See detector history for older samples.':'No recent frames available. Wait for the next scan or check detector history.';return}
   pick.replaceChildren(...rows.map(x=>new Option(new Date(x.ts*1000).toLocaleTimeString()+' · Layer '+x.layer+(x.warning?' · Warning':''),x.key)))
   $('choice87').hidden=false
   await display()
  }catch(e){if(id===seq)msg.textContent=e.message}
 }
 pick.onchange=display
 $('miss87').onclick=()=>open(false)
 $('false87').onclick=()=>open(true)
 save.onclick=async()=>{
  if(busy||save.disabled)return
  const id=seq
  busy=save.disabled=pick.disabled=$('kind87').disabled=true
  msg.textContent='Saving feedback…'
  try{
   await api('detection-feedback',{job,key:pick.value,kind:clear?'false':$('kind87').value})
   dialog.close()
   alerts77.flash('Feedback saved for future prints. Review or correct it in Detector learning & feedback.',0,'monitor')
   if($('training70').open)$('reload70').click()
  }catch(e){if(id===seq)msg.textContent=e.message+' Close and reopen to retry.'}
  finally{busy=pick.disabled=$('kind87').disabled=false}
 }
 return s=>{
  const enabled=s?.online&&!s.stale&&['printing','paused'].includes(s.mode)
  $('tools87').hidden=!enabled
  if(dialog.open&&(!enabled||job!==s.controlId))dialog.close()
 }
}

const feedback87=setupFeedback87()
function show82(s,v){
 if(isLAN)feedback87(s)
 experience85($("historyDetect85"),s?.name).catch(reportError)
 clearTimeout(expiry82)
 clearTimeout(refresh82)
 latest82=s
 if(!s||!['printing','paused'].includes(s.mode)){badge82.hidden=true;return}
 draw82(reading82(s,v))
 expiry82=setTimeout(()=>draw82(['quiet','Checks unavailable','Waiting for fresh readings']),25000)
 if(s.mode==='printing'&&s.online&&!s.stale&&!document.hidden&&!$('monitor').hidden&&!$('viewLive').hidden){
  const until=performance.now()+23000
  const check=async()=>{
   if(latest82!==s||document.hidden||$('viewLive').hidden||$('monitor').hidden)return
   let next
   try{next=await api('vision')}catch{}
   if(latest82!==s||performance.now()>until)return
   draw82(reading82(s,next))
   refresh82=setTimeout(()=>check().catch(reportError),3300)
  }
  refresh82=setTimeout(()=>check().catch(reportError),3300)
 }
}
badge82.onclick=()=>{
 view72('Detection')
 status61().catch(onFailure('settings'))
 $('vdetail').setAttribute('tabindex','-1')
 $('vdetail').focus()
}

let mBusy=false,sBusy=false,objectURL
async function updateMonitor(){
 // Fleet refresh handles offline peers independently of this camera.
 void refreshFleet(api)
 if(mBusy)return
 mBusy=true
 try{
  const s=await api('monitor'),lost=s.stale||!s.online
  let scan82
  const alerts=[]
  if(!lost&&['printing','paused'].includes(s.mode)){
   try{
    const v=scan82=await api('vision')
    if(v.stale||v.streak>=(v.needed||2)||/unavailable|blocked|unconfirmed|unverified|Unusual|Possible lift pattern|Possible strand buildup|Possible displacement/.test(v.status||''))alerts.unshift({level:!v.stale&&v.streak>=(v.needed||2)?'error':'warning',text:v.stale?'Camera checks are stale. Inspect manually.':v.status})
   }catch{alerts.unshift({level:'warning',text:'Camera status unavailable. Inspect manually.'})}
  }
  const text=s.stale?'Monitor has no fresh readings':!s.online?'Printer not responding':s.phase==='startup'?'Preparing print':s.filamentChange?'Switching filament \u00b7 Slot '+s.filamentChange.source+' \u2192 '+s.filamentChange.target:s.mode
  $('mstatus').classList.toggle('lost',lost)
  $('mstatus').innerHTML='<strong>'+fmt(text.charAt(0).toUpperCase()+text.slice(1))+'</strong><span>'+(lost?'Last good reading ':'Updated ')+mdate(s.good)+'</span>'
  alerts77.monitor(s,alerts[0],scan82)
  mtab.classList.toggle('alertDot',lost||alerts.length>0||Object.keys(s.alerts||{}).length>0)
  const running=['printing','paused'].includes(s.mode)
  $('plate72').hidden=lost||running||s.phase==='startup'
  $('mjob').innerHTML='<small>'+(lost?'Last known job':running?'Active job':'Print job')+'</small><h2>'+fmt(s.name||'No active print')+'</h2>'+
  (s.name||running?'<progress value="'+(s.progress||0)+'" max="100"></progress>'+mline('File progress',s.progress==null?'—':s.progress+'%')+mline('Print time',s.elapsed==null?'—':duration(Math.round(s.elapsed)))+mline('Layer',(s.layer??'—')+' / '+(s.layers??'—')):'<p>Monitoring continues when this tab is closed.</p>')
  show82(s,scan82)
  monitorCard.render(s,running,lost)
  controls69(s,lost)
  $('mtemps').innerHTML=(lost?'<small>Last known temperatures</small>':'')+(s.temps||[]).map(t=>mline(fmt(t.label),(t.value==null?'—':t.value.toFixed(1))+' °C <small>Target '+(t.target==null?'unknown':t.target===0?'off':t.target+' °C')+'</small>')).join('')
  const sensors=s.sensors||[]
  const trouble=sensors.some(t=>t.severity==='warning'||t.severity==='error')
  const hint=lost?'Last known readings. Current sensor status is unavailable.':trouble?'Check the feed path in person. Runout alerts require enabled sensors.':s.phase==='startup'?'Heating, leveling or priming. Sensor checks begin at the first layer.':sensors.some(t=>t.display?.includes('expected'))?'The printer disables monitoring while idle or paused.':s.filamentChange?'Sensor monitoring resumes after the filament change.':sensors.some(t=>t.status==='Disabled')?'Waiting for sensor activation.':''
  $('msensors').innerHTML=sensors.map(t=>mline(fmt(t.label),fmt(lost?t.status:(t.display||t.status)),lost?'':(t.severity||''))).join('')+(hint?'<p>'+hint+'</p>':'')
  $('mevents').innerHTML=(s.events||[]).map(e=>mline(fmt(e.text.replace(/(?:[A-Za-z0-9-]{1,128}__)?mcp-[a-f0-9]{32}-plus4-s[1-4]-v[01]-f\d+-c\d+-[a-f0-9]{32}\.gcode/g,title67)),'<small>'+mdate(e.at)+'</small>',e.level)).join('')||'<p>No events recorded.</p>'
  $('mhistoryat').textContent='Updated '+mdate(s.historyAt)
  history65(s.history||[])
 }catch(err){
  if(latest82)show82({...latest82,stale:true})
  $('mstatus').classList.add('lost');$('mstatus').textContent='Disconnected · Data below may be stale. '+err.message
  alerts77.condition('offline','Monitoring connection lost. Check the printer in person.',2,'retry')
 }finally{mBusy=false}
}
async function snapshot(){
 if(sBusy||$('monitor').hidden||document.hidden)return
 sBusy=true
 try{
 const preview=()=>fetch('/api/snapshot',{headers:{'X-Session':key},signal:AbortSignal.timeout(9000)})
 let r=await preview()
 if(r.status===503){await new Promise(resolve=>setTimeout(resolve,500));r=await preview()}
 if(!r.ok)throw Error()
 const img=$('mimg')
 if(objectURL)URL.revokeObjectURL(objectURL)
 objectURL=URL.createObjectURL(await r.blob())
 img.src=objectURL;await img.decode()
 $('mplaceholder').hidden=true;img.hidden=false;$('mwhen').textContent=new Date().toLocaleTimeString()
  settings.frame(true)
  alerts77.condition('snapshot',null)
 }catch{settings.frame(false);$('mimg').hidden=true;$('mplaceholder').hidden=false;$('mplaceholder').textContent='Camera unavailable';$('mwhen').textContent='No current image';alerts77.condition('snapshot','Camera snapshot unavailable. Inspect the Plus4 in person.',1,'snapshot')}
 finally{sBusy=false}
}
$('mrefresh').onclick=()=>{updateMonitor().catch(onFailure('monitor'));snapshot().catch(onFailure('snapshot'))}
$('msnap').onclick=snapshot
import {installFleet} from './fleet.js'
installGuide(api,save88,installFleet(api)).catch(reportError)
const settings=installSettings(api,()=>snapshot().catch(onFailure('snapshot')),reportError,()=>refresh().catch(reportError))
setInterval(()=>{if(!document.hidden)updateMonitor().catch(onFailure('monitor'))},10000)
document.addEventListener('visibilitychange',()=>{if(!document.hidden){updateMonitor().catch(onFailure('monitor'));snapshot().catch(onFailure('snapshot'))}})
updateMonitor().catch(onFailure('monitor'))


function diagnostics(j){
 const msgs=j.warnings
 const info=[]
 if(j.spool?.box_material==='PLA-Wood' && j.spool?.brand==='OVV3D'){
  const g=Number(j.grams), reel=Number(j.spool.net_g)
  if(g>reel)info.push('One '+reel+' g reel is too small. This slice needs about '+Math.ceil(g)+' g, before any reserve. Keep the job on hold until enough matching filament is available.')
  info.push('Walnut estimate assumes 1.20 g/cm³. Check the reel adapter and nozzle before printing. The Box may show WOOD Rapido for this material.')
 }
 if(msgs.includes('Invalid T command (TIMELAPSE_TAKE_FRAME).'))info.push('Timelapse: the QIDI Studio parser reads the Plus4 camera macro as a tool number. The printer lists this macro and the slicer retains it.')
 if(msgs.some(x=>x.includes('Wayland:')||x.includes('glfwInit')||x.includes('OSMesa:')||x.includes('GLFW window')||x.includes('glew library')||x.includes('skip thumbnail generating')))info.push('QIDI Studio could not render its embedded thumbnail. The 3D view here uses the STL directly. Check the downloaded toolpath in QIDI Studio.')
 if(msgs.some(x=>x!=='Invalid T command (TIMELAPSE_TAKE_FRAME).'&&!/Wayland:|glfwInit|OSMesa:|GLFW window|glew library|skip thumbnail generating/.test(x)))info.push('Additional slicer errors need review. Inspect the raw messages before staging.')
 return info.length?'<div class="diag"><strong>Slice diagnostics</strong>'+info.map(x=>'<p>'+x+'</p>').join('')+'</div>':''
}

const isLAN=location.protocol==='https:'
let vpolicy=false,pubkey='',dev=null,checking=false
let previousTab='studio'
const refreshComponents=componentPanel(api,confirmAction)
async function showSettings(health=false){
 closeMenu()
 const current=document.querySelector('main > section:not([hidden])')
 if(current && current.id!=='viewSettings')previousTab=current.id
 await tab('viewSettings')
 status61().catch(onFailure('settings'))
 settings.refreshHealth().catch(reportError)
 refreshComponents().catch(reportError)
 const heading=$(health?'healthHeading':'preferencesTitle')
 heading.focus()
 heading.scrollIntoView({block:'center'})
}
$('openSettings').onclick=act(()=>showSettings())
$('healthButton').onclick=act(()=>showSettings(true))
$('closeSettings').onclick=act(async()=>{
 await tab(previousTab)
 document.querySelector('#preferences summary').focus()
})
async function status61(){
 if(checking||($('monitor').hidden&&$('viewSettings').hidden))return
 checking=true
 try{
 const [v,c]=await Promise.all([api('vision'),api('channels')])
 vpolicy=v.enabled
 $('vpolicy').textContent=v.enabled?'Auto-pause on':'Alerts only'
 $('detectionPolicy').textContent=$('vpolicy').textContent
 $('policy72').textContent=$('vpolicy').textContent; $('vpolicy').disabled=!isLAN
 $('vcurrent').textContent=v.stale?'Camera worker stale · inspect manually':(v.status||'Starting')+' · '+mdate(v.at)
 const h=v.graph||{}
 const graphText=h.state==='Current'?(h.runs?h.runs+' prior run'+(h.runs===1?'':'s')+' · samples '+h.examples.join(', '):'No matching reviewed runs'):h.state||'Waiting for active scan'
 const graphNote=h.decision||[h.strand?'Prior tangled filament':'',h.similar?'Strands on same material':'',h.lift?'Prior lift':'',h.clear?'Similar clear view':''].filter(Boolean).join(' · ')
 $('vdetail').innerHTML=mline('Graph evidence',fmt(graphText))+(graphNote?mline('Evidence check',fmt(graphNote)):'')+(h.advisory?mline('Local model context',fmt(h.advisory)):'')+mline('View',v.limited?'Limited · inspect manually':v.texture?'Camera reporting':'Waiting')+mline('Dense strand tiles',v.texture?.dense??'—')+mline('Shadow-enhanced scan',v.texture?.enhanced?.toFixed(3)??'—')+mline('Texture growth',v.texture?.growing?'Increasing':v.texture?'No sustained increase':'—')+mline('Local model review',fmt(v.advice||'No current assessment'))+mline('Early layer changes',v.changes==null?'—':v.changes+' tiles')+mline('Full view',v.score==null?'—':v.score.toFixed(3))+mline('Close-up score',v.crop?.score==null?'—':v.crop.score.toFixed(3)+' / 0.68')+mline('Motion check',v.track?.state==='shift'?Math.hypot(v.track.dx,v.track.dy).toFixed(1)+' px · '+v.track.matches+' features':v.track?.state==='watching'?(v.track.stable||0)+' stable features':v.track?.state||'Waiting')+mline('Consecutive hits',(v.streak||0)+' / '+(v.needed||2))+mline('Full view threshold',(v.adaptive?.threshold??v.threshold).toFixed(2))+mline('Learning',v.adaptive?.offline?'Unavailable · standard checks active':v.adaptive?.examples!=null?v.adaptive.runs+' prior runs · '+v.adaptive.examples+' matching labels':'Waiting for print')+mline('Lift trigger',(v.adaptive?.minimum??4)+' nearby tiles')
 $('vaction').textContent=v.action?v.action.text+' · '+mdate(v.action.at):''
 $('vproof').hidden=!v.incident
 if(v.incident&&$('vphoto').hidden)$('reason71').textContent='Last detection · '+({shift:'Part movement',detail:'Close-up strands',lift:'Surface change',strand:'Loose strands'}[v.incident.kind]||'Possible defect')+' · '+mdate(v.incident.at)
 $('emailstate').innerHTML=mline('Email',c.mail?'Configured':'Not configured')
 $('pushstate').innerHTML=mline('Subscribed browsers',c.devices)
 $('lastdelivery').textContent=c.last?'Last alert · '+mdate(c.last.at)+' · '+c.last.title+' · Email '+(c.last.mail??'unknown')+' · Push '+(c.last.push??'unknown'):''
 if(isLAN&&/^[0-9a-f]{32}$/.test(c.last?.event)){
  const link=document.createElement('a')
  link.href='/alerts/'+c.last.event
  link.textContent=c.last.photo?'View snapshot and model specs':'View alert details'
  $('lastdelivery').append(document.createElement('br'),link)
 }
 pubkey=c.key
 $('pushhint').textContent=!isLAN?'Open the HTTPS dashboard to manage notifications.':!('serviceWorker'in navigator&&'PushManager'in window&&'Notification'in window)?'Use a browser with Web Push support.':Notification.permission==='denied'?'Notifications are blocked in this browser.':'Opt in on each device. Enabling sends a test notification.'
 if(isLAN&&'serviceWorker'in navigator&&'PushManager'in window&&'Notification'in window&&Notification.permission!=='denied'){
  const reg=await navigator.serviceWorker.getRegistration('/')
  dev=reg?await reg.pushManager.getSubscription():null
  $('enablepush').textContent=dev?'Unsubscribe this browser':'Enable browser alerts'
  $('enablepush').disabled=false
 }
 }catch(err){$('pushresult').textContent=err.message}finally{checking=false}
}
$('vpolicy').onclick=act(async()=>{
 const on=!vpolicy
 if(!await confirmAction(on?'Enable automatic pause?':'Switch to alerts only?',on?'Repeated camera detections can pause the current or future prints. Inspect in person before resuming.':'This stops future automatic pause requests. Camera checks and alerts continue.'))return
 await api('channels/'+(on?'automatic':'manual'),{confirm:true})
 await status61()
})
$('enablepush').onclick=async()=>{
 const b=$('enablepush');b.disabled=true
 try{
 if(dev){
 await api('channels/unsubscribe',dev.toJSON());await dev.unsubscribe();dev=null
 $('pushresult').textContent='Unsubscribed this browser.'
 }else{
 const granted=await Notification.requestPermission()
 if(granted!=='granted')throw Error('Notification permission was not granted.')
 let reg
 try{
  if(!window.isSecureContext)throw Error('A secure HTTPS connection is required.')
  const script=await fetch('/push-worker.js',{credentials:'omit',cache:'no-store',redirect:'error',signal:AbortSignal.timeout(10000)})
  if(!script.ok||!script.headers.get('content-type')?.includes('javascript'))throw Error('Worker HTTP '+script.status)
  await navigator.serviceWorker.register('/push-worker.js',{scope:'/',updateViaCache:'none'})
  reg=await Promise.race([navigator.serviceWorker.ready,new Promise((_,reject)=>setTimeout(()=>reject(Error('Worker activation timed out')),20000))])
 }catch(e){
  throw Error('Chrome could not activate alerts. Check that the dashboard opens without a certificate warning, then refresh and try again. '+e.message)
 }
 const keybytes=Uint8Array.from(atob(pubkey.replace(/-/g,'+').replace(/_/g,'/')+'='),c=>c.charCodeAt(0))
 const sub=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:keybytes})
 try{const reply=await api('channels/subscribe',sub.toJSON());$('pushresult').textContent=reply.status;dev=sub}
 catch(err){await sub.unsubscribe();throw err}
 }
 }catch(err){$('pushresult').textContent=err.message}
 finally{await status61()}
}
setInterval(()=>{if(!document.hidden)status61().catch(onFailure('settings'))},10000)
status61().catch(onFailure('settings'))


if(location.search==='?monitor')tab('monitor').catch(reportError)

let proofURL=null
$('vproof').onclick=act(async()=>{
 const img=$('vphoto'),b=$('vproof')
 if(!img.hidden){
  $('region71').hidden=true;img.hidden=true;img.removeAttribute('src');URL.revokeObjectURL(proofURL);proofURL=null
  b.textContent='View last detection';return
 }
 const first=(await api('vision')).incident
 const r=await fetch('/api/incident',{headers:{'X-Session':key},signal:AbortSignal.timeout(9000),cache:'no-store'})
 if(!r.ok)throw Error('Detection image unavailable')
 proofURL=URL.createObjectURL(await r.blob())
 img.src=proofURL;await img.decode();img.hidden=false;b.textContent='Hide detection'
 const incident=(await api('vision')).incident,mark=$('region71')
 if(first?.at===incident?.at&&incident?.box?.length===4&& !img.hidden){
  const [x,y,u,w]=incident.box
  Object.assign(mark.style,{left:x*100+'%',top:y*100+'%',width:(u-x)*100+'%',height:(w-y)*100+'%'})
  mark.hidden=false
 }
})

let workerCheck
async function checkWorker(reg){
 try{
  await reg.update()
  return ''
 }catch{
  return 'Browser notification update unavailable. Check the connection and site certificate.'
 }
}

async function notificationCount(reg){
 try{
  const visible=await reg.getNotifications()
  return visible.length+' active notifications.'
 }catch{
  return 'Notification count unavailable.'
 }
}

async function pushReceipt(){
 try{
  const saved=await caches.match('/last-push-status')
  if(!saved)return 'Waiting for a new push receipt.'
  const last=await saved.json()
  return last.text+' · '+mdate(last.at/1000)
 }catch{
  return 'Last push receipt unavailable.'
 }
}

async function deviceStatus(){
 if(!isLAN||!('serviceWorker'in navigator)||!('Notification'in window))return
 const label=$('deliverycheck')
 $('localtest').hidden=true
 try{
  const reg=await navigator.serviceWorker.getRegistration('/')
  if(!reg||!await reg.pushManager.getSubscription()){
   label.textContent='No subscription on this browser.'
   return
  }
  $('localtest').hidden=Notification.permission!=='granted'
  workerCheck??=checkWorker(reg)
  const details=await Promise.all([notificationCount(reg),pushReceipt(),workerCheck])
  label.textContent=['Permission '+Notification.permission,...details].filter(Boolean).join(' · ')
 }catch{
  label.textContent='Cannot verify this browser’s subscription. Check site permissions and test notification delivery.'
 }
}
$('localtest').onclick=async()=>{
 try{
  const reg=await navigator.serviceWorker.ready
  await reg.showNotification('Slice Studio display check',{body:'Local browser test only. No printer action.',tag:'qidi-local'})
  $('pushresult').textContent='Browser accepted the local display request. If no banner appeared, check Windows notification settings and Do not disturb.'
  await deviceStatus()
 }catch(e){$('pushresult').textContent='Local display failed · '+e.name}
}
let review62=null,version62=0
const checks62=['plateOk','spoolOk','personOk']
const modal62=$('approvalDialog'),picker62=$('approvalFile'),msg62=$('approvalMessage')
let shot63=null,expiry63=null
async function preview63(seq){
 try{
 const response=await fetch('/api/snapshot',{headers:{'X-Session':key},cache:'no-store',signal:AbortSignal.timeout(9000)})
 if(!response.ok)throw Error()
 const blob=await response.blob()
 if(seq!==version62||review62?.inspection74)return
 shot63=URL.createObjectURL(blob)
 $('platePreview').src=shot63
 $('platePreview').hidden=false
 $('plateCaption').textContent='Camera snapshot · '+new Date().toLocaleTimeString()+' · Inspect hidden edges in person.'
 }catch{if(seq===version62&&!review62?.inspection74){$('plateCaption').textContent='Preview unavailable. Inspect the entire plate in person.';alerts77.flash($('plateCaption').textContent,1,'review')}}
}
function reset62(){
 clearTimeout(expiry63)
 if(shot63)URL.revokeObjectURL(shot63)
 shot63=null;$('platePreview').hidden=true;$('platePreview').removeAttribute('src');$('plateCaption').textContent=''
 version62++;review62=null;$('confirm74').hidden=true;$('replace74').checked=false;$('approvalDetails').hidden=true;msg62.textContent=''
 for(const k of checks62)$(k).checked=false
 $('acceptApproval').disabled=true
}
function valid62(){
 return review62&&(!review62.inspection74||$('replace74').checked)&&review62.filename===picker62.value&&checks62.every(k=>$(k).checked)
}
for(const k of [...checks62,'replace74'])$(k).onchange=()=>{$('acceptApproval').disabled=!valid62()}
modal62.addEventListener('cancel',e=>{if(picker62.disabled||busy84)e.preventDefault()})
picker62.onchange=reset62
$('closeApproval').onclick=()=>modal62.close()
let stagedRows84=[],clean84=null,render84=0,busy84=false,inspected84=false
function release84(){
 render84++
 clean84?.()
 clean84=null
 inspected84=false
 $('ok84').checked=false
 $('ok84').disabled=true
 $('push84').disabled=true
 $('layers84').replaceChildren()
 $('layers84').hidden=true
 $('view84').disabled=false
 $('view84').textContent='View layers'
}
function mode84(staged){
 $('pending84').setAttribute('aria-pressed',String(staged))
 $('printed84').setAttribute('aria-pressed',String(!staged))
 $('stage84').hidden=!staged
 $('printer84').hidden=staged
 modal62.scrollTop=0
}
const toolNames89=m=>m.tools.map((t,i)=>'T'+i+' → slot '+t.slot).join(' · ')
function selected84(){return stagedRows84.find(j=>j.id===$('select84').value)}
function renderSlice84(){
 release84()
 const j=selected84()
 experience85($('historyStage85'),j?.filename).catch(reportError)
 $('selection84').hidden=!j
 $('map89').hidden=true
 if(!j){$('feedback84').textContent='No pending slices. Check On printer for existing uploads.';return}
 const p=j.settings,s=j.spool||j.multi?.tools[0]
 $('name84').textContent=j.filename
 $('config84').hidden=$('view84').hidden=!j.hash
 if(!j.hash){$('warnings84').hidden=true;$('feedback84').textContent=j.blocked;return}
 const fields=[['Filament','Slot '+s.slot+' · '+s.brand+' '+s.product],['Estimate',duration(j.seconds)+' · '+j.grams+' g'],['Nozzle / bed',s.nozzle+' / '+s.bed+' °C'],['Layer height',p.height?p.height+' mm':'See layers'],['Walls / infill',(p.walls??'—')+' · '+[p.infill,p.pattern].filter(Boolean).join(' ')],['Brim',p.brim==='no_brim'?'None':p.width?p.width+' mm':'See layers']]
 if(j.multi){
  fields.splice(0,1,...j.multi.tools.map((t,i)=>['T'+i+' → Slot '+t.slot+' · '+t.rgb,t.brand+' '+t.product+' · '+t.nozzle+' °C · '+j.multi.grams[i]+' g']))
  fields[j.multi.tools.length+1]=['Bed / purge',j.multi.tools[0].bed+' °C / 240 °C']
  if(j.canMap){
   $('map89').hidden=false
   const old=j.observed.map((a,i)=>'T'+i+' → '+(/^slot[0-3]$/.test(a)?'slot '+(Number(a.slice(4))+1):'unassigned')).join(' · ')
   const next=toolNames89(j.multi)
   $('mapText89').textContent='Current: '+old+'. Saved: '+next+'. This updates the printer’s persistent tool assignments only.'
   $('apply89').onclick=async()=>{
    if(busy84||j!==selected84()||!window.confirm('Apply these persistent Box mappings?\n'+next+'\nNo loading, uploading or printing.'))return
    lock84(true);$('apply89').disabled=true
    try{
     const r=await api('staged/'+j.id+'/map-tools',{confirmMapping:true,hash:j.hash,observed:j.observed},reviewed(j))
     if(!r.verified)throw Error('Mapping unconfirmed. Refresh Staged.')
    }catch(e){$('feedback84').textContent=e.message;return}
    finally{lock84(false);$('apply89').disabled=false}
    await openApproval66('',null,j.id)
   }
  }
 }
 if(j.preparedBy)fields.push(['Chat client',j.preparedBy])
 $('config84').replaceChildren(...fields.map(([key,value])=>{
  const cell=document.createElement('b'),caption=document.createElement('small')
  caption.textContent=key;cell.append(caption,value);return cell
 }))
 $('config84').firstChild.style.borderLeft='5px solid '+color(s.rgb)
 $('config84').firstChild.style.paddingLeft='8px'
 $('warnings84').open=false
 $('warnings84').hidden=!j.warnings?.length
 $('warnings84').querySelector('p').textContent=(j.warnings||[]).join('\n')
 $('feedback84').textContent=j.blocked||'Open View layers to inspect the toolpath before accepting.'
}
function staged84(id){
 if(busy84||picker62.disabled)return
 reset62()
 mode84(true)
 const el=$('select84')
 el.replaceChildren(...stagedRows84.map(j=>new Option(title67(j.filename)+(j.multi?' · '+j.multi.tools.length+' colors':' · Slot '+j.spool.slot),j.id)))
 if(id)el.value=id
 renderSlice84()
 if(id&&!el.value)$('feedback84').textContent='This slice is no longer pending. Check On printer or refresh the staged list.'
}
$('select84').onchange=renderSlice84
$('pending84').onclick=()=>openApproval66('',null,'latest')
$('printed84').onclick=()=>openApproval66('',null,'printer')
$('view84').onclick=async()=>{
 const j=selected84(),seq=render84,canvas=$('layers84')
 if(!j||busy84)return
 if(inspected84){canvas.hidden=!canvas.hidden;$('view84').textContent=canvas.hidden?'View layers':'Hide layers';return}
 $('view84').disabled=true
 $('feedback84').textContent='Loading verified toolpath…'
 try{
  const data=await api('file/'+j.id+'/output.gcode')
  if(seq!==render84)return
  canvas.hidden=false
  clean84=mountToolpath(canvas,data,j.multi)
  if(!canvas.querySelector('canvas'))throw Error('No layer preview available. Reopen this slice in QIDI Studio.')
  inspected84=true
  $('view84').textContent='Hide layers'
  $('ok84').disabled=!!j.blocked
  $('feedback84').textContent=j.blocked||'Check the layers, then confirm the settings below.'
 }catch(e){if(seq===render84)$('feedback84').textContent=e.message}
 finally{if(seq===render84)$('view84').disabled=false}
}
$('ok84').onchange=()=>{$('push84').disabled=!inspected84||!$('ok84').checked||!!selected84()?.blocked||busy84}
function lock84(on){
 busy84=on
 for(const id of ['select84','pending84','printed84','closeApproval','view84'])$(id).disabled=on
}
$('push84').onclick=async()=>{
 const j=selected84()
 if(!j||j.blocked||busy84||!inspected84||!$('ok84').checked||$('stage84').hidden)return
 lock84(true)
 $('push84').disabled=$('ok84').disabled=true
 $('feedback84').textContent='Checking all assigned spools and uploading this slice…'
 let receipt
 try{
  receipt=await api('staged/'+j.id+'/upload',{confirmed:true,hash:j.hash},reviewed(j))
  if(!receipt?.filename||receipt.verified!==true||(j.multi?receipt.source_sha256:receipt.sha256)!==j.hash||receipt.print_started!==false||receipt.print_queued!==false)throw Error('Upload could not be verified.')
 }catch(e){
  j.blocked=e.message+' Refresh Staged and check On printer before retrying.'
  $('feedback84').textContent=j.blocked
  return
 }finally{lock84(false)}
 await openApproval66(receipt.filename)
 if(picker62.value===receipt.filename)msg62.textContent='Upload verified. Check the file and printer before approving this print.'
}

modal62.onclose=()=>{release84();reset62()}
$('openApproval').disabled=!isLAN
$('openApproval').onclick=()=>openApproval66()
async function openApproval66(wanted='',resumeId=null,target84=''){
 if(busy84||picker62.disabled)return
 release84();mode84(false);$('switch84').hidden=true
 reset62();picker62.replaceChildren();if(!modal62.open)modal62.showModal()
 const seq=version62
 $('startHelp75').hidden=true
 $('resumeHelp75').hidden=true
 msg62.textContent='Checking uploads…';$('checkApproval').disabled=true
 try{
 const state=await api('monitor')
 if(seq!==version62)return
 if(resumeId&&(state.controlId!==resumeId||state.mode!=='paused'))throw Error('Paused job changed. Refresh Monitor.')
 if(state.mode==='paused'){
  if(state.stale||!state.online||!state.controlId)throw Error('Waiting for a verified paused job.')
  const r=await api('approval/paused',{})
  if(seq!==version62)return
  if(r.filename.replace(/^\.cache\//,'')!==state.name)throw Error('Paused file changed. Refresh Monitor.')
  picker62.add(new Option('Resume · '+title67(r.filename),r.filename))
  $('reason75').textContent=state.pauseInfo?.reason||'Check the printer screen for the cause of this pause.'
  $('resumeHelp75').hidden=false
  $('checkApproval').disabled=false
  $('checkApproval').click()
  return
 }
 $('switch84').hidden=false
 $('pending84').textContent='Staged'
 if(!wanted&&target84!=='printer'){
  msg62.textContent='Checking staged slices…'
  try{
   const {rows}=await api('staged-review')
   if(seq!==version62)return
   stagedRows84=rows
   $('pending84').textContent='Staged ('+rows.length+')'
   if(rows.length||target84){staged84(target84==='latest'?'':target84);return}
  }catch(e){
   if(seq!==version62)return
   mode84(true);$('selection84').hidden=true;$('select84').replaceChildren()
   $('feedback84').textContent='Unable to load staged slices. '+e.message+' Select Staged to retry.'
   return
  }
 }
 msg62.textContent='Checking uploads…'
 const list=await api('approval/list',{})
 if(seq!==version62)return
 $('startHelp75').hidden=false
 for(const f of list.files)picker62.add(new Option(legacy67(f)?title67(f)+' · Slot '+legacy67(f).slot:f,f))
 if(wanted){picker62.value=wanted;if(!picker62.value)throw Error('Exact upload unavailable. Refresh Monitor.')}
 msg62.textContent=picker62.value?'Check the full filename before approving.':'No matching Slice Studio uploads.'
 $('checkApproval').disabled=!picker62.value
 }catch(e){if(seq===version62)msg62.textContent=e.message}
}
$('checkApproval').onclick=async()=>{
 reset62();const seq=version62
 preview63(seq).catch(reportError)
 msg62.textContent='Checking the printer, camera and file…'
 try{
 const filename=picker62.value,action=picker62.selectedOptions[0].text.startsWith('Resume')?'resume':'start'
 const r=await api('approval/review',{filename,action,allowInspection:action==='start'})
 if(seq!==version62)return
 review62=r
 if(r.inspection74){
  if(shot63)URL.revokeObjectURL(shot63)
  const img=$('platePreview')
  const bytes=Uint8Array.from(atob(r.inspection74.image),c=>c.charCodeAt(0))
  shot63=URL.createObjectURL(new Blob([bytes],{type:bytes[0]===137?'image/png':'image/jpeg'}))
  img.src=shot63
  await img.decode()
  if(seq!==version62)return
  img.hidden=false
  $('plateCaption').textContent='Proposed empty-bed reference. If the view is obstructed or you cleared anything after this picture, check again for a new image.'
 }
 expiry63=setTimeout(()=>{if(seq===version62){reset62();msg62.textContent='Review expired. Check the file and printer again.'}},Math.max(0,Math.min(300000,r.until*1000-Date.now())))
 $('approvalSummary').textContent=[title67(r.filename),...(r.preparedBy?['Chat client · '+r.preparedBy]:[]),'SHA-256 '+r.fingerprint.sha256,r.tools89?r.tools89.map(t=>'T'+t.tool+' → slot '+t.slot+' · '+t.rgb+' · PLA '+t.nozzle+' °C').join('\n'):'Slot '+r.slot+' · '+r.material,r.nozzle+' mm nozzle · '+r.hotend+' °C · Bed '+r.bed+' °C',...r.cautions].join('\n')
 $('inspectionText').textContent=action==='start'?'The entire plate is clear, clean and seated.':'The paused part is secure, the obstruction is cleared and the job is safe to resume.'
 $('acceptApproval').textContent=action==='start'?'Approve & Start Print':'Approve one resume for chat'
 $('approvalDetails').hidden=false
 msg62.textContent=(action==='start'?'Camera matches the empty plate reference. Inspect the entire plate in person. ':'Inspect the paused part in person. ')+'Review expires at '+new Date(r.until*1000).toLocaleTimeString()+'.'
 if(r.inspection74){
  $('confirm74').hidden=false
  $('inspectionText').textContent='I inspected the entire bed, including hidden edges, removed all parts and debris, and confirmed the plate is seated and the toolhead path is clear.'
  $('acceptApproval').textContent='Update Reference & Start Print'
  msg62.textContent='Lower camera view changed. Inspect the bed in person and compare it with the photo below. Approval expires at '+new Date(r.until*1000).toLocaleTimeString()+'.'
 }
 }catch(e){if(seq===version62){reset62();msg62.textContent='Review blocked. '+e.message}}
}
$('acceptApproval').onclick=async()=>{
 if(!valid62())return
 const {filename,action,token,fingerprint,inspection74,position}=review62
 reset62();msg62.textContent=inspection74?'Verifying the inspected view, saving the reference and rechecking before start…':action==='start'?'Rechecking the printer and starting the reviewed file…':'Rechecking printer and file…'
 $('pending84').disabled=$('printed84').disabled=$('checkApproval').disabled=picker62.disabled=$('closeApproval').disabled=true
 try{
 const startNow=action==='start'
 const a=await api(startNow?'approval/approve-start':'approval/approve',{filename,action,token,sha256:fingerprint.sha256,inspected:true,supervising:true,startNow,...(inspection74?{replaceReference:true,removedDebris:true,checkedFile:true,imageDigest:inspection74.digest}:{})})
 delete $('approvalInfo').dataset.resume
 if(startNow){
  if(a.accepted!==true||a.filename!==filename)throw Error('Start not confirmed. Check the printer before taking another action.')
  $('approvalInfo').textContent='Start accepted · '+title67(filename)+'. Stay with the printer for the first layers.'
  modal62.close();updateMonitor().catch(onFailure('monitor'));return
 }
 if(a.armed!==true||a.action!=='resume'||a.filename!==filename||!a.expires)throw Error('Resume approval not confirmed. Check the printer.')
 const name=filename.replace(/^\.cache\//,'')
 Object.assign($('approvalInfo').dataset,{resume:name,until:String(a.expires*1000),position:String(position[0])})
 resumeStatus76({mode:'paused',name,position:position[0]},false)
 modal62.close()
 }catch(e){msg62.textContent=e.message+(action==='start'?' Check Monitor before retrying.':'');$('approvalInfo').textContent=msg62.textContent}
 finally{$('pending84').disabled=$('printed84').disabled=$('checkApproval').disabled=picker62.disabled=$('closeApproval').disabled=false}
}
if(isLAN&&location.search==='?approve'){tab('monitor').then(()=>$('openApproval').click()).catch(reportError)}

if(isLAN){deviceStatus().catch(reportError);setInterval(()=>{if(!document.hidden&&!$('monitor').hidden)deviceStatus().catch(reportError)},10000)}

const plate64=$('checkPlate64'),result64=$('plateResult64')
let timer64
plate64.disabled=!isLAN
if(!isLAN)result64.textContent='Open the HTTPS dashboard to check the plate.'
plate64.onclick=async()=>{
 clearTimeout(timer64);plate64.disabled=true
 result64.textContent='Comparing two fresh camera frames…'
 try{
  const r=await api('approval/plate',{})
  const at=new Date(r.at*1000).toLocaleTimeString()
  result64.textContent=(r.match?'Camera matched the empty plate at '+at+'. Inspect the entire plate in person. No print approved.':'Blocked at '+at+'. '+r.reason)
  result64.style.color=r.match?'#14554e':'#992b16'
  timer64=setTimeout(()=>{result64.textContent='Check expired. Run again for a current reading.'},60000)
  await snapshot()
 }catch(e){result64.textContent='Check unavailable. '+e.message}
 finally{plate64.disabled=false}
}

function history65(rows){
 const list=$('mhistory')
 const rev=JSON.stringify(rows)
 if(list.dataset.rev===rev)return
 list.dataset.rev=rev
 list.innerHTML=rows.map((j,i)=>{

 const label=title67(j.name)
 return '<button type="button" class="mitem run65" data-row="'+i+'"><span>'+fmt(label||'Unknown file')+'<small>#'+fmt(j.id)+' · '+mdate(j.at)+'</small></span><b>'+fmt(j.status)+' ›<small>'+time65(j.total??j.duration)+'</small></b></button>'
 }).join('')||'<p>No history available.</p>'
 list.onclick=e=>{const b=e.target.closest('button[data-row]');if(b)open65(rows[Number(b.dataset.row)]).catch(reportError)}
}
function time65(t){return Number.isFinite(t)?duration(Math.round(t)):'—'}
function stamp65(t){return t?new Date(t*1000).toLocaleString():'—'}
async function open65(j){
 const d=$('run65'),body=$('runBody65')
 const rev=j.id+'-'+j.at
 d.dataset.rev=rev
 $('runTitle65').textContent='Print #'+j.id
 body.textContent='Reading print details…'
 d.showModal();d.scrollTop=0
 try{
 if(!/^[a-f0-9]{1,16}$/i.test(j.id)||!Number.isFinite(Number(j.at)))throw Error('Invalid print history identifier.')
 const data=await api('run/'+encodeURIComponent(j.id)+'?end='+encodeURIComponent(j.at))
 if(!d.open||d.dataset.rev!==rev)return
 const {job:r,spec,events,alerts}=data
 const metric=(k,v)=>'<div><small>'+k+'</small><strong>'+v+'</strong></div>'
 const photos=alerts.map(a=>{
 const path=a.key&&/^[a-f0-9]{32}$/.test(a.key)?'/alerts/'+a.key:null
 const text='<strong>'+fmt(a.title)+'</strong><small>'+stamp65(a.at)+'</small>'+(a.legacy?fmt(a.text)+'<small>Text only</small>':'')+(a.mail?'<small>'+fmt(a.mail)+' · Push '+fmt(a.push||'—')+'</small>':'')
 return path?'<a class="alert65" href="'+path+'" target="_blank" rel="noopener">'+(a.image?'<img loading="lazy" src="'+path+'/photo.jpg" alt="Printer at alert time">':'')+'<span>'+text+'<small>Open alert ↗</small></span></a>':'<p>'+text+'</p>'
 }).join('')
 const log=events.map(e=>'<li><time>'+new Date(e.at*1000).toLocaleTimeString()+'</time><span>'+fmt(e.text)+'</span></li>').join('')
 body.innerHTML='<h3>'+fmt(legacy67(spec[0])?title67(spec[0]):spec[0])+'</h3><p>'+fmt(r.status)+' · '+stamp65(r.start)+' → '+stamp65(r.at)+'</p>'+
 '<div class="stats65">'+metric('Elapsed',time65(r.total))+metric('Printer timer',time65(r.duration))+metric('Slicer estimate',time65(r.estimate))+metric('Reported filament',Number.isFinite(r.filament)?(r.filament/1000).toFixed(3)+' m':'—')+'</div>'+
 '<small>Elapsed time includes preparation and unloading. The printer tracks print time separately.</small>'+
 '<h3>Model and settings</h3><div>'+spec.slice(1).map(fmt).join('<br>')+'</div><small>'+fmt(title67(r.name))+'</small>'+monitorCard.identifiers(data.tracking||legacy67(r.name))+''+
 '<h3>Alerts and snapshots</h3>'+(photos||'<p>No linked alerts retained for this print.</p>')+
 '<small>Alert photos expire after seven days. Open the HTTPS dashboard to view them.</small>'+
 '<h3>Monitor events</h3>'+(log?'<ol>'+log+'</ol>':'<p>No retained events during this print.</p>')+'<small>Shows events from the latest 80 monitor entries.</small>'
 const link=document.createElement('button')
 link.className='outline';link.textContent='View job'
 link.onclick=act(async()=>{
  link.disabled=true
  try{
   const past=await api('past66')
   const item=past.find(j=>j.printed===r.id&&String(j.at)===String(r.at))
   if(!item){link.textContent='Original file unavailable';return}
   if(item.unavailable){d.close();await tab('history');$('search66').value=String(item.printed);$('filter66').value='past';drawJobs66();return}
   d.close()
   if(item.raw)await raw66(item);else await openJob66(item)
  }finally{link.disabled=false}
 })
 body.prepend(link)
 }catch(e){body.textContent=e.message;alerts77.flash(e.message,1,'history')}
}
$('close65').onclick=()=>$('run65').close()


if(isLAN){
 const pick=$('sample70'),img=$('image70'),tags=$('labels70'),reply=$('reply70')
 const words={good:'Looks good',lift:'Lifting',strand:'Loose strands'}
 let rows=[],rev=0
 async function display70(){
  const id=++rev,row=rows.find(x=>String(x.id)===pick.value)
  img.hidden=true
  img.removeAttribute('src')
  $('why70').textContent=row?[row.name,'Layer '+row.layer,row.reason,words[row.label]||'Unlabeled',row.score==null?'No recorded score':'Score '+row.score+' / '+row.tiles+' changed tiles'].join(' · '):'No samples yet'
  for(const b of tags.querySelectorAll('button')){
   b.disabled=!row||(!b.dataset.tag&&!row.label)||(row.score==null&&['good','strand'].includes(b.dataset.tag))
  }
  if(!row?.photo)return
  const r=await fetch(endpoint('learning/'+row.id+'/photo'),{headers:{'X-Session':key},cache:'no-store',redirect:'error'})
  if(!r.ok)throw Error('Sample expired. Refresh samples.')
  const blob=await r.blob()
  if(id!==rev)return
  const url=URL.createObjectURL(blob)
  try{img.src=url;await img.decode();if(id===rev)img.hidden=false}finally{URL.revokeObjectURL(url)}
 }
 async function refresh70(keep){
  const selected=pick.value
  const result=await api('learning')
  rows=result.rows
  $('learning70').textContent=result.runs+' monitored runs · '+result.labels+' labels · '+rows.length+' saved checks'
  pick.replaceChildren(...rows.map(x=>new Option([new Date(x.ts*1000).toLocaleString(),'L'+x.layer,words[x.label]||x.reason,x.name].join(' · '),x.id)))
  if(keep&&rows.some(r=>String(r.id)===selected))pick.value=selected
  await display70()
 }
 function error70(e){reply.textContent=e.message}
 $('training70').ontoggle=()=>{if($('training70').open)refresh70(false).catch(error70)}
 $('reload70').onclick=()=>refresh70(false).catch(error70)
 pick.onchange=()=>{reply.textContent='';display70().catch(error70)}
 for(const b of tags.querySelectorAll('button'))b.onclick=async()=>{
  const id=pick.value,label=b.dataset.tag||null
  if(!id)return
  try{
   await api('learning/'+id,{label})
   reply.textContent=label?'Saved for matching prints.':'Label removed.'
   await refresh70(true)
  }catch(e){error70(e)}
 }
}else $('training70').hidden=true
const query65=new URLSearchParams(location.search)
if(/^[0-9a-f]{1,16}$/i.test(query65.get('run')||'')&&/^\d{9,12}(\.\d+)?$/.test(query65.get('end')||'')){
 tab('monitor').catch(reportError)
 view72('History')
 open65({id:query65.get('run'),at:query65.get('end')}).catch(reportError)
}
