import * as T from 'three';
import {surface,space,controls,frameArgs,clamp,mix,smooth,vec} from './common.js';
import {rays,critical,impactScale} from './geodesics.js';
export async function gravity(r,noiseTex){
 const table=rays();
 function tex(data,h){
  const t=new T.DataTexture(data,table.width,h,T.RedFormat,T.FloatType);
  t.minFilter=t.magFilter=r.extensions.has('OES_texture_float_linear')?T.LinearFilter:T.NearestFilter;
  t.generateMipmaps=false;t.needsUpdate=true;return t
 }
 const path=tex(table.u,table.steps+1),escape=tex(table.exit,1);
 const view=surface(space+`
 uniform float inclination,impact,roll,orbit,exposure,doLens;
 uniform sampler2D path,escapeTable;
 uniform vec4 extent;
 uniform vec2 scale;
 float indexOf(float b){
  float s=asinh((b-scale.x)/scale.y);
  float x=clamp((s-extent.x)/(extent.y-extent.x),0.,1.);
  return (x*(extent.z-1.)+.5)/extent.z;
 }
 float uAt(float index,float phi,float b){
  if(doLens<.5)return phi>=PI?0.:sin(phi)/b;
  return texture2D(path,vec2(index,(.5+phi/(4.*PI)*(extent.w-1.))/extent.w)).r;
 }
 vec3 disk(vec2 radial,float r,float speed,float order){
  // Differential rotation, filamentary turbulence, and an illustrative color shift.
  float w=pow(3./r,1.5);
  float time=sec*.38;
  float t=atan(radial.y,radial.x)+orbit+time*w;
  float logR=log(r);
  vec2 n=vec2(cos(t),sin(t));
  float band=turbulence(vec3(r*.77,n*2.2));
  float fold=r+.37*(band-.52);
  float fine=turbulence(vec3(fold*3.73+time*.27,n*5.4));
  float cloud=turbulence(vec3(n*2.4,r*.54+8.));
  float ridges=exp(-abs(fine-.524)*19.);
  float wheels=noiseV(vec3(fold*25.+fine*3.,n*9.));
  float pores=noiseV(vec3(fold*62.+cloud*12.,n*19.));
  float structure=(.25+.82*wheels+.37*pores+1.94*ridges)*(.23+1.8*band*band);
  float opacity=smoothstep(2.982,3.21,r)*(1.-smoothstep(9.2,15.35,r));
  float core=pow(3./r,1.76);
  float hot=clamp(.25+core*.64+speed*.47+.21*(fine-.52),0.,1.);
  vec3 edge=vec3(.70,.075,.019),mid=vec3(1.6,.598,.104),bright=vec3(1.04,1.45,1.6);
  if(style>.5&&style<1.5){
   edge=vec3(.09,.031,.89);mid=vec3(.14,.441,1.52);bright=vec3(.926,1.627,1.296);
  }
  vec3 tint=mix(edge,mid,smoothstep(.08,.71,hot));
  tint=mix(tint,bright,smoothstep(.68,1.16,hot)*.83);
  float power=3.74*core*exp(1.41*speed)*(.52+1.04*cloud)*structure;
  return tint*power*opacity;
 }
 void main(){
  vec2 p=(uv0-.5)*2.*vec2(aspect,1.);
  p=spin(roll)*p;
  float b=max(.00005,length(p)*impact);
  float idx=indexOf(b);
  vec3 observer=vec3(0.,sin(inclination),cos(inclination));
  vec3 tangent=vec3(0.,cos(inclination),-sin(inclination));
  vec3 plane=(p.x*vec3(1,0,0)+p.y*tangent)*impact/b;
  float first=atan(observer.y,-plane.y);
  if(first<0.)first+=PI;
  vec3 node=cos(first)*observer+sin(first)*plane;
  float escaped=doLens>.5?texture2D(escapeTable,vec2(idx,.5)).r:(b>1.?PI:-1.);
  vec3 color=vec3(.0003,.00043,.0011);
  if(escaped>0.){
   vec3 outgoing=observer*cos(escaped)+plane*sin(escaped);
   outgoing.xz=spin(orbit+.94)*outgoing.xz;
   outgoing.yz=spin(.47)*outgoing.yz;
   color=heavens(outgoing)*1.31;
  }
  float outer=.0;
  for(int j=3;j>=0;j--){
   float phi=first+float(j)*PI;
   float u=uAt(idx,phi,b);
   if(u<.065||u>.336)continue;
   float rad=1./u;
   vec2 q=node.xz*(j%2==0?1.:-1.);
   // Conserved sign of angular momentum controls the bright side.
   float doppler=clamp(-p.x*impact/rad*cos(inclination)*sqrt(.5/(rad-1.)),-.68,.68);
   vec3 fire=disk(q,rad,doppler,float(j));
   float transmission=1.-smoothstep(3.,3.19,rad)*(1.-smoothstep(10.,15.,rad))*.95;
   color=color*transmission+fire*(j==0?1.:.81);
  }
  float ring=abs(b-scale.x);
  float near=exp(-ring*6.);
  vec3 halo=style>.5&&style<1.5?vec3(.166,.44,1.05):vec3(1.,.394,.084);
  if(doLens>.5){
    color+=halo*(.09*near+1.13*exp(-ring*127.));
    color+=vec3(1.,.82,.65)*.94*exp(-ring*389.);
  }
  float edge=length(p*vec2(.41,1.));
  color+=halo*.019*exp(-edge*1.36)*smoothstep(2.58,3.24,b);
  color=pow(sCurve(color*exp2(exposure*.61)),vec3(.86));
  gl_FragColor=vec4(finish(color,uv0),1.);
 }`,{...controls(noiseTex),path,escapeTable:escape,extent:new T.Vector4(table.lo,table.hi,table.width,table.steps+1),
  scale:new T.Vector2(critical,impactScale),inclination:0,impact:0,roll:0,orbit:0,exposure:0,doLens:1});
 return (renderer,o)=>{
  const s=o.t/15;
  const inc=clamp(.155+.282*s+.067*Math.sin(s*6.24)+o.pitch,.039,1.467);
  const impact=mix(10.24,3.41,smooth(-.13,1.09,s))/o.zoom;
  const roll=.32-.61*s+.23*Math.sin(s*6.16)+o.yaw;
  view(renderer,{...frameArgs(o),inclination:inc,impact,roll,orbit:o.t*.084,exposure:o.light,doLens:o.fx?1:0})
 }
}

