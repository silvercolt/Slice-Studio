import * as T from './three.js'
import {OrbitControls} from './OrbitControls.js'

// Read bounded chunks, yielding between batches. Preserve the machine state even
// on skipped layers. For QIDI/Orca the visible shell is enough to show the part.
export function mountToolmodel(host,buffer){
 const bytes=typeof buffer==='string'?new TextEncoder().encode(buffer):new Uint8Array(buffer.buffer||buffer,buffer.byteOffset||0,buffer.byteLength)
 const limit=260000,step=Math.max(1,Math.ceil(bytes.length/11000000))
 const data=new Float32Array(Math.min(limit,Math.ceil(bytes.length/4))*7)
 const wrap=document.createElement('div'),label=document.createElement('span'),reset=document.createElement('button')
 wrap.style.cssText='position:absolute;inset:0;overflow:hidden;background:#eee9df;color:#45362d'
 const prev=host.style.position
 if(getComputedStyle(host).position==='static')host.style.position='relative'
 label.style.cssText='position:absolute;left:12px;top:12px;font:600 12px system-ui;background:#fffcf4ec;color:#4b392c;border-radius:8px;padding:7px 10px;pointer-events:none;max-width:70%'
 reset.style.cssText='position:absolute;bottom:12px;right:12px;background:#fffcf4;color:#49372d;font:600 12px system-ui;border:1px solid #cbbcab;border-radius:16px;padding:6px 12px;cursor:pointer'
 reset.type='button';reset.textContent='Reset view';reset.hidden=true
 wrap.append(label,reset);host.append(wrap)
 let dead=false,timer,renderer,controls,geo,mat,observer
 const decoder=new TextDecoder(),head=decoder.decode(bytes.subarray(0,65536))
 const custom=/;\s*FEATURE:\s*Custom/i.test(head)
 let x=0,y=0,z=0,e=0,rel=false,erel=false,layer=0,lh=.2,width=.44,wall=true,skin=false
 let count=0,seen=0,offset=0
 const min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity]
 function add(a,b,h,u,v,w){
  if(Math.hypot(u-a,v-b)<.001||Math.max(Math.abs(a),Math.abs(b),Math.abs(h),Math.abs(u),Math.abs(v),Math.abs(w))>1000)return
  const tall=skin?lh:Math.min(lh*step,w||lh)
  min[0]=Math.min(min[0],a,u);min[1]=Math.min(min[1],b,v);min[2]=Math.min(min[2],h-tall)
  max[0]=Math.max(max[0],a,u);max[1]=Math.max(max[1],b,v);max[2]=Math.max(max[2],w)
  const cap=data.length/7
  seen++
  const id=seen<=cap?count++:Math.floor(Math.random()*seen)
  if(id>=cap)return
  const i=id*7
  data[i]=a;data[i+1]=b;data[i+2]=u;data[i+3]=v;data[i+4]=w;data[i+5]=tall;data[i+6]=width
 }
 const word=/([XYZEIJR])([-+]?(?:\d+\.?\d*|\.\d+))/gi
 function parse(s){
  s=s.trim()
  if(s[0]===';'){
   if(/^;\s*(?:FEATURE|TYPE):/i.test(s)){
    skin=/surface|top solid|bottom solid|bridge/i.test(s)
    wall=skin||/outer wall|external perimeter|overhang wall|wall-outer/i.test(s)
   }else if(/^;\s*(?:CHANGE_LAYER|LAYER_CHANGE|LAYER:)/i.test(s))layer++
   else if(s.startsWith('; LAYER_HEIGHT:'))lh=Math.max(.04,Math.min(1,Number.parseFloat(s.slice(15))||.2))
   else if(s.startsWith('; LINE_WIDTH:'))width=Math.max(.12,Math.min(2,Number.parseFloat(s.slice(13))||.44))
   return
  }
  if(!/^[GM]/i.test(s))return
  const cmd=/^([GM])(\d+)/i.exec(s)
  if(!cmd)return
  const n=+cmd[2]
  if(cmd[1].toUpperCase()==='M'){if(n===82||n===83)erel=n===83;return}
  if(n===90||n===91){rel=n===91;return}
  if(n>3&&n!==92)return
  const semi=s.indexOf(';');if(semi>=0)s=s.slice(0,semi)
  let a=x,b=y,h=z,E=e,i=0,j=0,r=0,t
  const inc=rel&&n!==92
  while((t=word.exec(s))){
   const v=+t[2]
   switch(t[1].toUpperCase()){
    case 'X':a=v+(inc?x:0);break
    case 'Y':b=v+(inc?y:0);break
    case 'Z':h=v+(inc?z:0);break
    case 'E':E=v+(erel&&n!==92?e:0);break
    case 'I':i=v;break
    case 'J':j=v;break
    case 'R':r=v;break
   }
  }
  if(n!==92&&E>e+1e-8&&wall&&(skin||layer%step===0||layer===1)&&(!custom||layer>0)){
   const dx=a-x,dy=b-y,L=Math.hypot(dx,dy)
   if(n>=2&&r&&L>0){
    const k=Math.sqrt(Math.max(0,r*r-L*L/4))/L*(n===2?-1:1)*Math.sign(r)
    i=dx/2-dy*k;j=dy/2+dx*k
   }
   if(n>=2&&(i||j)){
    const radius=Math.hypot(i,j),start=Math.atan2(-j,-i)
    let sweep=Math.atan2(dy-j,dx-i)-start
    if(n===2&&sweep>=0)sweep-=2*Math.PI
    if(n===3&&sweep<=0)sweep+=2*Math.PI
    const N=Math.min(96,Math.max(1,Math.ceil(Math.abs(sweep)*Math.sqrt(radius*2))))
    let u=x,v=y
    for(let q=1;q<=N;q++){
     const angle=start+sweep*q/N,A=q===N?a:x+i+radius*Math.cos(angle),B=q===N?b:y+j+radius*Math.sin(angle)
     add(u,v,z,A,B,h);u=A;v=B
    }
   }else add(x,y,z,a,b,h)
  }
  x=a;y=b;z=h;e=E
 }
 function show(){
  if(!count){label.textContent='No printable paths found';return}
  label.textContent='3D toolpath · approximate'
  const scene=new T.Scene(),cam=new T.PerspectiveCamera(33,1,.01,10000)
  renderer=new T.WebGLRenderer({antialias:true,alpha:true})
  renderer.setPixelRatio(Math.min(devicePixelRatio,1.6))
  const canvas=renderer.domElement
  canvas.style.cssText='display:block;width:100%;height:100%;touch-action:none;cursor:grab'
  wrap.prepend(canvas)
  controls=new OrbitControls(cam,canvas);controls.enablePan=false
  const center=min.map((a,i)=>(a+max[i])/2),diag=Math.max(1,Math.hypot(...max.map((a,i)=>a-min[i])))
  geo=new T.BoxGeometry();mat=new T.MeshStandardMaterial({color:0x996744,roughness:.8})
  const mesh=new T.InstancedMesh(geo,mat,count),obj=new T.Object3D()
  for(let k=0;k<count;k++){
   const i=k*7,dx=data[i+2]-data[i],dy=data[i+3]-data[i+1]
   obj.position.set(data[i]+dx/2-center[0],data[i+4]-data[i+5]/2-center[2],center[1]-data[i+1]-dy/2)
   obj.rotation.y=Math.atan2(dy,dx)
   obj.scale.set(Math.hypot(dx,dy)+data[i+6]*.64,data[i+5]*1.04,data[i+6]*1.06)
   obj.updateMatrix();mesh.setMatrixAt(k,obj.matrix)
  }
  mesh.frustumCulled=false
  const key=new T.DirectionalLight(0xfff3dd,2.4),fill=new T.DirectionalLight(0xfff8ec,1.3)
  key.position.set(-5,7,4);fill.position.set(5,2,-4)
  scene.add(mesh,key,fill,new T.HemisphereLight(0xfffcf8,0xc0a38a,1.5))
  function draw(){if(!dead)renderer.render(scene,cam)}
  function home(){
   const distance=diag*1.91/Math.min(1,cam.aspect)
   controls.minDistance=diag*.25;controls.maxDistance=distance*5
   cam.position.set(-.54,.57,1).normalize().multiplyScalar(distance);controls.update();draw()
  }
  controls.addEventListener('change',draw)
  reset.hidden=false;reset.onclick=home
  observer=new ResizeObserver(()=>{
   const w=wrap.clientWidth,h=wrap.clientHeight
   if(!w||!h||dead)return
   renderer.setSize(w,h,false);cam.aspect=w/h;cam.updateProjectionMatrix();home()
  })
  observer.observe(wrap)
  wrap._release=()=>mesh.dispose()
 }
 function batch(){
  if(dead)return
  try{
   let end=Math.min(bytes.length,offset+384*1024)
   while(end<bytes.length&&bytes[end-1]!==10&&end-offset<512*1024)end++
   const lines=decoder.decode(bytes.subarray(offset,end)).split('\n')
   for(let line of lines)if(line.length<4096)parse(line)
   offset=end
   if(end<bytes.length){
    label.textContent='Building 3D toolpath · '+Math.floor(100*offset/bytes.length)+'%'
    timer=setTimeout(batch,0)
   }else show()
  }catch{label.textContent='3D preview unavailable'}
 }
 timer=setTimeout(batch,0);
 return ()=>{dead=true;clearTimeout(timer);observer?.disconnect();controls?.dispose();wrap._release?.();geo?.dispose();mat?.dispose();renderer?.dispose();renderer?.forceContextLoss();wrap.remove();host.style.position=prev;};
}
