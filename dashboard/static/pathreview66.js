// Read-only QIDI Studio toolpath inspector. No server calls or printer controls.
export function mountToolpath(host,buffer,multi){
 const text=new TextDecoder().decode(buffer)
 const markers=/^[ \t]*;[ \t]*Z_HEIGHT:\s*([\d.]+)/gm
 const layers=[]
 let m
 while((m=markers.exec(text)))layers.push({at:m.index,z:Number(m[1])})
 if(!layers.length){host.textContent='No QIDI layer markers found.';return ()=>{}}
 const header=text.slice(0,layers[0].at)
 const c=header.match(/CENTER=([-\d.]+),([-\d.]+)/)
 const cx=c?+c[1]:152.5,cy=c?+c[2]:152.5
 let span=305
 const poly=header.match(/POLYGON=(\[.*\])/)
 if(poly)try{
  let max=0
  for(const [x,y] of JSON.parse(poly[1]))max=Math.max(max,Math.abs(x-cx),Math.abs(y-cy))
  if(max>1&&max<=160)span=max*2+12
 }catch{}
 // Modal settings are indexed independently so scrubbing does not parse prior layers.
 const mode=/^(M8[23]|G9[01])(?=\s|;|$)/gm
 let relE=false,relXY=false,k=0
 while((m=mode.exec(text))){
  while(k<layers.length&&layers[k].at<m.index)Object.assign(layers[k++],{relE,relXY})
  if(m[1][0]==='M')relE=m[1]==='M83'
  else relXY=m[1]==='G91'
 }
 while(k<layers.length)Object.assign(layers[k++],{relE,relXY})
 if(multi){
  let i=0,tool=0
  for(const token of text.matchAll(/^T([0-3])\s*$/gm)){
   while(i<layers.length&&layers[i].at<token.index)layers[i++].tool=tool
   tool=+token[1]
  }
  while(i<layers.length)layers[i++].tool=tool
 }
 const panel=document.createElement('div')
 panel.className='qr66'
 panel.innerHTML=`<style>
 .qr66{box-sizing:border-box;max-width:100%;padding:12px;background:#fcfaf4;color:#254136;border:1px solid #d6ddcf;border-radius:14px;font:14px/1.4 system-ui,sans-serif}
 .qr66 .qrow{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
 .qr66 .qctrl{display:flex;align-items:center;gap:10px;margin:8px 0}
 .qr66 canvas{display:block;width:min(100%,440px);height:auto;aspect-ratio:1;margin:10px auto;border-radius:10px;background:#f1efe6;position:static}
 .qr66 button{cursor:pointer;min-height:34px;min-width:36px;padding:6px 10px;line-height:1.2;border-radius:9px;border:1px solid #c3cfc2;background:#fff;color:#2c493d;font:600 13px system-ui;white-space:normal;width:auto}
 .qr66 button[aria-pressed=true]{background:#305544;color:#fff}.qr66 button:disabled{opacity:.4;cursor:default}
 .qr66 input[type=range]{min-width:0;width:100%;flex:1;margin:0;accent-color:#436a54;padding:0;border:0;box-shadow:none;height:32px}
 .qr66 .qkey{display:flex;gap:5px 14px;flex-wrap:wrap;font-size:12px}.qr66 .qkey i{display:inline-block;width:9px;height:9px;border-radius:3px;margin-right:5px}
 .qr66 .qnote{font-size:12px;color:#536759;margin-top:7px;display:block}
 </style><div class="qrow"><strong>Layer preview</strong><button type="button" aria-pressed="false">Stamp underside</button></div>
 <canvas width="1100" height="1100" aria-label="Extrusion paths"></canvas>
 <div class="qrow"><b></b><span class="qspeed"></span></div>
 <div class="qctrl"><button type="button" aria-label="Previous layer">−</button><input aria-label="Layer number" type="range" min="1" max="${layers.length}" value="1" step="1"><button type="button" aria-label="Next layer">+</button></div>
 <div class="qkey"><span><i style="background:#174a3c"></i>Outer</span><span><i style="background:#608f75"></i>Inner</span><span><i style="background:#bf8545"></i>Solid</span><span><i style="background:#5583a0"></i>Infill</span><span><i style="background:#a26078"></i>Other</span></div>
 <span class="qnote"></span>`
 host.replaceChildren(panel)
 const canvas=panel.querySelector('canvas'),ctx=canvas.getContext('2d')
 const [stamp,prev,next]=panel.querySelectorAll('button'),slider=panel.querySelector('input')
 let index=0,detail=false,frame=0
 function draw(){
  frame=0
  const layer=layers[index]
  const scale=canvas.width/(detail?68:span)
  ctx.resetTransform();ctx.clearRect(0,0,canvas.width,canvas.height)
  ctx.translate(canvas.width/2,canvas.height/2);ctx.scale(scale,detail?scale:-scale);ctx.translate(-cx,-cy)
  ctx.lineWidth=.8/scale;ctx.strokeStyle='#deded1';ctx.beginPath()
  for(let t=-160;t<=160;t+=detail?5:10){
   ctx.moveTo(cx+t,cy-160);ctx.lineTo(cx+t,cy+160);ctx.moveTo(cx-160,cy+t);ctx.lineTo(cx+160,cy+t)
  }
  ctx.stroke()
  ctx.lineJoin=ctx.lineCap='round'
  const rows=text.slice(layer.at,layers[index+1]?.at??text.length).split('\n')
  let x=NaN,y=NaN,e=0,f=0,w=.44,color='#a26078',min=Infinity,max=0,paths=0
  let {relE,relXY,tool}=layer
  const prior=text.slice(Math.max(0,layer.at-4096),layer.at)
  for(const p of prior.matchAll(/^G[0-3]\s+([^;\r\n]*)/gm)){
   for(const v of p[1].matchAll(/([XYF])(-?[\d.]+)/g)){
    if(v[1]==='X')x=+v[2];if(v[1]==='Y')y=+v[2];if(v[1]==='F')f=+v[2]
   }
  }
  for(let line of rows){
   line=line.trim()
   if(multi&&/^T[0-3]$/.test(line)){tool=+line[1];continue}
   if(line.startsWith('; FEATURE:')){
    const feature=line.slice(10).trim()
    color=/outer wall/i.test(feature)?'#174a3c':/inner wall/i.test(feature)?'#608f75':/solid|surface|bridge/i.test(feature)?'#bf8545':/infill/i.test(feature)?'#5583a0':'#a26078'
    continue
   }
   if(line.startsWith('; LINE_WIDTH:')){w=parseFloat(line.slice(13))||.44;continue}
   if(line.startsWith('; EXECUTABLE_BLOCK_END'))break
   const command=line.split(/[\s;]/,1)[0]
   if(command==='M83'||command==='M82'){relE=command==='M83';continue}
   if(command==='G90'||command==='G91'){relXY=command==='G91';continue}
   if(!/^(G[0-3]|G92)$/.test(command))continue
   const arg={}
   for(const a of line.split(';',1)[0].matchAll(/([XYIJEF])([+-]?(?:\d+\.?\d*|\.\d+))/g))arg[a[1]]=+a[2]
   if(command==='G92'){e=arg.E??e;x=arg.X??x;y=arg.Y??y;continue}
   const ox=x,oy=y,arc=command==='G2'||command==='G3'
   if(arg.X!=null)x=(relXY?x:0)+arg.X
   if(arg.Y!=null)y=(relXY?y:0)+arg.Y
   f=arg.F??f
   const de=arg.E==null?0:relE?arg.E:arg.E-e
   e+=de
   if(!(de>0)||!Number.isFinite(ox+oy+x+y)||(!arc&&ox===x&&oy===y))continue
   if(f>0){min=Math.min(min,f);max=Math.max(max,f)}
   ctx.beginPath();ctx.moveTo(ox,oy)
   if(arc&&(arg.I||arg.J)){
    const a=ox+(arg.I||0),b=oy+(arg.J||0),r=Math.hypot(ox-a,oy-b)
    const start=Math.atan2(oy-b,ox-a),cw=command==='G2'
    const end=ox===x&&oy===y?start+(cw?-2:2)*Math.PI:Math.atan2(y-b,x-a)
    ctx.arc(a,b,r,start,end,cw)
   }else ctx.lineTo(x,y)
   ctx.lineWidth=Math.min(3,Math.max(.08,w));ctx.strokeStyle=multi?.tools[tool]?.rgb||color;ctx.stroke();paths++
  }
  panel.querySelector('b').textContent='Layer '+(index+1)+' / '+layers.length+' · Z '+layer.z+' mm'
  panel.querySelector('.qspeed').textContent=max?(min===max?'':Math.round(min/60)+'–')+Math.round(max/60)+' mm/s':''
  panel.querySelector('.qnote').textContent=(detail?'Bottom view · Center 68 mm · 5 mm grid. ':'Top view · 10 mm grid. ')+paths.toLocaleString()+' extrusion moves in layer. Travel hidden.'
  stamp.setAttribute('aria-pressed',String(detail))
  slider.value=String(index+1);prev.disabled=index===0;next.disabled=index===layers.length-1
 }
 function select(n){index=Math.max(0,Math.min(layers.length-1,n));if(!frame)frame=requestAnimationFrame(draw)}
 let saved=0
 stamp.onclick=()=>{if(!detail)saved=index;detail=!detail;select(detail?0:saved)}
 slider.oninput=()=>select(+slider.value-1)
 prev.onclick=()=>select(index-1);next.onclick=()=>select(index+1)
 if(multi){
   panel.querySelector('.qkey').textContent=multi.tools.map((s,i)=>'T'+i+' · Slot '+s.slot+' · '+s.rgb).join('    /    ')
   panel.querySelector('canvas').style.background='#908f92'
 }
 draw()
 return ()=>{cancelAnimationFrame(frame);panel.remove()}
}
