import test from 'node:test'
import assert from 'node:assert/strict'

test('worker routes notification clicks only to known event ids and records display failures',async()=>{
 const handlers={},receipts=[],opened=[],shown=[]
 globalThis.self={
   addEventListener(name,fn){handlers[name]=fn},
   skipWaiting:async()=>true,
   clients:{claim:async()=>true,openWindow:async url=>opened.push(url)},
   registration:{async showNotification(title,opts){shown.push({title,...opts})}}
 }
 globalThis.caches={async open(){return {async put(url,r){receipts.push((await r.json()).text)}}}}
 globalThis.fetch=async url=>{assert.match(url,/^\/alerts\/[a-f0-9]{32}\/photo.jpg$/);return new Response('',{status:404})}
 await import('../dashboard/v61/sw.js')
 const fire=(type,data={})=>new Promise(resolve=>handlers[type]({...data,waitUntil:resolve}))
 assert.equal(await fire('install'),true)
 assert.equal(await fire('activate'),true)
 for(const event of ['a'.repeat(32),'../elsewhere']){
   await fire('push',{data:{json:()=>({event,title:'Paused',body:'Check printer'})}})
   const notification=shown.at(-1)
   assert.equal(notification.body,'Check printer')
   await fire('notificationclick',{notification:{...notification,close(){}}})
 }
 assert.deepEqual(opened,['/alerts/'+'a'.repeat(32),'/?monitor'])
 assert.match(receipts.at(-1),/accepted/)
 await fire('push',{data:null})
 assert.match(receipts.at(-1),/failed/)
})
