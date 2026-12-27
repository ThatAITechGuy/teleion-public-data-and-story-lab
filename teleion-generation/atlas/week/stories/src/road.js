import * as T from 'three';
import {Reflector} from 'three/addons/objects/Reflector.js';
import {noise} from './fields/materials.js';
import {mix,sm,sat} from './type.js';
const TAU=2*Math.PI;
export const R=245,L=R*TAU;
export function xyz(d,u,y){
 const a=d/R;return new T.Vector3((R+u)*Math.cos(a),y,-(R+u)*Math.sin(a))
}
function ramp(t,a,b){
 const u=sat((t-a)/(b-a));
 return (b-a)*(u*u*u-.5*u*u*u*u)+Math.max(0,t-b);
}
export const distance=t=>2.8*t+17.6*ramp(t,3.6,9.61)+9.85*ramp(t,8.1,17.76)+4.13*ramp(t,31.4,37.5);
export const lane=t=>-1.52+3.56*sm(12.9,17.21,t)-4.16*sm(19.16,23.88,t)+4.22*sm(30.33,35.16,t)-2.65*sm(39.43,45.43,t);
export const speed=t=>(distance(t+.005)-distance(t-.005))*100;
export const steering=t=>-Math.atan2((lane(t+.03)-lane(t-.03))/.06,speed(t)*(1+lane(t)/R));
const start=distance(24),end=distance(31.89);
export function cover(d){return sm(start-16,start+8,d)*(1-sm(end-8,end+14,d))}
function shader(){
 return {
 name:'Street reflections',
 uniforms:{color:{value:new T.Color()},textureMatrix:{value:new T.Matrix4()},tDiffuse:{value:null},clock:{value:0},meters:{value:0},pos:{value:0},pulse:{value:0},cover:{value:0}},
 vertexShader:`
 uniform mat4 textureMatrix;
 varying vec4 projected;
 varying vec3 world;
 void main(){
   projected=textureMatrix*vec4(position,1.);
   world=(modelMatrix*vec4(position,1.)).xyz;
   gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
 }
 `,
 fragmentShader:noise+`
 uniform sampler2D tDiffuse;
 uniform float clock,meters,pos,pulse,cover;
 varying vec4 projected;
 varying vec3 world;
 float edge(float v,float w){return 1.-smoothstep(w,w+max(fwidth(v),.002),abs(v));}
 void main(){
  vec2 p=world.xz;
  float u=length(p)-245.,s=mod(atan(-p.y,p.x)*245.,1539.3804);
  float d=mod(s-meters+769.69,1539.3804)-769.69;
  float x=u-pos;
  vec2 road=vec2(u,s);
  float sand=value2(road*vec2(17.,25.));
  float pool=f2(vec2(1.15,.66)*road+6.);
  float gloss=smoothstep(.22,.86,pool);
  float ripples=(value2(vec2(u*2.1,s*29.))-.5);
  float pocks=value2(p*52.);
  float r=.001+.0028*abs(ripples)+.007*(1.-gloss);
  vec2 st=projected.xy/projected.w;
  vec2 offset=r*vec2(.74*(sand-.5),1.85*ripples+.55*(pocks-.5));
  vec2 q=st+offset;
  vec3 mir=texture2D(tDiffuse,q).rgb*.36;
  for(int i=1;i<=3;i++){
   vec2 o=vec2(.0014,r*2.89)*float(i)*.64;
   mir+=.1066*(texture2D(tDiffuse,q+o).rgb+texture2D(tDiffuse,q-o).rgb);
  }
  vec3 n=vec3(.021,.026,.056)+vec3(.051,.047,.067)*sand;
  n+=vec3(.011,.036,.085)*pool;
  n*=.82+.18*pocks;
  float dist=length(world-cameraPosition);
  float ang=1.-clamp(cameraPosition.y/max(dist,.01),0.,1.);
  n+=mir*(.194+gloss*.5+.42*ang*ang)*(.73+.59*sand);
  float rail=abs(u);
  float line=mod(s+590.,8.);
  float dash=1.-smoothstep(2.45,2.6,line);
  float white=(edge(rail-2.3,.046)*dash+edge(rail-6.89,.075));
  float gold=edge(rail-7.12,.05);
  n+=mix(vec3(.36,.52,.76),vec3(.814,.63,.342),cover)*white*(.48+.6*sand);
  n+=vec3(.96,.48,.034)*gold;
  float gutter=step(7.29,rail);
  n*=1.-.39*gutter;
  n+=gutter*.085*step(.14,fract(s*3.1));
  float stripe=exp(-abs(rail-6.58)*1.54);
  n+=mix(vec3(.004,.077,.139),vec3(.165,.039,.029),cover)*stripe*(.46+.95*gloss);
  // A broad dark contact patch and local headlight and brake-light scattering.
  n*=1.-.93*(1.-smoothstep(.76,1.34,abs(x)))*(1.-smoothstep(1.7,2.61,abs(d)));
  float beam=smoothstep(1.86,3.,d)*(1.-smoothstep(4.,15.,d))*exp(-max(0.,abs(x)-.62)*1.87);
  n+=vec3(.39,.72,.95)*beam*(.14+.82*gloss)*(.64+.36*sand);
  float brake=smoothstep(1.8,2.75,-d)*(1.-smoothstep(2.99,7.,-d))*exp(-1.46*abs(abs(x)-.65));
  n+=vec3(.59,.011,.097)*brake*(.39+.8*gloss);
  vec3 fog=mix(vec3(.069,.034,.103),vec3(.041,.129,.188),smoothstep(-200.,211.,p.x));
  n=mix(n,fog,smoothstep(40.,211.,dist)*.855);
  if(rail>8.32)n=vec3(.018,.035,.073)+mir*(.32+.24*sand);
  gl_FragColor=vec4(n,1.);
 }
 `}
}
export function road(){
 const floor=new Reflector(new T.PlaneGeometry(1170,1170),{shader:shader(),textureWidth:1060,textureHeight:596,clipBias:.0006,multisample:0});
 floor.rotation.x=-Math.PI/2;floor.position.y=-.004;floor.name='Wet pavement';
 const u=floor.material.uniforms;
 return {floor,update(t,d,x,power){u.clock.value=t;u.meters.value=d;u.pos.value=x;u.pulse.value=power;u.cover.value=cover(d)}}
}
export function atmosphere(){
 const uniforms={clock:{value:0}};
 const sky=new T.Mesh(new T.SphereGeometry(965,48,32), new T.ShaderMaterial({uniforms,side:T.BackSide,depthWrite:false,
 vertexShader:`varying vec3 skyDir;void main(){skyDir=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
 fragmentShader:noise+`
 varying vec3 skyDir;uniform float clock;
 void main(){
  vec3 v=normalize(skyDir);
  float a=atan(v.x,v.z),h=clamp(v.y,0.,1.);
  vec3 haze=mix(vec3(.766,.072,.315),vec3(.046,.497,.694),.5+.49*sin(2.*a+1.75));
  vec3 sky=mix(haze,vec3(.043,.053,.174),smoothstep(-.15,.48,h))*.75;
  sky=mix(sky,vec3(.009,.009,.033),smoothstep(.25,.87,h));
  vec2 uv=vec2(a,h);
  float vapor=f2(uv*vec2(2.,8.)+vec2(20.+clock*.011,48.32));
  sky+=haze*.44*pow(vapor,3.);
  sky+=.55*stars(uv,56.,.886)*smoothstep(.065,.44,h);
  float moon=length(v-normalize(vec3(.762,.287,.487)));
  sky+=vec3(.86,.52,.285)*(1.-smoothstep(.109,.111,moon))*(.75+.25*step(.17,fract(v.y*57.)));
  sky+=vec3(.77,.19,.19)*exp(-moon*8.34)*.43;
  gl_FragColor=vec4(sky,1.);
 }`}));
 sky.frustumCulled=false;sky.renderOrder=-100;
 return {sky,uniforms}
}
export function streets(scene){
 let seed=721154;
 function rand(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296}
 const pick=a=>a[Math.floor(rand()*a.length)];
 const time={value:0},beat={value:0};
 const windowMaterial=new T.ShaderMaterial({uniforms:{time,beat},
 vertexShader:`
 attribute vec4 params;
 varying vec2 face;
 varying vec4 info;
 varying vec3 world;
 varying vec3 n;
 void main(){
  mat4 pose=modelMatrix*instanceMatrix;
  world=(pose*vec4(position,1.)).xyz;n=normalize(mat3(pose)*normal);info=params;face=uv;
  gl_Position=projectionMatrix*viewMatrix*vec4(world,1.);
 }`,
 fragmentShader:noise+`
 uniform float time,beat;
 varying vec2 face;
 varying vec4 info;
 varying vec3 world,n;
 void main(){
  vec2 grid=vec2(info.x,info.y);
  vec2 u=face*grid;
  vec2 id=floor(u);
  float key=info.z;
  float side=dot(n,normalize(vec3(-.438,0.,.811)));
  vec3 brick=vec3(.029,.033,.072)+.024*value2(id*.3+key);
  float k=rand(id+key);
  vec2 cells=fract(u);
  vec2 wall=min(cells,1.-cells);
  float windowPart=smoothstep(.031,.091,wall.x)*smoothstep(.10,.153,wall.y);
  float light=step(.53,rand(id+key*4.3))*(.26+.74*k);
  vec3 tint=mix(vec3(.118,.621,.922),vec3(1.,.607,.295),step(.5,rand(floor(id*.29)+key)));
  float slit=step(.63,rand(vec2(id.y,key)));
  vec3 hue=mix(vec3(.055,.63,.89),vec3(.936,.025,.296),info.w);
  float strip=(1.-smoothstep(.007,.022,wall.y))*slit;
  vec3 color=brick+vec3(.026,.065,.115)*max(0.,side);
  float rim=step(.16,cells.y)*step(cells.y,.181);
  float shutter=step(.83,rand(id+33.5))*smoothstep(.46,.53,cells.y);
  float split=1.-smoothstep(.006,.018,abs(cells.x-.5));
  color+=windowPart*(light*tint*.71+vec3(.025,.029,.029))*(1.-.69*shutter)*(1.-.64*split);
  color+=.043*rim+vec3(.062,.073,.087)*smoothstep(.87,.94,cells.y)*.35;
  color+=hue*(1.-smoothstep(.002,.017,wall.y))*step(.85,rand(vec2(id.y,key+811.)))*(.63+.19*beat);
  color+=step(.947,rand(vec2(id.y+7.,key)))*strip*hue*.97;
  float edge=1.-smoothstep(.006,.019,min(face.x,1.-face.x));
  color+=edge*step(.46,info.w)*hue*(.58+.29*beat);
  color+=smoothstep(.978,.991,face.y)*hue*.52*step(.53,rand(vec2(key,48.)));
  if(n.y>.78)color=brick;
  float dist=length(world-cameraPosition);
  vec3 fog=vec3(.041,.046,.099)+vec3(.146,.04,.135)*exp(-abs(world.y)*.024);
  color=mix(color,fog,smoothstep(14.,217.,dist)*.82);
  gl_FragColor=vec4(color,1.);
 }`});
 const a=[],neon=[],tower=[],matte=[];
 function put(arr,d,u,y,w,h,l,color,rot=0){
  arr.push([xyz(d,u,y),d/R+rot,w,h,l,color])
 }
 const stone='#11172d',curb='#424967',iron='#242b47';
 // Tall rows are fixed to the circular route, not a moving billboard.
 for(let k=0;k<3;k++){
  for(let side of [-1,1])for(let i=0;i<86;i++){
   const s=(i+.55)*L/86+(k%2)*8;
   if(side===1&&(s<138||s>800&&s<1060)&&k<2)continue;
   if(side===-1&&s>145&&s<241&&k===0)continue;
   if(s>806&&s<990&&k<2)continue;
   const w=10+rand()*8,h=(9+rand()**1.4*56)*(1+k*.7),l=9.8+rand()*7.2,offset=side*(22+k*29+rand()*8);
   put(tower,s,offset,h/2-.21,w,h,l,[Math.floor(l/1.42),Math.floor(h/2.64),rand()*1024,rand()]);
   put(matte,s,offset,h+.8,w*.57,2.1,l*.53,stone);
   if(rand()>.51){
    put(matte,s,offset,h+4,.19,8.,.19,curb);
    put(neon,s,offset,h+8.1,.29,.42,.29,'#f33351');
   }
  }
 }
 // Kerb, guard rail and water-side promenade.
 const N=452;
 for(let i=0;i<N;i++){
  const d=L/N*i;
  for(let side of [-1,1]){
   const u=side*8.03;
   put(matte,d,u,.19,.419,.376,3.62,stone);
   put(matte,d,u,.545,.085,.773,.147,curb);
   put(matte,d,u,.911,.115,.113,3.62,iron);
   put(matte,d,u,.603,.094,.119,3.62,iron);
   put(neon,d,u-side*.09,.894,.032,.037,3.52,side>0?'#28d7ff':'#ec205e');
   if(i%3===0)put(neon,d,u-side*.29,.252,.055,.14,.353,side<0?'#ffa54a':'#a2fbff');
   if(i%5===0&&(d<start-6||d>end+5)){
    const col=side>0?'#62e5f9':'#f0529c';
    put(matte,d,u,3.5,.122,7.,.125,iron);
    put(neon,d,u-side*.084,4.35,.035,4.58,.043,col);
    put(matte,d,u-side*1.38,7,2.89,.157,.253,iron);
    put(neon,d,u-side*1.79,6.91,2.059,.075,.223,side>0?'#c8f9ff':'#ffbfde');
   }
  }
 }
 // Closed tunnel along one arc.
 for(let d=start;d<end;d+=3.1){
  for(let sign of [-1,1]){
   put(matte,d,8.25*sign,3.38,.63,6.76,3.29,iron);
   put(matte,d,7.912*sign,3.41,.112,6.8,.209,stone);
   put(neon,d,7.839*sign,1.34,.06,.143,3.214,'#ff5131');
   put(neon,d,7.839*sign,3.81,.06,.054,3.214,'#fac269');
   put(matte,d,sign*6.4,5.91,3.47,.54,.31,stone)
  }
  put(matte,d,0,6.861,16.69,.537,3.41,'#0c1223');
  put(matte,d,0,6.498,16.46,.31,.37,iron);
  put(neon,d,-3.3,6.261,3.6,.072,.223,'#ff8147');put(neon,d,3.3,6.261,3.6,.072,.223,'#ffdfb4')
 }
 // A red overhead rail structure before the portal, continuing beside the route.
 for(let i=0;i<147;i++){
  const d=start-135+i*2.52;
  if(d>start+30)break;
  const u=-11.2+13.05*sm(start-108,start-31,d);
  put(matte,d,u,9.4,4.45,.76,3.26,'#382343');
  for(const s of [-1,1]){
   put(neon,d,u+s*2.195,9.641,.11,.085,3.23,'#ee3135');
   put(matte,d,u+s*.94,9.906,.09,.15,3.22,curb)
  }
  if(i%6===0){
   for(const s of [-1,1])put(matte,d,s*8.81,4.761,.68,9.52,1.199,'#351728');
   put(matte,d,-1.64,8.92,23.,.85,.937,'#4b2e48');put(neon,d,0,8.473,17.42,.083,.093,'#fa2750')
  }
 }
 function group(arr,mat,buildings=false){
  let geo=new T.BoxGeometry(1,1,1);
  if(buildings)geo.setAttribute('params',new T.InstancedBufferAttribute(new Float32Array(arr.flatMap(e=>e[5])),4));
  const mesh=new T.InstancedMesh(geo,mat,arr.length);const o=new T.Object3D();
  arr.forEach(([p,rot,w,h,l,color],j)=>{
   o.position.copy(p);o.rotation.y=rot;o.scale.set(w,h,l);o.updateMatrix();mesh.setMatrixAt(j,o.matrix);
   if(!buildings)mesh.setColorAt(j,new T.Color(color).convertLinearToSRGB())
  });scene.add(mesh)
 }
 group(tower,windowMaterial,true);group(matte,new T.MeshBasicMaterial());group(neon,new T.MeshBasicMaterial());
 const signs=[];
 function billboard(text,id,fg,bg){
  const c=document.createElement('canvas');c.width=1024;c.height=512;
  const g=c.getContext('2d');g.fillStyle=bg;g.fillRect(0,0,1024,512);
  g.strokeStyle=fg;g.lineWidth=5;g.strokeRect(16,16,992,480);
  g.font='600 45px Menlo';g.fillStyle=fg;g.fillText('NL  /  '+String(id+1).padStart(2,'0')+'    ·    PORT  017',56,99);
  g.font='900 italic 168px "Avenir Next Condensed",Arial';g.fillText(text,52,311,890);
  for(let i=0;i<19;i++){g.beginPath();g.moveTo(56+49*i,379);g.lineTo(77+49*i,379);g.lineTo(56+49*i,439);g.lineTo(35+49*i,439);g.fill()}
  const tx=new T.CanvasTexture(c);tx.anisotropy=4;return new T.MeshBasicMaterial({map:tx,side:T.DoubleSide})
 }
 const poster=[['NIGHTLINE','#ffbd9a','#761039'],['EAST  /  07','#a6f6ef','#10465e'],['HARBOR','#ec2860','#1e1038'],['AFTER 03','#ffd162','#a62719'],['TIDE','#54ebfa','#141b5a'],['TELEION','#eeffa6','#035560']].map((v,j)=>billboard(v[0],j,v[1],v[2]));
 for(let n=0;n<36;n++){
  const d=n*L/36+19.;
  if(d>start-12&&d<end+5)continue;
  const s=n%2?1:-1;
  const plane=new T.Mesh(new T.PlaneGeometry(10.4,5.2),poster[n%6]);
  plane.position.copy(xyz(d,s*11.24,6.95+5*rand()));plane.rotation.y=d/R-s*1.21;
  scene.add(plane);signs.push(plane)
 }
 return {step(t,hit){time.value=t;beat.value=hit},objects:tower.length+matte.length+neon.length+signs.length};
}

