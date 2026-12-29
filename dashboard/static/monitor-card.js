export function legacy67(raw){
 const m=/^(?:([a-z0-9-]+)__)?mcp-([a-f0-9]{32})-(plus4-s([1-4])-v\d+-f\d+-c\d+-([a-f0-9]{32})\.gcode)$/i.exec((raw||'').replace(/^\.cache\//,''))
 return m?{title:(m[1]||'Slice Studio').replaceAll('-',' '),upload:m[2],job:m[5],slot:m[4]}:null
}
export function title67(name){
 return legacy67(name)?.title||(name||'').replace(/^\.cache\//,'').replace(/^MC89-[a-f0-9]{16}-/,'').replace(/\.gcode$/i,'').replaceAll('-',' ')
}

export function createMonitorCard({$,fmt,key,mline,reportError}){
  function identifiers(t){
   if(!t)return ''
   const fields=[['Slice ID',t.job],['Upload ID',t.upload],['Slot',t.slot],['Vendor / material / colour IDs',t.vendor!=null?[t.vendor,t.filament,t.color].join(' / '):null],['SHA-256',t.sha256]]
   return '<details class="track67"><summary>Print identifiers</summary>'+fields.filter(x=>x[1]!=null).map(([k,v])=>'<div><small>'+k+'</small><code>'+fmt(v)+'</code></div>').join('')+'</details>'
  }
  let preview={key:null}
  async function loadPreview(s){
   const id=s.name+'|'+s.jobSize
   if(preview.key===id)return preview.task
   if(preview.url)URL.revokeObjectURL(preview.url)
   const entry=preview={key:id}
   entry.task=(async()=>{
    try{
     let blob
     if(s.tracking){
      const r=await fetch('/api/active-thumbnail?name='+encodeURIComponent(s.name),{headers:{'X-Session':key},cache:'no-store'})
      if(!r.ok){if(entry===preview)preview={key:null};return null}
      blob=await r.blob()
     }else{
      const t=legacy67(s.name)
      if(!t)return null
      const r=await fetch('/api/file/'+t.job+'/output.gcode',{headers:{'X-Session':key}})
      if(!r.ok)return null
      const reader=r.body.getReader(),decoder=new TextDecoder()
      let head=''
      try{while(head.length<524288&&!head.includes('; EXECUTABLE_BLOCK_START')){
       const chunk=await reader.read();if(chunk.done)break
       head+=decoder.decode(chunk.value,{stream:true})
      }}finally{await reader.cancel()}
      const mark=/; thumbnail begin 272x272 \d+/.exec(head)
      if(!mark)return null
      const start=mark.index+mark[0].length,end=head.indexOf('; thumbnail end',start)
      if(end<0)return null
      blob=new Blob([Uint8Array.from(atob(head.slice(start,end).replace(/[;\s]/g,'')),c=>c.charCodeAt(0))],{type:'image/png'})
     }
     if(entry!==preview||!blob.size||blob.type!=='image/png')return null
     entry.url=URL.createObjectURL(blob)
     return entry.url
    }catch{return null}
   })()
   return entry.task
  }
  function estimatedFinish(s,lost){
   const e=s.eta
   if(lost||s.mode==='paused'||s.alerts?.stall||!e||!Number.isFinite(e.finish)){
    const reason=lost?'Waiting for live data':s.mode==='paused'?'Paused':s.alerts?.stall?'Waiting for progress':'Calculating…'
    return mline('Estimated finish',reason)
   }
   const now=new Date(),end=new Date(e.finish*1000)
   const tomorrow=new Date(now);tomorrow.setDate(now.getDate()+1)
   const day=end.toDateString()===now.toDateString()?'':end.toDateString()===tomorrow.toDateString()?'Tomorrow · ':end.toLocaleDateString([],{month:'short',day:'numeric'})+' · '
   const clock=end.toLocaleTimeString([],{hour:'numeric',minute:'2-digit'})
   const left=Math.max(0,Math.ceil(e.remaining/60))
   const remain=left===0?'Finishing':(left>=60?Math.floor(left/60)+'h ':'')+(left%60||left<60?left%60+'m ':'')+'left'
   return '<div class="finish68"><span>Estimated finish<strong>'+fmt(day+clock)+'</strong></span><span>'+fmt(remain)+'<small>'+fmt(e.basis)+'</small></span></div>'
  }
  function renderCard(s,running,lost){
   const card=$('mjob'),t=s.tracking||legacy67(s.name)
   const old=card.querySelector('.track67')?.open
   const line=document.createElement('div')
   line.className='plate67'
   line.innerHTML='<div><small>'+ (lost?'Last known job':running?'Active print':'Print job')+'</small><h2>'+fmt(title67(s.name)||'No active print')+'</h2>'+(t?.slot?'<small>Slot '+fmt(t.slot)+'</small>':'')+'</div>'
   card.querySelector('small')?.remove()
   card.querySelector('h2')?.remove()
   card.prepend(line)
   if(running)line.insertAdjacentHTML("afterend",estimatedFinish(s,lost))
   if(t){card.insertAdjacentHTML('beforeend',identifiers(t));if(old)card.querySelector('.track67').open=true}
   if(!running||!s.name)return
   loadPreview(s).then(url=>{
    if(!line.isConnected||!url)return
    const img=new Image()
    img.alt='Build plate for '+title67(s.name)
    img.onerror=()=>img.remove()
    img.src=url;line.prepend(img)
   }).catch(reportError)
  }
  return {render:renderCard,identifiers}
}
