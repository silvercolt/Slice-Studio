self.addEventListener('install',e=>e.waitUntil(self.skipWaiting()))
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()))
async function receipt(text){
 try{
  const c=await caches.open('plus4-status')
  await c.put('/last-push-status',new Response(JSON.stringify({text,at:Date.now()})))
 }catch{}
}
self.addEventListener('push',e=>e.waitUntil((async()=>{
 await receipt('Push received')
 try{
  const data=e.data.json()
  const path=/^[a-f0-9]{32}$/.test(data.event)?'/alerts/'+data.event:null
  const opts={body:data.body,tag:'qidi-'+(data.event||data.title),data:{path}}
  if(path){
   try{
    const r=await fetch(path+'/photo.jpg',{credentials:'same-origin',cache:'no-store',signal:AbortSignal.timeout(3500)})
    if(r.ok&&r.headers.get('content-type')==='image/jpeg'){
     const b=await r.blob()
     opts.image=await new Promise((resolve,reject)=>{const f=new FileReader();f.onload=()=>resolve(f.result);f.onerror=reject;f.readAsDataURL(b)})
    }
   }catch{}
  }
  try{await self.registration.showNotification(data.title,opts)}
  catch(err){if(!opts.image)throw err;delete opts.image;await self.registration.showNotification(data.title,opts)}
  await receipt('Push received. Browser accepted display request')
 }catch(err){await receipt('Push received. Display failed ('+err.name+')')}
})()))
self.addEventListener('notificationclick',e=>{
 e.notification.close()
 e.waitUntil(self.clients.openWindow(e.notification.data?.path||'/?monitor'))
})
