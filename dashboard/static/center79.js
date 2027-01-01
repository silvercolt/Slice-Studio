// Alerts carry a destination and recovery step. Only approved inspection hints
// from the existing local advisor may accompany a current camera observation.
const guidance={
 workspace:['Workspace','Check the model and settings. Review Jobs before repeating a request.'],
 model:['Workspace · Model preview','Export the original as a complete binary STL in millimetres, then choose it again.'],
 project:['Workspace · 3MF import','Check the project in your slicer and open a supported multipart 3MF.'],
 slice:['Workspace · Slicing','Check Jobs for a completed slice before trying again. Verify the selected spool and model.'],
 jobs:['Jobs · Saved files','Refresh Jobs and check the saved model before retrying.'],
 library:['Filaments','Check the selected slot and compare its profile with the installed spool.'],
 monitor:['Monitor','Check live printer status before taking further action.'],
 camera:['Monitor · Camera','Check the live view and inspect the print in person.'],
 detection:['Monitor · Detection','Review the latest camera frame and inspect the print in person.'],
 temps:['Monitor · Temperature','Compare current and target readings. Check the printer display for faults.'],
 sensors:['Monitor · Filament','Inspect the spool, feed path and sensor readings.'],
 retry:['Monitor · Connection','Check the printer directly and refresh status.'],
 history:['Monitor · History','Review the event and the current printer state.'],
 settings:['Settings','Review service health and notification permissions.'],
 snapshot:['Monitor · Camera','Retry the camera and inspect the printer directly if the image is unavailable.'],
 plate:['Monitor · Plate','Inspect the plate in person before continuing.'],
 review:['Monitor · Print review','Recheck the printer, plate and selected file before approving.'],
 resume:['Monitor · Paused print','Resolve the cause of the pause and inspect the print before resuming.']
}
const inspectionHints=new Set([
 'Inspect for tangled strands near the nozzle',
 'Check whether the part has shifted on the bed',
 'Inspect the obscured area in person',
 'Inspect the edge of the part when the head clears'
])
function readable(text){
 if(/bounds of the DataView|offset is outside|out of bounds of the buffer/i.test(text))return 'The browser could not read the preview data. Reopen the original model or refresh the saved job.'
 if(/^(?:TypeError|RangeError|SyntaxError|Cannot read properties|undefined is not|Unexpected token|Invalid typed array)/i.test(text))return 'The dashboard could not process the data it received. Refresh the page.'
 if(/^(?:Failed to fetch|NetworkError|Load failed)/i.test(text))return 'The connection was interrupted. Check whether the operation completed before retrying.'
 return text
}
function describe(item,vision,run){
 const [source,step]=guidance[item.action]||guidance.monitor
 const lines=[source,readable(item.text)]
 if(item.cleared)lines.push('This condition has cleared. No action is required.')
 else if(item.level>0)lines.push(step)
 if(run&&item.id==='vision:'+run&&!item.cleared&&vision?.job===run&&inspectionHints.has(vision.advice)){
  lines.push('Local AI suggestion · '+vision.advice+'.')
 }
 return lines.join('\n')
}

// One pending queue per browser origin. Live conditions and one-time notices
// have separate lifetimes. Clearing a condition never clears its receipt.
export function installAlerts(go){
 const key='slice-studio.notifications.77'
 const $=id=>document.getElementById(id)
 const host=$('toast77'),home=host.parentElement,card=$('card77'),fold=$('fold77'),body=$('body77')
 const labels=['Info','Warning','Critical']
 let latestVision=null,collapsed=true,shown='',last='',current=null,signature='',state=read()
 const identity=a=>JSON.stringify([a.id,a.at,a.text,a.level,a.cleared])
 let seen=new Set(state.queue.map(identity)),timer,manual=false,hover=false,swipe=null,skipClick=0
 function stop(){clearTimeout(timer)}
 function schedule(){
  stop()
  if(!collapsed&&!manual&&!hover&&!card.contains(document.activeElement))
   timer=setTimeout(()=>setOpen(false),2600)
 }
 function setOpen(open,hold=false){
  stop()
  manual=open&&hold
  collapsed=!open
  if(!open&&card.contains(document.activeElement))fold.focus({preventScroll:true})
  paint()
  schedule()
 }
 function read(){
  try{
   const s=JSON.parse(localStorage.getItem(key))
   if(Array.isArray(s?.queue)&&s.live&&Array.isArray(s.finished)){
    // Older clients queued browser diagnostics on reload. Keep all printer receipts.
    s.queue=s.queue.filter(item=>item.id!=='browser-checks'&&item.id!=='notice:jobs:Job deleted.')
    delete s.live['browser-checks']
    return s
   }
  }catch{}
  return {queue:[],live:{},finished:[],first:true}
 }
 function commit(){
  state.queue.sort((a,b)=>b.level-a.level||a.at-b.at)
  const encoded=JSON.stringify(state)
  if(encoded!==last){
   try{localStorage.setItem(key,encoded)}catch{}
   last=encoded
  }
  paint()
 }
 window.addEventListener('storage',e=>{
  if(e.key===key){state=read();last=JSON.stringify(state);paint()}
 })
 function put(id,text,level,action,group=null){
  if(!text)return
  const prior=state.live[id]
  if(group&&prior?.text===text&&prior.level===level&&prior.action===action)return
  if(group)state.live[id]={text,level,action,group}
  const old=state.queue.find(a=>a.id===id&&!a.cleared)
  const item={id,text:String(text),level,action,at:old?.at||Date.now(),group}
  if(old)Object.assign(old,item)
  else state.queue.push(item)
 }
 function clear(id){
  delete state.live[id]
  const item=state.queue.find(a=>a.id===id&&!a.cleared)
  if(item){
   item.cleared=true
   item.level=0
   item.action='history'
  }
 }
 function sync(group,items){
  for(const [id,a] of Object.entries(state.live))if(a.group===group&&!items.has(id))clear(id)
  for(const [id,values] of items)put(id,...values,group)
 }
 function flash(text,level=0,action='monitor'){
  if(!text||(action==='jobs'&&text==='Job deleted.'))return
  const summary=readable(String(text))
  put('notice:'+action+':'+summary,summary,level,action)
  commit()
 }
 function condition(id,text,level,action){
  if(text)put(id,text,level,action,'single')
  else clear(id)
  commit()
 }
 function monitor(s,vision,scan){
  current=s
  latestVision=scan?.enabled&&!scan.stale&&s.mode==='printing'?scan:null
  const alerts=new Map(),lost=!s.online||s.stale
  if(lost){
   put('offline',s.online?'Printer readings are stale. Check the Plus4 in person.':'Printer connection lost. Check the Plus4 in person.',2,'retry','single')
  }else{
   if(state.live.offline)clear('offline')
   const run=s.controlId||s.name||'idle'
   for(const [k,a] of Object.entries(s.alerts||{})){
    const paused=k==='pause'
    const id='live:'+run+':'+k+(paused?':'+(s.pauseInfo?.at||0):'')
    const action=paused?'resume':/filament|feed path|spool/i.test(a.text)?'sensors':
      /temperature|nozzle|heated bed|°C|chamber/i.test(a.text)?'temps':
      ['connection','unknown','position'].includes(k)?'retry':
      ['stall','inactive','startup_wait'].includes(k)?'camera':'monitor'
    alerts.set(id,[a.text,paused||a.level==='error'||a.level==='critical'?2:a.level==='info'?0:1,action])
   }
   if(vision)alerts.set('vision:'+run,[vision.text,vision.level==='error'?2:1,vision.level==='error'?'detection':'camera'])
   // The server keeps recent transitions while a phone tab is asleep.
   const known=new Set([...Object.values(state.live).map(a=>a.text),...[...alerts.values()].map(a=>a[0])])
   if(state.lastCheck&&Array.isArray(s.events)){
    for(const e of [...s.events].reverse()){
     if(e.at<=state.lastCheck||!['error','warning','critical'].includes(e.level)||known.has(e.text)||/^History:|^Print paused\. (No cause|Check the printer)/.test(e.text))continue
     const id='event:'+e.at+':'+e.text
     put(id,e.text,e.level==='warning'?1:2,'history')
     const item=state.queue.find(a=>a.id===id)
     if(item){item.at=e.at*1000;item.past=true}
    }
   }
   if(Number.isFinite(s.checked))state.lastCheck=Math.max(s.checked,state.lastCheck||0)
   sync('monitor',alerts)
   if(Array.isArray(s.history)){
    for(const j of [...s.history].reverse()){
     const id='finish:'+j.id+':'+j.at
     if(!state.finished.includes(id)){
      if(!state.first&&j.status!=='in_progress'){
       const done=j.status==='completed',cancel=j.status==='cancelled'
       put(id,(done?'Print completed':cancel?'Print cancelled':'Print failed')+' · '+j.name,done||cancel?0:2,'history')
      }
      state.finished.push(id)
     }
    }
    state.finished=state.finished.slice(-80)
    state.first=false
   }
  }
  commit()
 }
 const actions={model:'Choose STL / 3MF',project:'Choose 3MF',slice:'Check jobs',resume:'Review resume',monitor:'Open monitor',camera:'View camera',temps:'View temperatures',sensors:'Check sensors',
   history:'View history',settings:'Alert settings',detection:'Review detection',retry:'Refresh status',plate:'Review plate',
   approval:'Review upload',workspace:'Open workspace',jobs:'View jobs',library:'View filaments',snapshot:'Retry camera',
   dialog:'Review details',copy:'Copy resume request',review:'Review print'}
 function paint(){
  const item=state.queue[0],count=state.queue.length
  const incoming=state.queue.some(a=>!a.cleared&&!seen.has(identity(a)))
  seen=new Set(state.queue.map(identity))
  if(incoming){collapsed=false;schedule()}
  const modal=host.closest('dialog')
  const uid=item?identity(item):'empty'
  if(uid!==shown)card.scrollTop=0
  shown=uid
  const level=item?labels[item.level]:''
  const action=modal?'dialog':item?.action
  const message=item?describe(item,latestVision,current?.controlId):''
  const sig=JSON.stringify([uid,action,count,collapsed,message])
  if(signature===sig)return
  signature=sig
  host.dataset.level=item?.level??'idle'
  host.dataset.pending=String(!!count)
  host.dataset.open=String(!collapsed)
  fold.setAttribute('aria-expanded',String(!collapsed))
  fold.setAttribute('aria-label','Alert Center, '+(count?count+' pending, highest priority '+level:'no pending alerts'))
  card.inert=collapsed
  $('badge78').textContent=count
  $('ack77').hidden=!item
  $('time77').hidden=!item
  if(!item){
   $('severity77').textContent='All clear'
   $('count77').textContent='0 pending'
   body.textContent='No alerts waiting for acknowledgement.'
   $('action77').hidden=!!modal
   $('action77').textContent='View history'
   $('action77').onclick=async()=>{setOpen(false);try{await go('history',current)}catch(e){flash(e.message,1)}}
   return
  }
  $('action77').hidden=false
  $('severity77').textContent=item.cleared?'Cleared':level
  $('count77').textContent=count+' pending'
  $('time77').textContent=new Date(item.at).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'})
  const display=item.past?'Earlier alert · '+message:message
  if(body.textContent!==display){
   body.setAttribute('role',item.level===2?'alert':'status')
   body.textContent=display
  }
  const button=$('action77')
  const related=modal&&(item.action==='review'||item.action==='library'||item.action==='jobs')
  button.textContent=modal&&!related?'Keep for later':actions[action]||actions.monitor
  button.onclick=async()=>{
   if(shown!==uid)return
   setOpen(false)
   try{
    if(modal){
     const target=related&&modal.querySelector('#approvalMessage, #formError, [role=status]')
     if(target)target.scrollIntoView({block:'center'})
    }else await go(action,current)
   }catch(e){flash(e.message,1,'monitor')}
  }
  $('ack77').onclick=()=>{
   if(shown!==uid)return
   state.queue.shift()
   if(!state.queue.length)setOpen(false)
   else {manual=true;stop()}
   commit()
  }
 }
 fold.onclick=e=>{
  if(e.detail&&performance.now()<skipClick)return
  setOpen(collapsed,true)
 }
 fold.onpointerdown=e=>{
  if(!e.isPrimary||e.button!==0)return
  swipe={y:e.clientY,id:e.pointerId}
  fold.setPointerCapture(e.pointerId)
  stop()
 }
 fold.onpointerup=e=>{
  if(swipe?.id!==e.pointerId)return
  const dy=e.clientY-swipe.y
  swipe=null
  if(Math.abs(dy)>18){skipClick=performance.now()+350;setOpen(dy>0,true)}
  else schedule()
 }
 fold.onpointercancel=()=>{swipe=null;schedule()}
 card.onpointermove=e=>{if(e.pointerType==='mouse'&&(e.movementX||e.movementY)){hover=true;stop()}}
 card.onpointerleave=()=>{hover=false;schedule()}
 card.onfocusin=stop
 card.onfocusout=()=>queueMicrotask(schedule)
 card.onpointerdown=()=>{manual=true;stop()}
 $('hide77').onclick=()=>setOpen(false)
 document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!collapsed){e.preventDefault();e.stopPropagation();setOpen(false)}
 },true)
 const relocate=()=>{
  const modal=document.querySelector('dialog[open]')
  if(modal&&host.parentElement!==modal)modal.append(host)
  else if(!modal&&host.parentElement!==home)home.append(host)
  paint()
 }
 new MutationObserver(relocate).observe(document.body,{subtree:true,attributes:true,attributeFilter:['open']})
 function listen(id,fn){
  const el=$(id)
  if(!el)return
  let prev=''
  new MutationObserver(()=>{
   const text=el.textContent.trim()
   if(text!==prev){prev=text;fn(text,el)}
  }).observe(el,{childList:true,subtree:true,characterData:true})
 }
 listen('approvalInfo',(msg,el)=>{
  const resume=el.dataset.resume
  condition('review-resume',resume?msg:'',1,msg.includes('Final step')?'copy':msg.includes('expired')?'resume':'monitor')
  if(!resume&&msg)flash(msg,/accepted|^Resumed/.test(msg)?0:1,'monitor')
 })
 listen('approvalMessage',msg=>{
  if(/blocked|unavailable|expired|Lower camera|failed|not confirmed|^No matching|error|mismatch|changed|refused/i.test(msg))flash(msg,/not confirmed|uncertain/i.test(msg)?2:1,'review')
 })
 for(const [id,action] of Object.entries({jobResult69:'monitor',pushresult:'settings',plateResult64:'plate',formError:'library',reply70:'detection'})){
  listen(id,msg=>{
   if(!msg||/^(Waiting|Comparing|Reading|Loading|Check expired|Open the HTTPS)/.test(msg))return
   flash(msg,/blocked|error|unavailable|inspect|failed|before retrying|denied|unknown|uncertain|could not/i.test(msg)||id==='formError'?1:0,action)
  })
 }
 paint()
 return {flash,monitor,condition}
}
