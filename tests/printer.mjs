import {readFileSync,readdirSync} from 'node:fs'
import {createHash} from 'node:crypto'
import assert from 'node:assert/strict'

const files=new Set(readdirSync('dashboard/static'))
const picture=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=','base64')
const toolpath='; CENTER=150,150\n; POLYGON=[[125,125],[175,175]]\nG90\nM83\n'+[0,1,2].map(i=>[
 '; Z_HEIGHT: '+(i+1)*.2,'; LAYER_HEIGHT: 0.2','; LINE_WIDTH: 0.44','; FEATURE: Outer wall',
 'T'+i%2,'G90','M83','G92 E0','G1 X140 Y140 Z'+(i+1)*.2+' F500',
 'G1 X160 E1 F1200','G2 X160 Y160 I0 J10 E1','G1 X140 E1 F900','G1 Y140 E1','G91','G1 X1 E0.1',
 '; FEATURE: Solid infill','G1 X3 Y2 E1','; EXECUTABLE_BLOCK_END'
].join('\n')).join('\n')
const digest=bytes=>createHash('sha256').update(bytes).digest('hex')
export async function fixture(page){
 const stl=readFileSync('dashboard/static/twist.stl')
 const slots=[1,2,3,4].map(slot=>({slot,brand:'Generic',product:'PLA '+slot,nozzle:210,bed:60,box_material:'PLA Basic',rgb:slot===1?'#11aa33':'#ef7700'}))
 const box={hardware:{profile:'plus4',nozzle:0.4,diameter:1.75,plate:'Textured PEI Plate',revision:1},slots,free:4294967296,live:{1:{match:true,assigned_T0:true},2:{match:false}},library:{PLA:slots[0]},palette:{1:'Blue',2:'Red'}}
 const at=1700000000,id='a'.repeat(32),hash=digest(toolpath)
 const filename='Twist__mcp-'+id+'-plus4-s1-v0-f1-c1-'+id+'.gcode'
 const j={id,family:id,at,name:'Twist cup.stl',filename,hash,model:true,spool:slots[0],warnings:['Invalid T command (TIMELAPSE_TAKE_FRAME).','Wayland: unavailable','Check spool'],bytes:toolpath.length,settings:{walls:3,height:.16,infill:'15%',pattern:'grid'},seconds:1300,grams:18}
 const faces=stl.readUInt32LE(80)
 const multi={runs:[{tool:0,name:'Base',faces:1},{tool:1,name:'Cup',faces:faces-1}],tools:slots.slice(0,2),grams:[4,14],layers:3,changes:2}
 const past={id:'12',at,source:j.id,printed:'01',status:'completed',key91:'c'.repeat(64),original:filename,name:filename,seconds:80,total:91,filament:1000}
 const event={at,kind:'detection',text:'Possible lift',level:'warning'}
 const camera={key:'abc',name:'Cup',ts:at,layer:2,reason:'Lift',warning:true}
 const monitor={online:true,mode:'idle',good:at,history:[past],historyAt:at,events:[event],sensors:[{label:'Feed',status:'Ready'}],temps:[{label:'Nozzle',value:200,target:210}]}
 const vision={status:'Inspect',threshold:.8,streak:2,needed:2,at,enabled:false,graph:{state:'Current',runs:1,examples:[2]},incident:{kind:'lift',at,reason:'Lift',region:[0,0,1,1]}}
 const session='1'.repeat(64),posts=[],gets=[],unexpected=[]
 const state={
  setup:{target:'demo',images:'hub',step:0,revision:1,state:'finished'},
  preferences:{label:'Plus4',refresh:0,revision:1,baseline:'Alerts only'},
  components:{version:'1.3.0',vision:'available',advisor:'pending'},
  health:{mode:'LAN',printer:'Online',connector:'Running',slicer:'Installed',profile:'Present',detector:'Disabled'},
  latest:null,jobs:[j],monitor,vision,rows:[j],past:[past],reject:{},csrf:'test nonce'}
 const routes={
  'fleet/status':{printers:[]},
  box,monitor,vision,channels:{devices:2,mail:true,key:'AAE',last:{event:id,at,title:'Inspection',photo:true}},
  ['review-job/'+id]:{job:j},
  ['jobs91/'+id+'/review-delete']:{filename,ticket:'single-use'},
  ['run/'+past.id]:{job:past,spec:[filename,'PLA'],events:[event],alerts:[{title:'Check',key:id,at}]},
  ['jobs91/run/'+past.key91]:{events:[{at:at-80,kind:'start',text:'Start'},event,{at:at+11,kind:'end',text:'Completed'}],checks:1,photos:[[at,'/api/jobs91/frame/'+past.key91]]},
  ['staged/'+id+'/upload']:{filename,verified:true,sha256:hash,source_sha256:hash,print_started:false,print_queued:false},
  ['staged/'+id+'/map-tools']:{verified:true},
  'approval/list':{files:[filename]},'approval/paused':{filename},'approval/plate':{match:true,at},
  'approval/approve-start':{accepted:true,filename},
  'approval/approve':{armed:true,action:'resume',filename,expires:Date.now()/1000+180},
  'print-control':{message:'Control accepted'},
  learning:{runs:1,labels:0,rows:[{...camera,id:'10',photo:true,score:.9}]},
  'learning/10':{},save:{},assign:{},'channels/automatic':{},'channels/manual':{},
  'channels/subscribe':{status:'Subscription saved'},'channels/unsubscribe':{}
 }
 page.setDefaultTimeout(5000)
 await page.route('**/*',async r=>{
  const req=r.request(),u=new URL(req.url()),path=u.pathname
  const fail=()=>{unexpected.push(path);return r.fulfill({status:404,json:{error:'No fixture'}})}
  if(u.origin!=='https://studio.test')return fail()
  if(path==='/')return r.fulfill({path:'dashboard/static/index.html'})
  if(path==='/static/experience85.json')return r.fulfill({json:{[digest(filename)]:{runs:3,completed:2,errors:1,cancelled:0,strand:1,good:0,lift:2}}})
  if(path.startsWith('/static/')&&files.has(path.slice(8)))return r.fulfill({path:'dashboard/static/'+path.slice(8)})
  if(path==='/push-worker.js')return r.fulfill({path:'dashboard/v61/sw.js'})
  if(path.startsWith('/alerts/'))return r.fulfill({body:picture,contentType:'image/png'})
  if(!path.startsWith('/api/'))return fail()
  const key=path.slice(5),headers=req.headers()
  const post=req.method()==='POST'
  if(headers['x-session']!==session)return fail()
  if(post){
    if(!state.csrf||headers['x-csrftoken']!==state.csrf)return fail()
    const json=headers['content-type']==='application/json'
    posts.push({key,data:json?req.postDataJSON():req.postDataBuffer(),headers,query:u.searchParams})
  }else gets.push(key)
  if(state.reject[key])return r.fulfill({status:400,json:{error:state.reject[key]}})
  const reply=json=>r.fulfill({json})
  if(key==='setup/check'){
    const {action,expected}=req.postDataJSON()
    if(expected!=='Plus4')return r.fulfill({status:409,json:{error:'Wrong printer'}})
    return reply(action==='printer'?{verified:true,managed:state.direct}:{frame:state.snapshot,proof:state.direct?'captured':undefined})
  }
  if(key==='setup/calibrate')return reply({installed:true})
  if(key==='setup'){
    if(post)state.setup={...req.postDataJSON(),revision:state.setup.revision+1}
    return reply(state.setup)
  }
  if(key==='fleet'){
    const id='a'.repeat(32)
    const printer=state.registered ?? {id,label:'Alpha',hostname:'Plus4',origin:'https://studio.test:8766',revision:1,version:0,enabled:false}
    if(post)Object.assign(printer,req.postDataJSON(),{version:1})
    state.registered=printer
    return reply({current:id,managed:true,core:state.core,printers:[printer]})
  }
  if(key==='hardware')return reply({profile:'plus4',revision:post?2:1,digest:'a',options:[{profile:'plus4',diameter:1.75,nozzle:0.4,plate:'Textured PEI Plate',digest:'a'}]})
  if(key==='preferences'){
   if(post)state.preferences={...state.preferences,...req.postDataJSON(),revision:state.preferences.revision+1}
   return reply(state.preferences)
  }
  if(key==='components'){
   if(post){
    const {component}=req.postDataJSON()
    state.components[component]='installed'
    if(component==='vision')state.components.advisor='available'
   }
   return reply(state.components)
  }
  if(key==='health')return reply(state.health)
  if(key==='csrf')return reply({token:state.csrf})
  if(key==='staged/latest')return reply({job:state.latest})
  if(key==='staged-review')return reply({rows:state.rows})
  if(key==='jobs')return reply(state.jobs)
  if(key==='past66')return reply(state.past)
  if(key==='slice')return reply(j)
  if(key==='stage'||key==='multi88/stage'){state.latest={...j,stageAt:at,staged:true};return reply({})}
  if(key==='multi88/import'&&!u.searchParams.has('slots'))return reply({number:2,parts:multi.runs})
  if(['multi88/import','multi88/reslice'].includes(key))return reply({...j,multi})
  if(key==='approval/review')return reply({...posts.at(-1).data,position:[12],token:'review',until:Date.now()/1000+200,fingerprint:{sha256:hash},slot:1,material:'PLA',nozzle:.4,hotend:210,bed:60,cautions:[],...state.review})
  if(key==='detection-feedback')return reply(u.searchParams.has('key')?{image:picture.toString('base64')}:{frames:[camera]})
  if(key.endsWith('/restage')){
   const copy={...j,upload:null,id:'b'.repeat(32),restaged:true,staged:true,at:at+100}
   state.jobs.unshift(copy)
   return reply({id:copy.id})
  }
  if(key.endsWith('/delete')){state.jobs=state.jobs.filter(x=>x.id!==key.split('/')[1]);return reply({})}
  if(/^staged\/[a-f0-9]{32}$/.test(key))return reply({hash,settings:j.settings,staged:!!state.latest,...state.stage})
  if(key.endsWith('/input.stl'))return r.fulfill({body:stl})
  if(key.endsWith('/output.gcode')||key.startsWith('toolpath66/'))return r.fulfill({body:state.gcode??toolpath})
  if(key.endsWith('/project'))return r.fulfill({body:'3mf'})
  if(['snapshot','incident','active-thumbnail','learning/10/photo','jobs91/frame/'+past.key91].includes(key)||key.startsWith('jobs91/thumb/'))return r.fulfill({body:picture,contentType:'image/png'})
  if(Object.hasOwn(routes,key))return reply(routes[key])
  return fail()
 })
 const go=async(query='')=>{
  await page.goto('https://studio.test/'+query+'#'+session)
  if(!query.startsWith('?review'))await page.waitForSelector('#slice:enabled',{state:'attached'})
 }
 const click=async selector=>page.locator(selector).first().click()
 const text=async(selector,needle)=>page.locator(selector).filter({hasText:needle}).first().waitFor({state:'attached'})
 const tab=name=>click('[data-tab="'+name+'"]')
 const show=name=>click('[data-view72="'+name+'"]')
 const submitted=key=>posts.filter(p=>p.key===key)
 const last=key=>{const command=submitted(key).at(-1);assert.ok(command,'Missing '+key);return command.data}
 const printing=mode=>Object.assign(monitor,{mode,name:filename,controlId:id,progress:45,layer:2,layers:3,position:12,elapsed:80,eta:{finish:Date.now()/1000+2400,remaining:2400,basis:'past runs'}})
 return {page,go,click,tab,show,text,last,submitted,gets,unexpected,posts,stl,slots,box,at,id,j,multi,past,filename,picture,monitor,vision,state,routes,printing}
}
