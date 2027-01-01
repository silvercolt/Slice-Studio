const stamp=t=>new Date(t*1000).toLocaleString()
const state=s=>({completed:'Printed',in_progress:'Printing',cancelled:'Cancelled',error:'Failed',interrupted:'Interrupted'}[s]||String(s).replaceAll('_',' '))
const date=j=>Math.max(j.at||0,j.stageAt||0,j.runs[0]?.at||0)
export function combine(local,past){
 const groups=new Map(),sources=new Map()
 for(const j of local){
  const id=j.family||j.id
  sources.set(j.id,id)
  const old=groups.get(id)
  if(!old||j.at>old.at||j.restaged&&j.at===old.at)groups.set(id,{...j,runs:[]})
 }
 for(const r of past){
  const id=sources.get(r.source)||'print:'+r.original+'|'+r.originalSize
  if(!groups.has(id))groups.set(id,{...r,runs:[]})
  groups.get(id).runs.push(r)
 }
 return [...groups.values()].map(j=>{
  const used=j.id?j.runs.find(r=>r.source===j.id):j.runs[0]
  j.ready=!!(j.restaged&&j.staged&&!j.upload&&!j.pending&&!used)
  j.label=used?state(used.status):j.pending?'Upload unconfirmed':j.upload?'Uploaded':j.ready?'Restaged':j.staged?'Staged':'Saved'
  return j
 }).sort((a,b)=>date(b)-date(a))
}
export function createJobs({$,api,key,fmt,swatch,duration,confirmAction,act,reportError,openJob66,raw66,locate66,title67,legacy67,review,sequence,current}){
 let all=[],observer,active='',loading=false
 const host=$('jobs')
 const buttons=(root,selector,fn)=>root.querySelectorAll(selector).forEach(el=>el.onclick=act(()=>fn(el)))
 async function photo(img,url){
  if(!url||url===img.dataset.url)return
  img.dataset.url=url
  const old=img.src
  img.removeAttribute('src');img.hidden=true
  if(old.startsWith('blob:'))URL.revokeObjectURL(old)
  if(!/^\/alerts\/[a-f0-9]{32}\/photo\.jpg$/.test(url)&&
     !/^\/api\/jobs91\/frame\/[a-f0-9]{64}$/.test(url)&&
     !/^\/api\/jobs91\/thumb\/(?:[a-f0-9]{32}|s?[a-f0-9]{64})$/.test(url)&&
     !/^\/api\/learning\/[0-9]{1,19}\/photo$/.test(url))return
  try{
   const r=await fetch(url,{headers:{'X-Session':key},redirect:'error'})
   if(!r.ok||!img.isConnected||img.dataset.url!==url)return
   const blob=await r.blob()
   if(img.isConnected&&img.dataset.url===url){img.src=URL.createObjectURL(blob);img.hidden=false}
  }catch{}
 }
 function clear(root){
  root.querySelectorAll('img').forEach(img=>{if(img.src.startsWith('blob:'))URL.revokeObjectURL(img.src)})
  root.querySelectorAll('[data-play]').forEach(b=>b.stop?.())
 }
 function draw(){
  observer?.disconnect();clear(host)
  const q=$('search66').value.trim().toLowerCase(),f=$('filter66').value
  const rows=all.filter(j=>(f==='all'||(f==='past'?j.runs.length:f==='saved'?j.label==='Saved':['Staged','Restaged'].includes(j.label)))&&
   [j.name,j.id,j.label,j.spool?.brand,j.spool?.product,...(j.multi?.tools||[]).map(t=>t.product),...j.runs.map(r=>[r.printed,r.original,r.status].join(' '))].join(' ').toLowerCase().includes(q))
  $('count66').textContent=rows.length+' of '+all.length
  host.innerHTML=rows.map((j,i)=>{
   const tools=j.multi?.tools||[j.spool].filter(Boolean)
   const mood=['Printed','Restaged'].includes(j.label)?'good':['Cancelled','Failed','Interrupted','Upload unconfirmed'].includes(j.label)?'warn':''
   return '<details class="job91" data-row="'+i+'"><summary><span class="thumb91"><span>Preview<br>unavailable</span><img hidden alt="Model preview"></span><span class="name91"><b>'+fmt(legacy67(j.name)?title67(j.name):j.name)+'</b><small>'+fmt(stamp(date(j)))+' · '+j.runs.length+' print'+(j.runs.length===1?'':'s')+'</small><span class="tools91">'+tools.map(t=>swatch(t.rgb)).join('')+fmt(tools.length>1?tools.length+' colors':j.spool?'S'+j.spool.slot+' · '+j.spool.product:j.raw?'G-code':'Printer history')+'</span></span><span class="size91">'+(j.seconds?duration(j.seconds):'')+'<small>'+(j.grams?fmt(j.grams)+' g':'')+'</small></span><span class="badge91 '+mood+'">'+fmt(j.label)+'</span><span class="chev91">⌄</span></summary><div class="body91"></div></details>'
  }).join('')||'<p>No matching jobs.</p>'
  observer=new IntersectionObserver(entries=>entries.forEach(e=>{
   if(!e.isIntersecting)return
   observer.unobserve(e.target)
   const j=rows[e.target.dataset.row]
   if(j)photo(e.target.querySelector('img'),'/api/jobs91/thumb/'+(j.id||j.key91)).catch(reportError)
  }),{rootMargin:'200px'})
  host.querySelectorAll('details').forEach((d,i)=>{
   const j=rows[i],id=j.id||j.key91
   observer.observe(d)
   d.ontoggle=()=>{
    const body=d.querySelector('.body91')
    clear(body);body.replaceChildren()
    if(d.open){active=id;expand(body,j)}
    else if(active===id)active=''
   }
   if(active===id)d.open=true
  })
 }
 function expand(body,j){
  const locked=loading||j.pending||j.runs.some(r=>r.status==='in_progress')
  const can=j.model&&(j.spool||j.multi)
  const tools=j.multi?.tools||[j.spool].filter(Boolean),s=j.settings||{}
  const pair=(k,v)=>v==null||v===''?'':'<dt>'+k+'</dt><dd>'+fmt(v)+'</dd>'
  const fields=pair('Model',j.name)+pair('Job ID',j.id)+pair('Hardware',j.hardware?j.hardware.nozzle+' mm nozzle · '+j.hardware.diameter+' mm filament · '+j.hardware.plate:'Legacy · verify hardware')+pair('G-code',j.bytes?(j.bytes/1048576).toFixed(2)+' MiB':null)+pair('Layer height',s.height&&s.height+' mm')+pair('Layers',j.multi?.layers)+pair('Walls',s.walls)+pair('Infill',[s.infill,s.pattern].filter(Boolean).join(' '))+pair('Brim',[s.brim,s.width&&s.width+' mm'].filter(Boolean).join(' '))+pair('Tool changes',j.multi?.changes)+pair('Uploaded as',j.upload)+pair('SHA-256',j.hash)
  body.innerHTML='<div class="bar91"><button class="outline" data-view>'+(j.unavailable?'Locate file':j.raw?'View path':j.multi?'View colors':'View STL')+'</button><button class="outline" data-restage '+(!can||locked||j.ready?'disabled':'')+'>Restage</button><button class="primary" data-print '+(!j.ready||locked?'disabled':'')+'>Reprint</button><button class="outline delete91" data-delete '+(locked?'disabled':'')+'>Delete</button></div><small role="status">'+(loading?'Checking history…':!can?'Import and slice the original model to enable restaging.':j.ready?'Reprint opens the staged review. Upload and print require confirmation.':'Restage a reviewed slice to enable Reprint.')+'</small><div class="grid91"><section><h3>Model & slice</h3>'+tools.map((t,i)=>'<p>'+swatch(t.rgb)+fmt(['Slot '+t.slot,t.brand,t.product,t.rgb,t.nozzle+' °C',j.multi?.grams?.[i]&&j.multi.grams[i]+' g'].filter(Boolean).join(' · '))+'</p>').join('')+'<dl>'+fields+'</dl>'+(j.warnings||[]).map(w=>'<p class="issue91">'+fmt(w)+'</p>').join('')+'</section><section><h3>Print history</h3>'+(j.runs.length?'<select aria-label="Print attempt">'+j.runs.map((r,i)=>'<option value="'+i+'">'+fmt('#'+r.printed+' · '+state(r.status)+' · '+stamp(r.at))+'</option>').join('')+'</select><div data-run></div>':'<p>No recorded attempts.</p>')+'</section></div><div data-timeline></div>'
  buttons(body,'[data-view]',()=>j.unavailable?locate66(j):j.raw?raw66(j):openJob66(j))
  buttons(body,'[data-print]',()=>review(j.id))
  async function change(action){
   const del=action==='delete'
   const target=j.id||j.runs[Number(body.querySelector('select')?.value||0)].key91
   const choice=del?await deletion(j):await confirmAction('Restage this slice?','Confirm that you reviewed the model, toolpath and colors. This creates a new staged copy without starting a print.')
   if(!choice)return
   const msg=body.querySelector('[role=status]')
   body.querySelectorAll('button').forEach(b=>b.disabled=true)
   msg.textContent=del?'Removing…':'Checking the slice and staging a copy…'
   try{
    const result=await api('jobs91/'+target+'/'+action,{hash:j.hash,confirmed:true,...(del?choice:{})})
    active=result.id||''
    if(!del){$('filter66').value='all';$('search66').value=''}
    await jobs()
    if(active)host.querySelector('details[open]')?.scrollIntoView({block:'nearest'})
   }catch(e){clear(body);expand(body,j);body.querySelector('[role=status]').textContent=e.message}
  }
  buttons(body,'[data-restage]',()=>change('restage'))
  buttons(body,'[data-delete]',()=>change('delete'))
  const pick=body.querySelector('select')
  if(!pick)return
  const panel=body.querySelector('[data-run]'),timeline=body.querySelector('[data-timeline]')
  let generation=0
  const loadRun=async()=>{
   const r=j.runs[+pick.value],m=r.meta||{},n=++generation
   clear(panel);clear(timeline);timeline.textContent='Loading recorded events…'
   panel.innerHTML='<dl>'+pair('File',r.original)+pair('Print time',duration(r.seconds))+pair('Slicer',[m.slicer,m.slicer_version].filter(Boolean).join(' '))+pair('Height',m.object_height&&m.object_height+' mm')+pair('Layer / nozzle',[m.layer_height,m.nozzle_diameter].filter(Boolean).join(' / '))+pair('Material',m.filament_type)+pair('Colors',m.preset_colours)+pair('Weight',m.filament_weight_total&&m.filament_weight_total+' g')+'</dl><img class="camera91" hidden alt="Recorded camera snapshot"><small data-caption></small>'
   try{
    const data=await api('jobs91/run/'+r.key91)
    if(generation!==n||!timeline.isConnected)return
    replay(panel,timeline,r,data)
   }catch(e){if(generation===n)timeline.textContent=e.message}
  }
  pick.onchange=()=>loadRun().catch(reportError)
  pick.onchange()
 }
 function replay(panel,root,r,{events,photos,checks}){
  const issues=[...new Set(events.filter(e=>['alert','review','detection','printer'].includes(e.kind)&&!/reviewed: false|completed successfully/i.test(e.text)&&/detect|defect|lift|strand|jam|pause|stall|fail|error|runout|no file progress|shift|spaghetti|cancel/i.test(e.text)).map(e=>e.text.split(' · score')[0]))]
  if(/cancel|error|interrupt|fail/i.test(r.status))issues.unshift(state(r.status))
  const advice=[]
  if(/lift|warp/i.test(issues))advice.push('Check the first layer, clean the plate and consider a wider brim.')
  if(/strand|spaghetti|defect|detect/i.test(issues))advice.push('Inspect flagged frames for loose strands and lost adhesion before changing supports or temperature.')
  if(/jam|runout|stall|progress|pause/i.test(issues))advice.push('Check the filament path, remaining spool and feeder before retrying.')
  if(!advice.length)advice.push(issues.length?'Review the last events and camera image before repeating the slice.':'Compare the first layer and finished surface before changing this profile.')
  const start=events[0].at,span=Math.max(1,events.at(-1).at-start)
  const position=e=>100*(e.at-start)/span
  root.innerHTML='<h3>Issues & recommendations</h3><p>'+fmt(issues.join(' · ')||'No issues found in retained events.')+'</p><p>'+fmt(advice.join(' '))+'</p><h3>Print timeline</h3><small>'+checks+' detector checks · '+photos.length+' snapshots · '+events.length+' events</small><div class="track91">'+events.map(e=>'<i class="'+fmt(e.kind)+'" ></i>').join('')+'</div><input type="range" min="0" max="10000" value="10000" aria-label="Print progress"><div class="bar91"><button data-play class="outline">Replay print</button><output></output></div><ol></ol>'
  root.querySelectorAll('.track91 i').forEach((tick,i)=>{tick.style.left=position(events[i])+'%'})
  const play=root.querySelector('button'),slider=root.querySelector('input'),out=root.querySelector('output'),ol=root.querySelector('ol'),img=panel.querySelector('img'),caption=panel.querySelector('[data-caption]')
  let timer,last=-1
  const stop=play.stop=()=>{cancelAnimationFrame(timer);timer=0;play.textContent='Replay print'}
  function show(p){
   const at=start+p*span
   slider.value=Math.round(p*10000)
   const idx=events.findLastIndex(e=>e.at<=at+.001)
   out.textContent=Math.round(p*100)+'% · '+stamp(at)
   const frame=photos.findLast(a=>a[0]<=at+.001)
   if(frame){photo(img,frame[1]).catch(reportError);caption.textContent='Snapshot · '+stamp(frame[0])}
   else{img.hidden=true;img.dataset.url='';caption.textContent='No snapshot retained at this point.'}
   if(last===idx)return
   last=idx
   const first=Math.max(0,idx-2)
   ol.innerHTML=events.slice(first,idx+4).map((e,k)=>'<li '+(k+first===idx?'aria-current="true"':'')+'><time>'+fmt(new Date(e.at*1000).toLocaleTimeString())+'</time> '+fmt((e.layer?'L'+e.layer+' · ':'')+e.text)+'</li>').join('')
  }
  slider.oninput=()=>{stop();show(slider.value/10000)}
  play.onclick=()=>{
   if(timer){stop();return}
   const offset=slider.value>=10000?0:slider.value/10000,t=performance.now()
   play.textContent='Pause replay'
   function tick(now){
    if(!root.isConnected||$('history').hidden){stop();return}
    const p=Math.min(1,offset+(now-t)/30000)
    show(p)
    if(p<1)timer=requestAnimationFrame(tick);else stop()
   }
   timer=requestAnimationFrame(tick)
  }
  show(1)
 }
 async function deletion(j){
  if(!j.id)return await confirmAction('Hide this print attempt?','Printer files and history will be kept.')?{removeLocal:true}:null
  const label=document.createElement('label'),box=document.createElement('input')
  box.type='checkbox';box.disabled=true
  label.style.cssText='display:block;margin-top:1rem;overflow-wrap:anywhere'
  box.style.width='auto'
  const caption=document.createElement('span')
  caption.textContent=' Also delete from printer · No verified upload'
  label.append(box,caption)
  let ticket
  if(j.upload){
   caption.textContent=' Checking printer copy…'
   api('jobs91/'+j.id+'/review-delete',{hash:j.hash,confirmed:true}).then(result=>{
    if(!result.ticket||result.filename!==j.upload)throw Error('Unavailable')
    ticket=result.ticket;box.disabled=false
    caption.textContent=' Also delete from printer · '+j.upload
   }).catch(()=>{caption.textContent=' Also delete from printer · Requires an idle printer and verified copy'})
  }
  const ok=await confirmAction('Permanently delete this job?',(j.name||'This job')+' and its local files will be removed from Slice Studio. Other versions and printer history will stay. Printer files are kept unless selected below.',label)
  return ok?{removeLocal:true,printer:box.checked?ticket:undefined}:null
 }
 async function jobs(){
  const seq=sequence()
  let local
  try{local=await api('jobs')}catch{
   if(current(seq)){
    loading=true;all=[];draw()
    $('historyMsg66').textContent='Could not load jobs. Refresh to try again.'
   }
   return
  }
  if(!current(seq))return
  loading=true;all=combine(local,[]);draw()
  $('historyMsg66').textContent='Loading printer history…'
  try{
   const past=await api('past66')
   if(!current(seq))return
   loading=false;all=combine(local,past);draw();$('historyMsg66').textContent=''
  }catch{if(current(seq))$('historyMsg66').textContent='Printer history unavailable. Refresh to verify print status and enable actions.'}
 }
 $('search66').oninput=draw
 $('filter66').onchange=draw
 jobs.draw=draw
 return jobs
}
