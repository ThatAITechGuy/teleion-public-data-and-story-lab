import * as T from 'three';
import {RoundedBoxGeometry} from 'three/addons/geometries/RoundedBoxGeometry.js';
import {mergeGeometries} from 'three/addons/utils/BufferGeometryUtils.js';
const V=(x,y,z)=>new T.Vector3(x,y,z),PI=Math.PI;
const rgb=x=>new T.Color(x).convertLinearToSRGB();
const lit=c=>new T.MeshBasicMaterial({color:rgb(c)});
const chrome=(kind,time)=>{
 const shader=new T.ShaderMaterial({side:T.DoubleSide,uniforms:{kind:{value:kind},phase:time},
 vertexShader:`
 varying vec3 world,norm,object;
 void main(){
  object=position;
  world=(modelMatrix*vec4(position,1.)).xyz;
  norm=normalize((vec4(normalMatrix*normal,0.)*viewMatrix).xyz);
  gl_Position=projectionMatrix*viewMatrix*vec4(world,1.);
 }`,
 fragmentShader:`
 varying vec3 world,norm,object;
 uniform float phase,kind;
 float band(float x,float point,float power){return exp(-abs(x-point)*power);}
 float random(vec2 v){return fract(sin(dot(v,vec2(51.21,167.71)))*19334.76);}
 void main(){
  if(kind<.5&&abs(object.x)>.71&&length(vec2(abs(object.z)-1.417,object.y-.365))<.404)discard;
  vec3 I=normalize(world-cameraPosition),n=normalize(norm);if(!gl_FrontFacing)n=-n;
  vec3 R=reflect(I,n);
  float edge=pow(1.-clamp(dot(-I,n),0.,1.),3.);
  float phi=atan(R.x,R.z);
  float line=R.y+.079*sin(6.*phi+phase*.27);
  float env=.34+.66*smoothstep(-.17,.78,R.y);
  float strip=band(R.y,.19,46.)+band(line,.34,65.);
  float lamps=pow(.5+.5*sin(12.*phi+phase*.63+.23*object.z),16.);
  float shift=sin(3.*phi+phase*.31+object.z*.37);
  vec3 city=mix(vec3(.028,.78,1.3),vec3(1.1,.05,.458),.5+.5*shift);
  vec3 skim=city*(lamps*(.21+.75*band(line,.235,4.1))+.74*strip)*smoothstep(-.25,.14,n.y);
  skim+=vec3(.883,.945,1.)*pow(max(0.,dot(R,normalize(vec3(.04,.86,.55)))),12.)*.79;
  skim+=vec3(.21,.32,.73)*band(line,.816,6.);
  float key=.39+.56*max(0.,n.y)+.27*max(0.,dot(n,normalize(vec3(-.74,.27,.43))));
  vec3 paint=mix(vec3(.444,.021,.013),vec3(1.067,.281,.047),smoothstep(-.25,.54,n.y));
  vec3 col=paint*key*(.79+.19*env)+.085*city;
  if(kind>1.5)col=vec3(.126,.151,.224)*key+.007;
  if(kind>.5&&kind<1.5)col=vec3(.009,.019,.052)+.046*city*(1.-edge);
  float strength=kind<.5?.48:kind<1.5?1.03:.73;
  col+=strength*skim*(.56+.44*edge)+edge*(vec3(.063,.161,.23)+.27*city);
  float seam=abs(sin(phi*71.+object.y*13.+phase*.73));
  float lower=smoothstep(.082,.57,world.y);
  col*=.69+.31*lower;
  gl_FragColor=vec4(col,1.);
 }`});
 return shader
};
function ribbon(pairs,closed=false){
 const p=[],uv=[],idx=[];
 for(let i=0;i<pairs.length;i++)for(let j=0;j<pairs[i].length;j++){
  p.push(...pairs[i][j]);uv.push(i/(pairs.length-1),j/(pairs[i].length-1));
  const n=pairs[i].length;
  if(i&&j){const k=n*i+j;idx.push(k-n-1,k-1,k,k-n-1,k,k-n)}
 }
 const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(p,3));g.setAttribute('uv',new T.Float32BufferAttribute(uv,2));g.setIndex(idx);g.computeVertexNormals();return g
}
function staticBatch(parent){
 // Static parts are batched by finish. Wheels, glass cards and headlights keep separate transforms.
 const groups=new Map;
 for(const m of parent.children.slice()){
  if(!m.isMesh||m.userData.skip)continue;
  m.updateMatrix();
  const geo=m.geometry.index?m.geometry.toNonIndexed():m.geometry.clone();
  geo.applyMatrix4(m.matrix);
  const group=groups.get(m.material)||[];group.push(geo);groups.set(m.material,group);parent.remove(m);
 }
 for(const [mat,arr] of groups){
  const merged=mergeGeometries(arr);if(!merged)throw Error('Batch attribute mismatch');
  parent.add(new T.Mesh(merged,mat));
  for(const g of arr)g.dispose()
 }
}
function lampTexture(){
 const c=document.createElement('canvas');c.width=c.height=144;
 const g=c.getContext('2d'),fill=g.createRadialGradient(72,72,0,72,72,72);
 for(const [p,a] of [[0,1],[.075,.76],[.17,.38],[.42,.08],[.64,.032],[1,0]])fill.addColorStop(p,'rgba(255,255,255,'+a+')');
 g.fillStyle=fill;g.fillRect(0,0,144,144);return new T.CanvasTexture(c)
}
export function coupe(){
 const root=new T.Group(),shell=new T.Group(),wheels=[];
 root.add(shell);shell.name='Copper body';
 const phase={value:0},paint=chrome(0,phase),clear=chrome(1,phase),nickel=chrome(2,phase);
 const trim=lit('#111126'),rubber=lit('#070916'),vent=lit('#050617'),red=lit('#ff204d'),white=lit('#dbfaff'),gold=lit('#fb8623'),cyan=lit('#20b8e5'),steel=lit('#596689'),plate=lit('#201634'),silver=lit('#b7c1e9');
 const hub=lit('#313458'),smoke=lit('#211e36'),blue=lit('#5077ad');
 function obj(parent,g,mat,x=0,y=0,z=0){const m=new T.Mesh(g,mat);m.position.set(x,y,z);parent.add(m);return m}
 function cube(x,y,z,w,h,d,col,round=0,group=shell){return obj(group,round?new RoundedBoxGeometry(w,h,d,2,round):new T.BoxGeometry(w,h,d),col,x,y,z)}
 function pipe(pts,r,mat,group=shell,n=7){
  const path=new T.CatmullRomCurve3(pts.map(p=>V(...p)));
  return obj(group,new T.TubeGeometry(path,Math.max(2,pts.length*3),r,n,false),mat)
 }
 function sheet(a,mat){mat.side=T.DoubleSide;return obj(shell,ribbon(a),mat)}
 // Cross sections follow a compact, long-hood coupe body, front at negative Z.
 const stations=[[-2.292,.78,.49,.03],[-2.235,.935,.527,.035],[-2.103,.956,.579,.075],[-1.75,.982,.646,.113],[-1.414,1.006,.681,.146],[-1.12,.995,.721,.09],[-.92,.977,.752,.052],[-.69,.966,.765,.035],[.17,.961,.755,.033],[.77,1.,.776,.062],[1.4,1.039,.815,.071],[1.836,1.027,.813,.042],[2.16,1.002,.783,.036],[2.239,.986,.75,.034],[2.27,.938,.701,.031]];
 const surface=stations.map(([z,w,h,delta])=>{
  const u=[[0,h],[.37,h-.011],[.53,h-.009],[.66,h+.27*delta],[.805,h+.89*delta],[.865,h+delta],[.91,h+delta-.022],[.969,h-.034],[.993,h-.079],[1,h-.114],[.992,h-.17],[.956,.32],[.963,.25],[.975,.18],[.943,.155],[.747,.142],[0,.135]];
  return [...u,...u.slice(0,-1).reverse().map(([a,b])=>[-a,b])].map(([x,y])=>[w*x,y,z])
 });
 sheet(surface,paint);
 // End caps are independent flat panels with dark inset fascias.
 for(let [z,w,h] of [[-2.257,1.71,.367],[2.247,1.864,.52]]){
  cube(0,.16+h/2,z,w,h,.091,paint,.034);
  cube(0,.156,z,w+.06,.067,.17,trim,.023)
 }
 cube(0,.205,0,1.65,.14,3.86,rubber,.02);
 cube(0,.391,-2.311,1.763,.158,.06,vent,.023);
 cube(0,.241,-2.313,1.131,.099,.063,trim,.019);
 cube(0,.151,-2.295,1.872,.051,.251,nickel,.023);
 cube(0,.506,-2.303,.176,.018,.017,gold);
 for(let j=0;j<26;j++)cube((j-12.5)*.039,.243,-2.347,.011,.074,.009,steel);
 // Glazing is split into five panels, bordered by painted structural pillars.
 const roof=[[-.982,.78,.778],[-.86,.799,.849],[-.387,.733,1.192],[-.266,.696,1.258],[-.091,.687,1.287],[.444,.681,1.286],[.70,.707,1.232],[.881,.737,1.13],[1.418,.816,.85],[1.581,.852,.801]];
 const canopy=roof.map(([z,w,h])=>[[-w-.047,.782,z],[-w,h-.036,z],[-.96*w,h-.017,z],[0,h+.019,z],[.96*w,h-.017,z],[w,h-.036,z],[w+.047,.782,z]]);
 sheet(canopy,clear);
 sheet(roof.slice(3,7).map(([z,w,h])=>[[-w,h-.012,z],[-.94*w,h+.016,z],[0,h+.035,z],[.94*w,h+.016,z],[w,h-.012,z]]),paint);
 for(let s of [-1,1]){
  pipe(roof.map(([z,w,h])=>[w*s,h-.015,z]),.035,paint);
  pipe(roof.slice(1,-1).map(([z,w,h])=>[(w+.049)*s,.779,z]),.023,nickel);
  pipe([[s*.775,.789,.30],[s*.717,1.015,.37],[s*.689,1.271,.46]],.042,trim);
  pipe([[s*.892,.787,.945],[s*.777,1.024,.927],[s*.706,1.22,.672]],.073,paint);
  pipe([[s*.805,.809,-.718],[s*.984,.8,-.624],[s*1.057,.854,-.58]],.028,trim);
  cube(s*1.085,.861,-.61,.236,.104,.149,paint,.05).rotation.y=s*-.18;
  cube(s*1.083,.86,-.535,.202,.075,.019,clear,.008).rotation.y=s*-.18;
  // Side skirts, rocker lights, door seams and intake blades.
  cube(s*.983,.184,0,.089,.097,1.976,trim,.033);
  cube(s*1.022,.205,0,.014,.019,1.855,gold);
  cube(s*.968,.641,.509,.018,.041,.204,nickel,.008);
  pipe([[.961*s,.75,.745],[.982*s,.626,.775],[.944*s,.338,.641],[.95*s,.266,.553],[.94*s,.267,-.787],[.948*s,.35,-.812],[.976*s,.64,-.72],[.95*s,.739,-.697]],.008,trim);
  for(let j=0;j<3;j++)cube(.967*s,.56-j*.059,-.891,.02,.023,.202,vent,.005).rotation.x=.209;
  cube(.962*s,.416,.834,.049,.26,.27,trim,.039).rotation.x=.21;
  for(let j=0;j<3;j++)cube(.991*s,.494-j*.056,.837,.013,.019,.215,steel);
  const hood=[[-2.15,.598],[-1.78,.67],[-1.407,.701],[-1.11,.74],[-.981,.767]];
  pipe(hood.map(([z,y])=>[s*(.49+.12*(z+2)),y,z]),.009,nickel);
  cube(s*.467,.719,-1.292,.207,.016,.28,vent,.007).rotation.x=-.102;
  for(let j=0;j<4;j++)cube(s*.468,.714+.007*j,-1.39+.066*j,.181,.012,.032,steel);
  // Lamps sit in an unbroken low slot, with small vertical daylight markers.
  for(let y of [.372,.414])cube(.623*s,y,-2.347,.408,.021,.013,white,.005);
  cube(.84*s,.351,-2.345,.027,.12,.013,cyan,.006);
  cube(.738*s,.239,-2.298,.26,.107,.101,vent,.023);
  for(let j=0;j<3;j++)cube(.734*s,.212+.025*j,-2.353,.222,.01,.01,steel);
  for(let z of [-1.417,1.417]){
   const edge=Array.from({length:23},(_,i)=>{
    const a=-.316+i/22*(PI+.632);return [s*(z>0?1.018:.997),.365+.409*Math.sin(a),z+.415*Math.cos(a)]
   });
   pipe(edge,.032,nickel);pipe(edge.map(([x,y,z])=>[x+s*.015,y+.024,z]),.016,paint)
  }
  cube(s*.78,.835,2.097,.062,.15,.167,trim,.011);
  cube(s*.926,.927,2.123,.035,.14,.318,paint,.017);
  cube(s*.749,.329,2.296,.27,.019,.015,gold);
  for(let j=0;j<2;j++){
   const x=s*(.596+j*.162);
   obj(shell,new T.CylinderGeometry(.077,.079,.18,28),nickel,x,.238,2.297).rotation.x=PI/2;
   obj(shell,new T.CylinderGeometry(.061,.061,.181,28),vent,x,.238,2.303).rotation.x=PI/2
  }
 }
 cube(0,.937,2.111,1.875,.049,.218,nickel,.017).rotation.x=.14;
 cube(0,.946,2.211,1.859,.033,.047,paint,.009);
 cube(0,.58,2.293,1.864,.207,.043,trim,.02);
 cube(0,.629,2.319,1.781,.036,.022,red,.008);
 for(let i of [-1,1]){
  for(let y of [.532,.574])cube(i*.623,y,2.318,.531,.019,.025,red,.009);
  for(let j=0;j<3;j++)cube(i*(.752+.058*j),.558,2.328,.022,.14,.015,red,.005).rotation.z=i*.26
 }
 cube(0,.243,2.304,.922,.118,.14,rubber,.027);
 for(let i=-3;i<=3;i++)cube(i*.119,.186,2.284,.019,.182,.228,nickel,.007).rotation.x=.27;
 const face=document.createElement('canvas');face.width=512;face.height=144;
 const a=face.getContext('2d');a.fillStyle='#f4b240';a.fillRect(0,0,512,144);a.fillStyle='#191723';a.font='900 108px Menlo, monospace';a.textAlign='center';a.fillText('NL 017',256,113);
 const tex=new T.CanvasTexture(face);tex.colorSpace=T.SRGBColorSpace;tex.anisotropy=4;
 cube(0,.40,2.313,.54,.179,.043,trim,.016);
 obj(shell,new T.PlaneGeometry(.49,.136),new T.MeshBasicMaterial({map:tex}),0,.402,2.338);
 staticBatch(shell);
 const spriteTex=lampTexture();
 function glow(x,y,z,w,h,color,opacity){
  const material=new T.SpriteMaterial({map:spriteTex,color,transparent:true,opacity,blending:T.AdditiveBlending,depthWrite:false,toneMapped:false});
  const sprite=new T.Sprite(material);sprite.position.set(x,y,z);sprite.scale.set(w,h,1);shell.add(sprite);return sprite
 }
 for(let s of [-1,1]){
  for(let z of [-1.417,1.417]){
   const g=new T.Group();root.add(g);g.position.set(s*.938,.365,z);
   function cyl(r,len,x,mat){const m=obj(g,new T.CylinderGeometry(r,r,len,44),mat,x,0,0);m.rotation.z=PI*.5;return m}
   function ring(r,diam,x,mat){const m=obj(g,new T.TorusGeometry(r,diam,8,60),mat,x,0,0);m.rotation.y=PI*.5;return m}
   cyl(.345,.229,0,rubber);ring(.306,.057,.062*s,rubber);ring(.33,.013,.107*s,smoke);cyl(.274,.245,0,nickel);
   cyl(.249,.256,0,vent);cyl(.218,.262,0,hub);
   ring(.27,.015,.129*s,silver);ring(.246,.007,.133*s,gold);ring(.18,.008,.132*s,steel);
   for(let j=0;j<10;j++){
    const a=j*PI/5;
    for(let k of [-1,1]){
     const ang=a+k*.065;
     cube(s*.144,.157*Math.cos(ang),.157*Math.sin(ang),.026,.186,.021,nickel,0,g).rotation.x=ang+k*.13;
    }
    if(j%2===0)cyl(.011,.024,.165*s,silver).position.set(.159*s,.048*Math.cos(a),.048*Math.sin(a))
   }
   cyl(.065,.3,0,nickel);cyl(.038,.328,0,gold);
   staticBatch(g);wheels.push([g,z<0])
  }
  glow(s*.658,.4,-2.366,2.49,1.09,'#69eaff',.51);
  glow(s*.64,.4,-2.386,2.37,.085,'#c2edff',.78);
  glow(s*.693,.597,2.352,1.64,.831,'#ff002b',.48);
  glow(s*.65,.598,2.364,2.48,.094,'#ff1545',.75)
 }
 root.name='Nightline · 017';
 return {root,shell,animate(t,d,speed,turn,roll){
  phase.value=d*.41+.11*t;
  shell.position.y=.006*Math.sin(13*t)*speed/32;shell.rotation.z=roll;
  for(const [wheel,front] of wheels){wheel.rotation.order='YXZ';wheel.rotation.x=-d/.365;if(front)wheel.rotation.y=turn}
 }}
}

