import {structures} from './structures.js';
import * as T from 'three';
import {coupe} from './coupe.js';
import {xyz,road,atmosphere,streets,lane,speed,distance,steering,cover,R} from './road.js';
import {ink,paper,ice,gold,soft,write,box,spot,stroke,layer,darken,tag,final,sm,sat,mix} from './type.js';
import {PrintPass} from './fields/materials.js';
import audio from '../assets/pulse.json' with {type:'json'};
import scenes from '../assets/shots.json' with {type:'json'};
const PI=Math.PI,V=(x,y,z)=>new T.Vector3(x,y,z);
function rain(){
 const n=3100,seed=[],positions=[];
 let v=8832;const rand=()=>{v=(Math.imul(v,1664525)+1013904223)>>>0;return v/4294967296};
 for(let i=0;i<n;i++){
  const x=rand(),y=rand(),z=rand();
  for(let j=0;j<2;j++){positions.push(j,0,0);seed.push(x,y,z)}
 }
 const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(positions,3));g.setAttribute('seed',new T.Float32BufferAttribute(seed,3));
 const mat=new T.ShaderMaterial({
  uniforms:{sec:{value:0},dist:{value:0},velocity:{value:0},fade:{value:0}},
  vertexShader:`
   attribute vec3 seed;
   uniform float dist,sec,velocity,fade;
   varying float alpha;
   void main(){
    vec3 q=fract(seed+vec3(sec*.057,-sec*.78,dist/38.));
    vec3 p=q*vec3(25.,15.,38.)-vec3(12.5,.4,16.);
    p+=position.x*vec3(.024,-.104-seed.z*.16,velocity*.009);
    vec4 m=modelViewMatrix*vec4(p,1.);
    alpha=fade*(1.-position.x*.91)*smoothstep(.1,3.,p.y)*smoothstep(.52,2.,-m.z)*(.15+.117*seed.z);
    gl_Position=projectionMatrix*m;
   }`,fragmentShader:`varying float alpha;void main(){gl_FragColor=vec4(.61,.759,1.,alpha);}`,
  transparent:true,depthWrite:false,blending:T.AdditiveBlending
 });
 const lines=new T.LineSegments(g,mat);lines.frustumCulled=false;
 const density=740;const sizes=[];for(let i=0;i<density;i++)sizes.push(rand(),rand(),rand());
 const drops=new T.BufferGeometry();drops.setAttribute('position',new T.Float32BufferAttribute(sizes,3));
 const spray=new T.Points(drops,new T.ShaderMaterial({uniforms:mat.uniforms,
  vertexShader:`uniform float sec,dist,velocity,fade;varying float a;
   void main(){
    float k=fract(position.x+sec*(1.49+.36*position.z));
    float radius=.93+(position.y-.42)*(.14+k*.62);
    vec3 pt=vec3(position.z>.5?radius:-radius,.035+4.*k*(1.-k)*(.08+.26*position.y),1.62+3.64*k);
    vec4 m=modelViewMatrix*vec4(pt,1.);
    a=fade*min(1.,velocity/28.)*(1.-k)*.17;
    gl_Position=projectionMatrix*m;gl_PointSize=min(22.,(11.+33.*position.x)/max(.33,-m.z));
   }`,
  fragmentShader:`varying float a;void main(){float r=length(gl_PointCoord-.5);gl_FragColor=vec4(.77,.59,.88,a*(1.-smoothstep(.1,.51,r)));}`,
  transparent:true,depthWrite:false,blending:T.AdditiveBlending}));
 spray.frustumCulled=false;
 return {lines,spray,step(t,d,k){let u=mat.uniforms;u.sec.value=t;u.dist.value=d;u.fade.value=1-cover(d);u.velocity.value=k}}
}
function transit(scene){
 const train=new T.Group(),mats=['#6c7686','#092130','#c93327','#7edaff','#ffdf8d'].map(c=>new T.MeshBasicMaterial({color:c}));
 const coaches=[];const data=[];
 function add(g,x,y,z,w,h,l,i){const b=new T.Mesh(new T.BoxGeometry(w,h,l),mats[i]);g.add(b);b.position.set(x,y,z)}
 for(let i=0;i<5;i++){
  let g=new T.Group();coaches.push(g);train.add(g);
  add(g,0,1.1,0,2.76,2.2,10.74,0);add(g,0,1.34,0,2.82,.93,10.74,1);add(g,0,.62,0,2.91,.36,10.81,2);
  add(g,0,2.34,0,2.1,.3,5.1,1);
  for(let s of [-1,1])for(let j=0;j<7;j++)add(g,s*1.416,1.36,(j-3)*1.5,.03,.65,1.19,j%3===0?4:3);
 }
 scene.add(train);
 return (t,d)=>{
  train.visible=t>17.3&&t<25.;
  if(train.visible)coaches.forEach((m,i)=>{
   const s=distance(24)-89+(21.88-t)*19.88+i*11.02,off=s-distance(24);
   m.position.copy(xyz(s,-11.2+13.05*sm(-108,-31,off),9.94));m.rotation.y=s/R-.09
  })
 }
}
const keys=[
 [[-4.65,1.19,-6.65],[-2.27,.68,-5.12],[0,.59,-.2],[0,.54,-.64],37,42,-.037,.029],
 [[-2.31,.48,-2.11],[-3.62,.584,.98],[-.97,.371,-1.39],[-.62,.58,-.81],43,38,.052,-.045],
 [[-.73,.623,4.69],[1.27,1.22,6.43],[0,.43,.6],[0,.6,-.91],54,45,0,-.034],
 [[-6.17,1.22,3.61],[-5.37,.865,-3.526],[0,.68,.5],[0,.65,-.38],43,44,-.047,.008],
 [[-2.23,10.92,4.58],[2.13,15.84,3.15],[0,.114,-.22],[0,.018,-1.55],44,46,.18,-.28],
 [[2.681,1.371,-6.145],[-2.632,.631,-5.172],[0,.51,-.24],[0,.743,-.47],42,47,0,.023],
 [[1.45,1.147,5.348],[-1.67,1.224,6.77],[0,.55,0],[0,.57,-1.43],48,56,-.011,.041],
 [[.087,1.14,-.773],[0,1.016,-.883],[.32,.77,-12.7],[.47,.89,-17.41],62,71,.025,-.018],
 [[-2.22,.76,4.99],[-3.78,1.54,3.03],[0,.55,.48],[0,.714,.62],51,49,-.027,.064],
 [[4.55,3.275,5.866],[4.77,8.013,9.34],[0,.58,.07],[0,.23,-4.2],47,48,.065,-.145],
 [[2.16,1.826,7.375],[-1.92,.754,5.06],[0,.47,-.82],[0,.54,.33],47,42,.016,.036],
 [[-1.92,.754,5.06],[.44,5.91,27.17],[0,.54,.33],[0,1.4,-3.45],42,56,.036,0]
];
export async function ride(r){
 const scene=new T.Scene(),cam=new T.PerspectiveCamera(47,16/9,.052,1140),post=new PrintPass(2);
 const env=atmosphere(),paving=road(),auto=coupe(),city=streets(scene),drops=rain(),rail=transit(scene);
 structures(scene);scene.background=new T.Color('#090820');scene.fog=new T.FogExp2(0x342e57,.01235);
 scene.add(env.sky,paving.floor,auto.root,drops.lines);auto.root.add(drops.spray);
 let tris=0;scene.traverse(m=>{if(m.isMesh)tris+=(m.geometry.index?m.geometry.index.count:m.geometry.attributes.position.count)/3*(m.count??1)});
 window.geometry={objects:city.objects,triangles:Math.round(tris)};
 return function frame(c,t){
  const w=c.canvas.width,h=c.canvas.height;
  if(r.domElement.width!==w||r.domElement.height!==h)r.setSize(w,h,false);
  const d=distance(t),u=lane(t),theta=d/R,vel=speed(t),turn=steering(t),roll=-(steering(t+.08)-steering(t-.08))*.512;
  const samples=audio.samples,i=Math.min(samples.length-1,Math.round(t*60));
  const [bass,hat,flux,beat]=samples[i];
  city.step(t,bass);paving.update(t,d,u,beat);rail(t,d);
  auto.root.position.copy(xyz(d,u,0));auto.root.rotation.y=theta+turn;
  auto.animate(t,d,vel,turn,roll);
  drops.lines.position.copy(xyz(d,0,0));drops.lines.rotation.y=theta;drops.step(t,d,vel);
  const shots=scenes.night.shots,n=Math.max(0,shots.findIndex(a=>t<a[1])),s=shots[n];
  const [p1,p2,f1,f2,fa,fb,r1,r2]=keys[n],tt=(t-s[0])/(s[1]-s[0]);
  const k=.59*sm(0,1,tt)+.41*tt;
  function place(a,b){
   const pt=V(...a).lerp(V(...b),k);pt.y+=.0029*Math.sin(13.3*t)*vel/30;
   return pt.applyAxisAngle(V(0,1,0),theta+turn).add(auto.root.position)
  }
  cam.position.copy(place(p1,p2));cam.fov=mix(fa,fb,k)+.74*bass+.21*beat;
  cam.lookAt(place(f1,f2));cam.rotateZ(mix(r1,r2,k)+.003*beat);
  cam.updateProjectionMatrix();env.sky.position.copy(cam.position);env.uniforms.clock.value=t;
  post.begin(r,w,h);r.render(scene,cam);post.finish(r,0,.43+bass*.065);
  c.drawImage(r.domElement,0,0,1920,1080);
  if(window.clean)return;
  // Title, subtle film matte, and a spectral meter derived from the original master.
  darken(c,0,0,1920,180,'#030519',.27);darken(c,0,1080,1920,-212,'#010418',.47);
  box(c,0,0,1920,55,'#03050d');box(c,0,1025,1920,55,'#03050d');
  const open=sm(.14,1.09,t)*(1-sm(3.455,3.98,t)),end=sm(46.07,46.78,t);
  layer(c,open,()=>{
    darken(c,0,1025,1920,-419,'#080520',.61);
    write(c,'T E L E I O N    L A B S    /    A F T E R    H O U R S',86,775,22,ice,650,'mono');
    write(c,'NIGHTLINE',79,934,173,paper,900,'bold','left',3.6);
    box(c,89,957,555*open,5,'#e63e50')
  });
  layer(c,sm(4,4.34,t)*(1-end),()=>{
   write(c,'N L    /    0 1 7',55,36,18,'#d9e8f2',600,'mono');
   for(let j=0;j<42;j++){
    const a=samples[Math.max(0,i-j*2)];
    const height=3+21*a[0]+6*a[1];
    box(c,1860-j*7,27-height*.5,3,height,j<13?'#ff5c61':'#67dee9')
   }
   box(c,0,1076,1920*(t/48),4,'#eb534d')
  });
  layer(c,end,()=>{box(c,0,0,1920,1080,'#04091a85');write(c,'NIGHTLINE',960,566,183,paper,900,'bold','center',4);write(c,'O R I G I N A L    P H O N K     /     T E L E I O N    L A B S',960,654,24,ice,600,'mono','center')});
  final(c,t,48)
 }
}

