import * as T from './three.js'
import {OrbitControls} from './OrbitControls.js'
import {STLLoader} from './STLLoader.js'
export function setup(canvas){
 const renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true})
 renderer.setPixelRatio(Math.min(devicePixelRatio,2))
 const scene=new T.Scene(),camera=new T.PerspectiveCamera(34,1,.01,6000),controls=new OrbitControls(camera,canvas)
 controls.enablePan=false
 const key=new T.DirectionalLight(0xfff7e9,2.25),rim=new T.DirectionalLight(0xcadfff,1.65)
 key.position.set(4,6,5);rim.position.set(-3,4,-3)
 scene.add(key,rim,new T.HemisphereLight(0xf5faff,0xa2a9b8,1.5))
 const grid=new T.GridHelper(500,50,0xa0adbb,0xb9c4cf)
 grid.material.transparent=true;grid.material.opacity=.57;scene.add(grid)
 const material=new T.MeshStandardMaterial({side:T.DoubleSide,roughness:.58,metalness:.06})
 const shade=document.createElement('canvas');shade.width=shade.height=128
 const ctx=shade.getContext('2d'),g=ctx.createRadialGradient(64,64,20,64,64,64)
 g.addColorStop(0,'#19273770');g.addColorStop(1,'#19273700');ctx.fillStyle=g;ctx.fillRect(0,0,128,128)
 const plane=new T.Mesh(new T.PlaneGeometry(1,1),new T.MeshBasicMaterial({map:new T.CanvasTexture(shade),transparent:true,depthWrite:false}))
 plane.rotation.x=-Math.PI/2;scene.add(plane)
 let mesh,scale=80
 function draw(){renderer.render(scene,camera)}
 function reset(){
   const d=scale*Math.max(2.72,2.65/camera.aspect)
   camera.position.set(d*.57,d*.43,d*.75);controls.target.set(0,0,0)
   controls.minDistance=scale*.8;controls.maxDistance=scale*6;controls.maxPolarAngle=Math.PI*.97
   controls.update();draw()
 }
 controls.addEventListener('change',draw)
 new ResizeObserver(()=>{let {clientWidth:w,clientHeight:h}=canvas;if(!w||!h)return;renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();reset()}).observe(canvas)
 return {reset,color(c){if(!material.vertexColors)material.color.set(c);draw()},load(buf,m){
    const geo=new STLLoader().parse(buf);geo.computeBoundingBox()
    const size=geo.boundingBox.getSize(new T.Vector3()),dims=size.toArray()
    if(!dims.every((n,i)=>Number.isFinite(n)&&n>0&&n<=[305,305,280][i]))throw Error('Check STL units and dimensions. Expected millimetres within 305 × 305 × 280.')
    if(mesh){scene.remove(mesh);mesh.geometry.dispose()}
    material.vertexColors=!!m;material.needsUpdate=true
    if(m){
      const rgb=new Float32Array(geo.attributes.position.count*3)
      let start=0
      for(const part of m.runs){
        const c=new T.Color(m.tools[part.tool].rgb)
        const end=start+part.faces*9
        if(end>rgb.length)throw Error('Part geometry mismatch')
        for(;start<end;start+=3)c.toArray(rgb,start)
      }
      if(start!==rgb.length)throw Error('Incomplete assembly')
      geo.setAttribute('color',new T.BufferAttribute(rgb,3));material.color.set(0xffffff)
    }
    geo.center();geo.rotateX(-Math.PI/2);geo.computeVertexNormals()
    mesh=new T.Mesh(geo,material);scene.add(mesh);scale=Math.max(...dims)
    grid.position.y=-size.z/2;grid.scale.setScalar(scale/66)
    plane.position.y=grid.position.y+.002;plane.scale.set(size.x*1.7,size.y*1.7,1)
    reset()
    return dims.map(x=>+x.toFixed(1)).join(' × ')
 }}
}
