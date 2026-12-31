import assert from 'node:assert/strict'

export async function chatAccess({page,go,state,text,click,last,routes}){
 const printer='a'.repeat(32)
 state.registered={id:printer,label:'Example',enabled:true,hostname:'example',revision:1,version:1}
 const entry={client:'Desktop',scope:'read',grant:'b'.repeat(32),paired:false,expires:2000000000}
 routes['chat/access']={clients:[entry]}
 await go()
 await click('#preferences summary')
 await click('#openSettings')
 await text('#chatTarget','Example')
 await page.fill('#chatClient','Desktop')
 await page.fill('#chatCode','c'.repeat(64))
 await click('#chatPair')
 await text('#chatClients','Awaiting client')
 assert.deepEqual(last('chat/access'),{printer,client:'Desktop',scope:'read',code:'c'.repeat(64)})
 assert.equal(await page.inputValue('#chatCode'),'')
 entry.paired=true
 await click('#chatRefresh')
 await text('#chatClients','Connected')
 routes['chat/access']={clients:[]}
 await click('#chatClients button')
 await text('#chatMessage','No clients')
 assert.deepEqual(last('chat/access'),{revoke:entry.grant})
 state.reject['chat/access']='Try again'
 await page.check('#chatPrepare')
 await click('#chatPair')
 await text('#chatMessage','Try again')
 assert.equal(last('chat/access').scope,'prepare')
 assert.ok(!await page.isChecked('#chatPrepare'))
}
