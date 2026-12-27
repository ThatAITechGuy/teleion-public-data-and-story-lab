import * as T from 'three';
// Screen shaders use display space. Nothing goes through a hidden color transform.
export function flatScene(fragmentShader,values,extra={}){
 const scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,0,1);
 const uniforms=Object.fromEntries(Object.entries(values).map(([k,v])=>[k,{value:v}]));
 const shader=new T.ShaderMaterial({
  uniforms,depthTest:false,depthWrite:false,
  vertexShader:`varying vec2 v;void main(){v=uv;gl_Position=vec4(position.xy,0.,1.);}`,
  fragmentShader:`varying vec2 v;\n`+fragmentShader,...extra
 });
 const m=new T.Mesh(new T.PlaneGeometry(2,2),shader);m.frustumCulled=false;scene.add(m);
 return {scene,camera,uniforms,paint(r,overrides={}){
  for(let k in overrides) uniforms[k].value=overrides[k];
  r.render(scene,camera)
 }}
}
export const noise=`
float rand(vec2 v){
 vec3 p=fract(vec3(v.xyx)*vec3(.1031,.1030,.0973));p+=dot(p,p.yzx+33.33);
 return fract((p.x+p.y)*p.z);
}
float value2(vec2 p){
 vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
 return mix(mix(rand(i),rand(i+vec2(1,0)),f.x),mix(rand(i+vec2(0,1)),rand(i+1.),f.x),f.y);
}
float f2(vec2 p){
 float z=0.;mat2 m=mat2(.79,-.61,.61,.79);
 z+=.5*value2(p);p=(m*p)*2.03+4.61;
 z+=.25*value2(p);p=(m*p)*2.1+9.72;
 z+=.125*value2(p);p=(m*p)*2.07+3.41;
 z+=.0625*value2(p);p=(m*p)*2.06+9.21;
 z+=.03125*value2(p);return z;
}
float stars(vec2 p,float f,float prob){
 vec2 q=floor(p*f);float a=rand(q);
 if(a<prob)return 0.;
 vec2 d=fract(p*f)-.17-.66*vec2(rand(q+14.1),rand(q-13.0));
 float r=length(d);
 return exp(-r*r*840.)+.2*exp(-r*r*48.);
}
`;
export function volume(){
 // Trilinear sample of periodic, seeded value noise, stored in a 3D texture.
 const n=96,data=new Uint8Array(n*n*n);
 let s=2236713;
 for(let i=0;i<data.length;i++){s^=s<<13;s^=s>>>17;s^=s<<5;data[i]=s>>>24}
 const tex=new T.Data3DTexture(data,n,n,n);
 tex.format=T.RedFormat;tex.minFilter=tex.magFilter=T.LinearFilter;
 tex.wrapS=tex.wrapT=tex.wrapR=T.RepeatWrapping;tex.unpackAlignment=1;tex.needsUpdate=true;
 return tex
}
export const cloud=`
uniform highp sampler3D cloudTex;
float n3(vec3 p){return texture(cloudTex,(p+.5)/96.).r;}
float f3(vec3 p){
 const mat3 m=mat3(.00,.80,.60,-.80,.36,-.48,-.60,-.48,.64);
 float f=.49*n3(p);p=m*p*2.04+6.5;
 f+=.25*n3(p);p=m*p*2.06-13.61;
 f+=.137*n3(p);p=m*p*2.03+4.3;
 f+=.079*n3(p);p=m*p*2.13+1.8;
 f+=.044*n3(p);return f;
}
`;
export class PrintPass{
 constructor(aa=2){
  this.base=new T.WebGLRenderTarget(1,1,{samples:aa,depthBuffer:true});
  this.blurA=new T.WebGLRenderTarget(1,1,{depthBuffer:false});
  this.blurB=new T.WebGLRenderTarget(1,1,{depthBuffer:false});
  this.blur=flatScene(`
   uniform sampler2D tex;
   uniform vec2 dir;
   uniform float bright;
   void main(){
    vec3 c=.227*texture2D(tex,v).rgb;
    for(int i=0;i<2;i++){
     float a=i==0?1.3846:3.2308;
     float w=i==0?.3162:.0703;
     c+=w*(texture2D(tex,v+dir*a).rgb+texture2D(tex,v-dir*a).rgb);
    }
    c=mix(c,c*smoothstep(.065,.4,max(c.r,max(c.g,c.b))),bright);
    gl_FragColor=vec4(c,1.);
   }`,{tex:null,dir:new T.Vector2(),bright:0});
  this.final=flatScene(noise+`
   uniform sampler2D tex,glow;
   uniform float bloom,style;
   uniform vec2 size;
   void main(){
    vec3 b=texture2D(tex,v).rgb;
    vec3 a=texture2D(glow,v).rgb;
    float r=length((v-.5)*vec2(size.x/size.y,1.));
    vec3 color=(b+a*bloom*(1.-.71*b))*(1.02-.19*r*r);
    float g=rand(floor(gl_FragCoord.xy));
    if(style>2.5){
     vec2 grid=abs(fract((v-.5)*vec2(size.x/size.y,1.)*26.+.5)-.5);
     float marks=1.-smoothstep(.001,.022,min(grid.x,grid.y));
     float lum=dot(color,vec3(.31,.51,.18));
     float edge=clamp(fwidth(lum)*2.1,0.,1.);
     color=vec3(.021,.116,.235)+vec3(.01,.059,.081)*marks+vec3(.57,.88,.969)*clamp(edge*.57+lum*.81,0.,1.);
     color+=.03*(g-.5);
    }else if(style>1.5){
     float line=sin((v.x+v.y*.52)*size.y*1.84);
     float lum=dot(color,vec3(.24,.64,.12));
     color=mix(vec3(.96,.93,.85),vec3(.01,.16,.22),smoothstep(.035,.62,lum+.029*line));
     color=mix(color,vec3(.79,.235,.117),clamp((b.r-b.b)*1.25,0.,.94));
     color+=.052*(g-.5);
    }else color+=.019*(g-.5);
    gl_FragColor=vec4(color,1.);
   }`,{tex:this.base.texture,glow:this.blurB.texture,bloom:1,style:0,size:new T.Vector2()});
 }
 begin(r,w,h){
  this.w=w;this.h=h;this.base.setSize(w,h);
  this.blurA.setSize(Math.ceil(w/4),Math.ceil(h/4));
  this.blurB.setSize(Math.ceil(w/4),Math.ceil(h/4));
  r.setRenderTarget(this.base);r.clear()
 }
 finish(r,style,bloom=.74){
  const {w,h}=this;
  r.setRenderTarget(this.blurA);this.blur.paint(r,{tex:this.base.texture,bright:1,dir:new T.Vector2(.0043,0)});
  r.setRenderTarget(this.blurB);this.blur.paint(r,{tex:this.blurA.texture,bright:0,dir:new T.Vector2(0,.0043*w/h)});
  r.setRenderTarget(null);this.final.paint(r,{style,bloom,size:new T.Vector2(w,h)})
 }
}

