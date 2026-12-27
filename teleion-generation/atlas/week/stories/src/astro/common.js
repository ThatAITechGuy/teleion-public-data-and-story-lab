import * as T from 'three';
export const PI=Math.PI,deg=PI/180;
export const mix=(a,b,t)=>a+(b-a)*t;
export const clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x));
export const vec=(x,y,z)=>new T.Vector3(x,y,z);
export function smooth(a,b,x){const s=clamp((x-a)/(b-a));return s*s*(3-2*s)}
export function toNormal(lon,lat){return vec(Math.sin(lon)*Math.cos(lat),Math.sin(lat),Math.cos(lon)*Math.cos(lat))}
export function rig(lon,lat,heading=0){
 const normal=toNormal(lon,lat),east=vec(Math.cos(lon),0,-Math.sin(lon)),north=normal.clone().cross(east).normalize();
 const f=north.clone().multiplyScalar(Math.cos(heading)).addScaledVector(east,Math.sin(heading));
 const u=f.clone().cross(normal);
 return {normal,east,north,f,u,ray:(tilt,pan=0)=>normal.clone().multiplyScalar(-Math.cos(tilt)).addScaledVector(f,Math.sin(tilt)*Math.cos(pan)).addScaledVector(u,Math.sin(tilt)*Math.sin(pan)).normalize()}
}
export function surface(src,controls={}){
 const uniforms=Object.fromEntries(Object.entries(controls).map(([k,value])=>[k,{value}]));
 const m=new T.ShaderMaterial({vertexShader:`varying vec2 uv0;void main(){uv0=uv;gl_Position=vec4(position.xy,0.,1.);}`,fragmentShader:'varying vec2 uv0;\n'+src,uniforms,depthTest:false,depthWrite:false});
 const scene=new T.Scene(),camera=new T.Camera(),mesh=new T.Mesh(new T.PlaneGeometry(2,2),m);mesh.frustumCulled=false;scene.add(mesh);
 return (r,obj={})=>{for(let k in obj){if(!uniforms[k])throw Error('Unknown uniform '+k);uniforms[k].value=obj[k]}r.render(scene,camera)}
}
export function turbulence(){
 const n=96,data=new Uint8Array(n*n*n);
 let x=938257;
 for(let i=0;i<data.length;i++){x^=x<<13;x^=x>>>17;x^=x<<5;data[i]=x>>>24}
 const t=new T.Data3DTexture(data,n,n,n);t.format=T.RedFormat;t.minFilter=t.magFilter=T.LinearFilter;
 t.wrapR=t.wrapS=t.wrapT=T.RepeatWrapping;t.generateMipmaps=false;t.needsUpdate=true;return t
}
function base64(s){return Uint8Array.fromBase64?Uint8Array.fromBase64(s):Uint8Array.from(atob(s),c=>c.charCodeAt(0))}
const loadCache={};
export function image(name,r,wrap=true){
 if(!loadCache[name])loadCache[name]=(async()=>{
   const bytes=base64(window.sources[name]),blob=new Blob([bytes],{type:'image/jpeg'});
   const bitmap=await createImageBitmap(blob,{colorSpaceConversion:'none',premultiplyAlpha:'none'});
   let im=bitmap;
   if(bitmap.width>r.capabilities.maxTextureSize){
    const w=r.capabilities.maxTextureSize,h=Math.round(bitmap.height*w/bitmap.width);
    im=await createImageBitmap(bitmap,{resizeWidth:w,resizeHeight:h,resizeQuality:'high'});bitmap.close()
   }
   const tex=new T.Texture(im);tex.flipY=false;tex.wrapS=wrap?T.RepeatWrapping:T.ClampToEdgeWrapping;
   tex.magFilter=T.LinearFilter;tex.minFilter=T.LinearMipmapLinearFilter;
   tex.anisotropy=Math.min(r.capabilities.getMaxAnisotropy(),4);tex.needsUpdate=true;
   delete window.sources[name];
   return tex
 })();
 return loadCache[name]
}
export async function terrain(r,local=false){
 const fine=local===2,key=fine?'central':local?'tycho':'lola',width=fine?4096:local?2304:5760,height=fine?3072:local?1536:2880;
 const bytes=base64(window.sources[key]);
 delete window.sources[key];
 const out=new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer());
 const n=width*height,step=r.capabilities.maxTextureSize>=width?1:2,grid=new Uint16Array(n/(step*step));
 if(out.length!==2*n)throw Error('Incorrect number of samples');
 const half=T.DataUtils.toHalfFloat;
 let idx=0,min=1e6,max=-1e6,row=0;
 for(let i=0;i<n;i++){
  const v=out[i]+256*out[i+n];
  row=(i%width?row:20000)+((v>>>1)^-(v&1));
  const elev=(row-20000)/2000;
  if(elev<min)min=elev;if(elev>max)max=elev;
  if(step===1||!(i%2||Math.floor(i/5760)%2))grid[idx++]=half(elev);
 }
 if(min!==(fine?-3.5495:local?-5.387:-8.9815)||max!==(fine?1.8565:local?2.3325:10.6855)||idx!==grid.length)throw Error('Elevation decode failed');
 const tex=new T.DataTexture(grid,width/step,height/step,T.RedFormat,T.HalfFloatType);
 tex.magFilter=T.LinearFilter;tex.minFilter=T.LinearMipmapLinearFilter;tex.generateMipmaps=true;tex.wrapS=T.RepeatWrapping;tex.needsUpdate=true;return tex
}
export const space=`
uniform highp sampler3D noiseTex;
uniform float sec,aspect,style,detail;
const float PI=3.14159265359;
const float TAU=6.28318530718;
mat2 spin(float a){float c=cos(a),s=sin(a);return mat2(c,s,-s,c);}
float sat(float x){return clamp(x,0.,1.);}
float rand(vec2 p){
 vec3 p3=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973));p3+=dot(p3,p3.yzx+33.33);
 return fract((p3.x+p3.y)*p3.z);
}
float noiseV(vec3 p){return texture(noiseTex,(p+.5)/96.).r;}
float turbulence(vec3 p){
 const mat3 m=mat3(.00,.80,.60,-.80,.36,-.48,-.60,-.48,.64);
 float z=.497*noiseV(p);
 p=m*p*2.04+38.21;z+=.25*noiseV(p);
 p=m*p*2.06-33.;z+=.129*noiseV(p);
 p=m*p*2.01+17.51;z+=.069*noiseV(p);
 p=m*p*2.12-16.;z+=.036*noiseV(p);
 p=m*p*2.03+61.;z+=.019*noiseV(p);return z;
}
vec2 lonlat(vec3 n){return vec2(atan(n.x,n.z)/TAU+.5,.5-asin(clamp(n.y,-1.,1.))/PI);}
vec3 sparks(vec2 p,float freq,float threshold,float brightness){
 vec2 P=p*freq,cell=floor(P);float seed=rand(cell);
 if(seed<threshold)return vec3(0.);
 vec2 d=fract(P)-.19-.62*vec2(rand(cell+12.71),rand(cell+17.3));
 float f=rand(cell+28.71),z=dot(d,d);
 float val=brightness*(.2+.8*f*f)*(exp(-z*(960.-620.*f))+.18*exp(-z*82.));
 return val*mix(vec3(.55,.726,1.),vec3(1.,.79,.57),rand(cell-5.36));
}
vec3 heavens(vec3 ray){
 vec3 q=normalize(ray);q.xy=spin(.52)*q.xy;q.xz=spin(-1.73)*q.xz;
 vec2 p=(lonlat(q)-.5)*vec2(6.28,3.14);
 float neb=turbulence(q*4.21+vec3(20,27,14));
 float pillars=turbulence(q*14.5+neb*2.96);
 float dust=turbulence(q*38.+pillars*3.);
 float span=q.y+.23*(neb-.6);
 float strip=exp(-abs(span*5.41))*pow(1.54*pillars,2.);
 vec3 hue=mix(vec3(.082,.124,.23),vec3(.245,.16,.105),neb);
 vec3 bg=vec3(.005,.009,.019)+hue*strip*pow(dust*1.9,2.)*(1.-.87*exp(-abs(span*31.)));
 bg+=sparks(p,38.,.95,1.55)+sparks(p,82.,.88,1.)+sparks(p,231.,.75,.61);
 bg+=strip*sparks(p,293.,.63,.58);
 return bg;
}
vec3 grade(vec3 c){
 c=max(vec3(0.),c);
 if(style>.5&&style<1.5){
   float l=dot(c,vec3(.26,.52,.22));
   c=mix(c,mix(vec3(.08,.22,.64),vec3(.88,.51,.226),smoothstep(.14,.73,l))*l*2.04,.44);
 }else if(style>1.5){
   float l=dot(c,vec3(.24,.66,.1));
   c=vec3(1.08,1.05,.98)*pow(l,1.055);
 }
 float vv=length(gl_FragCoord.xy);
 return clamp(c,0.,1.);
}
vec3 finish(vec3 c,vec2 uv){
 vec2 p=uv-.5;
 float noise=rand(floor(gl_FragCoord.xy)+47.)-.5;
 c*=1.05-.42*dot(p,p);
 c=grade(c);c+=noise*(style>1.5?.035:.012);
 return c;
}
vec3 sCurve(vec3 x){return 1.-exp(-max(x,vec3(0.)));}
`;
export function controls(tex){return {sec:0,aspect:1,style:0,detail:1,noiseTex:tex}}
export function frameArgs(o){return {sec:o.t,aspect:o.w/o.h,style:o.style,detail:o.draft?.5:o.high?1.4:1}}

