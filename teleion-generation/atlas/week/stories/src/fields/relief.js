import * as T from 'three';
import {flatScene,noise} from './materials.js';
import {sm,progress} from './data.js';
const sample=`uniform sampler2D fieldA,fieldB;
uniform float t,flatMap,style;
float U(vec2 p){return mix(texture2D(fieldA,p).r,texture2D(fieldB,p).r,t);}
float scale(float val){return .099*pow(max(0.,(.994-val)*1.18),1.48);}
float H(vec2 p){return scale(U(p));}
`;
export function relief(d){
 const scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.01,14);
 const bg=flatScene(noise+`
 uniform float style;
 void main(){
  vec2 p=(v-.5)*1.18;
  vec3 sky=mix(vec3(.037,.087,.14),vec3(.11,.21,.245),v.y);
  sky+=.065*f2(6.*p+13.);
  vec3 col=sky*(1.05-length(p)*.36);
  gl_FragColor=vec4(col,1.);
 }`,{style:0});
 const textures=d.fields.map((frames,j)=>[0,1].map(u=>{
  const t=new T.DataTexture(frames.subarray(0,65536),256,256,T.RedFormat,T.UnsignedByteType);
  t.wrapS=t.wrapT=T.RepeatWrapping;t.magFilter=t.minFilter=T.LinearFilter;t.generateMipmaps=false;t.needsUpdate=true;t.userData.frame=0;return t
 }));
 const uniforms={fieldA:{value:null},fieldB:{value:null},t:{value:0},style:{value:0},flatMap:{value:0}};
 const mat=new T.ShaderMaterial({uniforms,side:T.DoubleSide,
 vertexShader:sample+`
 varying vec2 tex;
 varying vec3 point;
 void main(){
  tex=uv;
  vec3 pos=position;
  pos.z=H(uv)*(1.-flatMap);
  point=pos;
  gl_Position=projectionMatrix*modelViewMatrix*vec4(pos,1.);
 }`,
 fragmentShader:sample+noise+`
 varying vec2 tex;
 varying vec3 point;
 uniform mat3 normalMatrix;
 const float e=1./256.;
 float tilt(float r){return clamp(r,0.,1.);}
 vec3 enamel(float u){
  vec3 cold=vec3(.116,.187,.249),mid=vec3(.19,.699,.668),hot=vec3(1.,.36,.158),top=vec3(1.,.83,.454);
  if(style>.5&&style<1.5){
   cold=vec3(.104,.041,.263);mid=vec3(.14,.41,1.);hot=vec3(.904,.243,.609);top=vec3(1.,.972,.40);
  }
  if(style>1.5){
   cold=vec3(.058,.081,.111);mid=vec3(.327,.477,.588);hot=vec3(1.,.4,.067);top=vec3(1.,.817,.376);
  }
  vec3 col=mix(cold,mid,smoothstep(.03,.38,u));
  col=mix(col,hot,smoothstep(.39,.68,u));return mix(col,top,smoothstep(.62,.94,u));
 }
 void main(){
  vec2 p=tex,dx=vec2(e,0),dy=dx.yx;
  float u=U(p),depth=1.-u;
  float d=H(p);
  vec3 base=enamel(depth*1.34);
  if(flatMap>.5){
   gl_FragColor=vec4(base,1.);return;
  }
  vec3 N=normalize(vec3(H(p-dx)-H(p+dx),H(p-dy)-H(p+dy),4.*e));
  vec3 n=normalize(normalMatrix*N);
  vec3 v=vec3(0.,0.,1.);
  vec3 l=normalize(vec3(-.58,.68,.68));
  vec3 h=normalize(l+v);
  vec3 back=normalize(vec3(.71,.55,-.275));
  float fres=pow(1.-max(dot(v,n),0.),3.);
  float spec=pow(max(dot(n,h),0.),52.)+.146*pow(max(dot(n,h),0.),11.);
  float diffuse=max(dot(n,l),0.);
  float ao=0.,shadow=0.;
  for(int j=1;j<6;j++){
   float z=float(j)*2.5*e;
   vec2 off=vec2(cos(float(j)*2.43),sin(float(j)*2.43))*z;
   ao+=tilt((H(p+off)+H(p-off)-2.*d)/(6.*z));
   shadow=max(shadow,tilt((H(p+vec2(-.81,.42)*z)-d-1.6*z)/(2.*z)));
  }
  vec3 col=base*(.358+.75*diffuse)*(1.-shadow*.48)*(1.-.142*ao);
  col+=base*.45*pow(max(dot(n,back),0.),1.32);
  col+=vec3(.59,.79,.97)*fres*.66;
  col+=vec3(.895,.938,.928)*spec*.88;
  float isoval=abs(fract(u*13.+.5)-.5)/max(.01,13.*fwidth(u));
  float iso=(1.-smoothstep(.05,.74,isoval))*smoothstep(.0001,.001,fwidth(u));
  col+=.104*iso;
  float boundary=min(min(p.x,1.-p.x),min(p.y,1.-p.y));
  col+=vec3(.73,.785,.66)*(1.-smoothstep(.0005,.002,boundary));
  col+=.017*(rand(gl_FragCoord.xy)-.5);
  gl_FragColor=vec4(col,1.);
 }`});
 const surface=new T.Mesh(new T.PlaneGeometry(2,2,256,256),mat);
 scene.add(surface);
 function draw(r,o){
  const {w,h,t,zoom,angle,style,side,mode,flat,late}=o;
  const aspect=w/h;
  const a=side?(mode?2:1):0;
  const p=late&&!side?203:Math.min(290,t*290/15),i=Math.floor(p),j=late&&!side?203:Math.min(i+1,290);
  const tx=textures[a],arr=d.fields[a];
  for(const k of new Set([i,j])){
   const target=tx[k%2];if(target.userData.frame===k)continue;
   target.image.data=arr.subarray(k*65536,(k+1)*65536);target.userData.frame=k;target.needsUpdate=true;
  }
  uniforms.fieldA.value=tx[i%2];uniforms.fieldB.value=tx[j%2];uniforms.t.value=p-i;
  uniforms.style.value=style;uniforms.flatMap.value=flat?1:0;
  const macro=flat?1:1+2.1*(1-sm(0,6,t));
  const span=(flat?2.13:2.77)/Math.min(aspect,1)/zoom/macro;
  camera.top=span*.5;camera.bottom=-camera.top;camera.left=-span*aspect*.5;camera.right=-camera.left;
  camera.updateProjectionMatrix();
  const turn=flat?0:angle-.26+.36*Math.sin(t*.266-.3);
  const inclination=flat?0:.657+.212*Math.cos(t*.43-.24);
  surface.rotation.set(0,0,turn);
  camera.position.set(0,-Math.sin(inclination)*5,Math.cos(inclination)*5);camera.up.set(0,1,0);camera.lookAt(0,0,.042);
  bg.paint(r,{style});r.autoClear=false;r.clearDepth();r.render(scene,camera);r.autoClear=true;
 }
 return draw;
}

