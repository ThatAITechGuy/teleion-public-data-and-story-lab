import * as T from 'three';
import {gravity} from './astro/gravity.js';
import {turbulence} from './astro/common.js';
import {integrate} from './astro/geodesics.js';
import {relief} from './fields/relief.js';
import {PrintPass} from './fields/materials.js';
import {ink,paper,ice,gold,soft,write,box,spot,stroke,layer,darken,tag,final,sm,sat,mix} from './type.js';
const PI=Math.PI;
export async function light(r){
 const draw=await gravity(r,turbulence());
 const curve=[],alpha=.215,b=4.5;
 integrate(b,1800,Math.PI-alpha,(i,u)=>{
  if(!u)return;
  const phi=alpha+(PI-alpha)*i/1800,x=Math.cos(phi)/u,y=Math.sin(phi)/u;
  if(x<10.5)curve.push([x,y])
 });
 curve.reverse();
 function render(c,s,fx,roll,pitch,lens,w=1920,h=1080,x=0,y=0){
  const ratio=c.canvas.width/1920;
  const tw=Math.round(w*ratio),th=Math.round(h*ratio);
  if(r.domElement.width!==tw||r.domElement.height!==th)r.setSize(tw,th,false);
  const amt=s/15;
  const yaw=roll-(.32-.61*amt+.23*Math.sin(amt*6.16));
  const lift=pitch-(.155+.282*amt+.067*Math.sin(amt*6.24));
  const zoom=mix(10.24,3.41,sm(-.13,1.09,amt))/lens;
  draw(r,{t:s,style:0,fx,light:-.22,w:tw,h:th,zoom,yaw,pitch:lift});
  c.drawImage(r.domElement,x,y,w,h)
 }
 function schematic(c,t){
  box(c,0,0,1920,1080,'#07141f');
  const X=x=>790+x*87,Y=y=>738-y*87;
  for(let i=-10;i<15;i++)stroke(c,X(i),232,X(i),931,'#162737',1);
  for(let i=-2;i<7;i++)stroke(c,0,Y(i),1920,Y(i),'#162737',1);
  write(c,'ONE DISK     /     02',80,94,26,gold,600,'mono');
  write(c,'Follow one ray',76,178,70,paper,400,'serif');
  write(c,'SIDE VIEW     /     GEOMETRIC UNITS',1834,87,23,soft,500,'mono','right');
  for(const j of [-1,1]){
   const p=c.createLinearGradient(X(3*j),0,X(8.9*j),0);
   p.addColorStop(0,'#ffead0');p.addColorStop(.3,'#ed9045');p.addColorStop(1,'#cb4a2343');
   c.save();c.shadowColor='#fe7628';c.shadowBlur=34;box(c,X(j*3),Y(0)-5,6.1*j*87,10,p);c.restore()
  }
  spot(c,X(0),Y(0),87,'#010408');spot(c,X(0),Y(0),87,'#b4b9b9',false,1.25);
  write(c,'BLACK HOLE',X(0),Y(0)+142,27,soft,550,'mono','center');
  const points=curve.map(q=>[X(q[0]),Y(q[1])]),a=points[0],b=points.at(-1);
  stroke(c,a[0],a[1]+16,a[0],a[1]+73,'#ffce8c');
  write(c,'Far side',a[0],a[1]+120,36,gold,500,'plain','center');
  write(c,'Near side',X(5.65),a[1]+120,36,gold,500,'plain','center');
  spot(c,...a,11,gold);
  const lengths=[0];for(let i=1;i<points.length;i++)lengths.push(lengths.at(-1)+Math.hypot(points[i][0]-points[i-1][0],points[i][1]-points[i-1][1]));
  const u=sm(25.9,30.04,t),distance=lengths.at(-1)*u;
  const pos=Math.max(1,lengths.findIndex(v=>v>=distance));
  function path(n,color,size){
   c.beginPath();c.moveTo(...points[0]);for(let i=1;i<=n;i++)c.lineTo(...points[i]);c.strokeStyle=color;c.lineWidth=size;c.stroke()
  }
  c.save();c.setLineDash([11,10]);path(points.length-1,'#5a8194',2.5);c.restore();
  c.save();c.shadowColor=ice;c.shadowBlur=13;path(pos,ice,5);spot(c,...points[pos],10,paper);c.restore();
  const ax=b[0],ay=b[1];
  box(c,ax+9,ay-28,72,56,'#94cfcf',9);box(c,ax-8,ay-18,19,36,paper,2);box(c,ax+42,ay-41,28,17,paper,4);
  write(c,'To the camera',ax+65,ay+99,31,ice,500,'plain','right');
  const p=points[Math.round(points.length*.52)];layer(c,sm(27.7,28.65,t),()=>{write(c,'Curved light path',p[0]+17,p[1]-137,35,ice);stroke(c,p[0]+17,p[1]-114,p[0]+5,p[1]-13,ice)});
  write(c,'Numerical ray path  ·  distances in Schwarzschild radii',77,1005,26,soft,400,'mono')
 }
 return function(c,t){
  const key=t<9.6?0:t<14?1:t<20?2:t<25?3:t<31?4:t<36.2?5:6;
  if(key===4){schematic(c,t);return}
  if(key===6){
   box(c,0,0,1920,1080,ink);write(c,'One disk. Two views.',960,134,80,paper,400,'serif','center');
   for(let side=0;side<2;side++){
    const x=18+side*950;
    render(c,t*.318,!!side,0,alpha,11.7,934,650,x,205);
    write(c,side?'LIGHT BENDS':'STRAIGHT RAYS',x+467,920,29,side?gold:ice,600,'mono','center',2)
   }
   write(c,'TELEION LABS     /     ONE DISK',960,1010,23,soft,500,'mono','center',2);final(c,t,40);return
  }
  const lens=key===0?mix(8.97,7.64,sm(0,9.6,t)):key===5?mix(7.64,6.14,sm(31,36.2,t)):7.64;
  const pitch=alpha+(key===2?.522*Math.sin(PI*(t-14)/6)**2:0);
  const roll=key===0?mix(.3,0,sm(0,4.37,t)):0;
  const u=t*.319;
  if(key===1||key===3){
   const frac=key===1?sm(10.8,13.3,t):1-sm(21.62,24.12,t);
   if(frac<1)render(c,u,true,roll,pitch,lens);
   if(frac>0){
    c.save();c.beginPath();c.rect(0,0,1920*frac,1080);c.clip();render(c,u,false,roll,pitch,lens);c.restore()
   }
   if(frac>.002&&frac<.998){stroke(c,frac*1920,0,frac*1920,1080,'#eff5dd',3);spot(c,frac*1920,540,13,paper)}
  }else render(c,u,key!==2,roll,pitch,lens);
  if(window.clean)return;
  darken(c,0,0,1920,203,'#030b13',.76);darken(c,0,1080,1920,-226,'#030b13',.82);
  write(c,'TELEION LABS   /   ONE DISK',77,81,24,paper,550,'mono','left',2);
  const straight=t>12.25&&t<22.85;
  write(c,straight?'STRAIGHT RAYS':'LIGHT BENDING ON',1841,82,25,straight?ice:gold,600,'mono','right',1);
  if(t<5.6)layer(c,1-sm(3.78,5.55,t),()=>{write(c,'One disk',75,957,98,paper,400,'serif');write(c,'Why do we see an arch?',78,1014,35,ice)});
  if(key===2)write(c,'A flat disk seen from different angles',76,983,47,paper,500);
  const marker=key===5?sm(31,31.95,t):sm(4.4,5.49,t)*(1-sm(8.87,9.52,t));
  layer(c,marker,()=>{
   const x=960,y=540-b/lens*540;
   spot(c,x,y,16,'#091d32');spot(c,x,y,10,ice);spot(c,x,y,24+5*Math.sin(t*3.1),'#d6ffef',false,2);
   stroke(c,x+16,y-17,x+89,y-76,ice,2.6);stroke(c,x+89,y-76,x+169,y-76,ice,2.6);
   tag(c,x+172,y-69,key===5?'FAR SIDE OF THE DISK':'A SECOND RING?',ice)
  })
 }
}
async function unpack(raw){
 const a=Uint8Array.fromBase64?Uint8Array.fromBase64(raw):Uint8Array.from(atob(raw),c=>c.charCodeAt(0));
 const out=new Uint8Array(await new Response(new Blob([a]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer());
 for(let i=2;i<out.length;i++)if(i%256>1)out[i]=out[i]+2*out[i-1]-out[i-2];
 return out
}
export async function spots(r){
 const [a,b]=await Promise.all(window.fields.map(unpack));delete window.fields;
 const d={fields:[a,b]},draw=relief(d),pass=new PrintPass(2);
 const count=n=>n.toLocaleString('en-US');
 return function(c,t){
  if(window.clean){
   const w=c.canvas.width,h=c.canvas.height;
   if(r.domElement.width!==w||r.domElement.height!==h)r.setSize(w,h,false);
   pass.begin(r,w,h);draw(r,{w,h,t:t<15?5.87:13.15,zoom:1.84,angle:t<15?-.33:.229,style:t<15?0:1,side:0,mode:0,flat:false,late:false});
   pass.finish(r,0,.15);c.drawImage(r.domElement,0,0,1920,1080);return;
  }
  const z=t<5.6?0:t<10.4?1:t<15.2?2:t<20?3:t<25.1?4:t<31?5:6;
  box(c,0,0,1920,1080,ink);
  write(c,'TELEION LABS   /   ONE THOUSANDTH',72,76,24,ice,600,'mono','left',2);
  write(c,'GRAY–SCOTT    /    256 × 256',1850,76,24,soft,500,'mono','right');
  const intro=sm(0,5.4,t);
  let step=z<4?0:z===4?Math.round(1000*sm(20,25.1,t)):Math.round(1000+19000*sm(25.1,31,t));
  const idx=step<=1000?step/10:100+(step-1000)/100;
  const it=idx*15/290;
  const arr=window.fraction;
  let msg=z===0?'Which side will spread?':z===1?'Both start with the same square.':z===2?'Only the removal rate changes.':z===3?'A difference of 0.001':z===4?'Watch the right side.':z===5?'The left side keeps growing.':'How much of each grid has U below 0.5?';
  write(c,msg,70,167,61,paper,400,'serif');
  const move=t<5.6?mix(2.1,2.76,intro):mix(2.76,.383,sm(5.6,9.55,t));
  const magn=z<=1?move:z===2?mix(.383,2.23,sm(10.72,16.1,t)):z<4?2.23:z===4?mix(2.23,1.97,sm(20,25.1,t)):mix(1.97,1.11,sm(25.1,29.1,t));
  const top=223,W=881,H=613;
  const px=c.canvas.width/1920,w=Math.round(W*px),h=Math.round(H*px);
  if(r.domElement.width!==w||r.domElement.height!==h)r.setSize(w,h,false);
  for(let side=0;side<2;side++){
   const x=65+side*909,color=side?gold:ice;
   pass.begin(r,w,h);
   draw(r,{w,h,t:it,zoom:magn,angle:mix(.03,.41,sm(0,35,t)),style:0,side,mode:0,flat:false,late:false});
   pass.finish(r,0,.09);c.drawImage(r.domElement,x,top,W,H);
   tag(c,x+24,top+57,(side?'B':'A')+(z>1?(side?'     k = 0.060':'     k = 0.059'):''),color);
   if(z===1)tag(c,x+24,top+H-30,'20 × 20 CELLS',color);
   if(z>=6){
    let v=arr[side][Math.round(idx)]*100;
    const show=side?sm(38.32,38.98,t):sm(32.54,33.54,t);
    const label=show<.035?'?':v.toFixed(2)+'%';
    write(c,label,x,948,78,color,400,'serif');
    box(c,x+306,920,520,13,'#304152',4);if(show>0&&v>0)box(c,x+306,920,v*5.2*show,13,color,4);
    write(c,'0%',x+306,973,23,soft,500,'mono');write(c,'100%',x+827,973,23,soft,500,'mono','right')
   }
  }
  if(z===0)write(c,'Two grids. One small change.',76,963,44,soft);
  if(z===1)write(c,'Each grid contains 65,536 cells.',76,963,43,soft);
  if(z===2||z===3){
   write(c,'0.060   −   0.059',80,963,61,soft,550,'mono');
   if(z===3)layer(c,sm(15.56,18.85,t),()=>write(c,'=   0.001',790,963,77,gold,600,'mono'))
  }
  if(z===4||z===5){write(c,'Step '+count(Math.round(step/(step<1000?10:100))*(step<1000?10:100)),76,962,47,ice,550,'mono');write(c,'Height rises as U falls',1840,961,36,paper,450,'plain','right')}
  if(z===6)write(c,'20,000 steps   /   Same initial noise, same feed rate',77,1033,23,soft,500,'mono');
  final(c,t,40)
 }
}

