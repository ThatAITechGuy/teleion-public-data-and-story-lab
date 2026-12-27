import * as T from 'three';
import {xyz,R} from './road.js';
export function structures(scene){
 const bars=[];
 const V=new T.Vector3(0,1,0);
 function link(p,q,r,color,width=r){
  const at=p.clone().lerp(q,.5),scale=new T.Vector3(r,p.distanceTo(q),width);
  const rot=new T.Quaternion().setFromUnitVectors(V,q.clone().sub(p).normalize());
  bars.push([new T.Matrix4().compose(at,rot,scale),color])
 }
 const add=(a,b,w,c,d)=>link(xyz(...a),xyz(...b),w,c,d);
 // The bridge fans descend toward the rail on the same side as their tower.
 for(let base of [835,947]){
  for(let sign of [-1,1]){
   const x=9.4*sign,col=sign===1?'#46e2f3':'#f62b6b';
   add([base,x,0],[base,x,34],1.14,'#342847',1.7);
   add([base,x-sign*.594,.5],[base,x-sign*.594,34],.102,col,.44);
   for(let side of [-1,1]){
    add([base+.9*side,x,.5],[base+.9*side,x,33.7],.26,col,.082);
    for(let i=0;i<12;i++){
     const y=20+i*.98,at=base+side*(8+i*3.72);
     const p=xyz(base+.72*side,x,y),q=xyz(at,sign*9.88,.93);
     link(p,q,.112,'#4d456b');link(p.clone().add(xyz(base,0,0).normalize().multiplyScalar(-sign*.061)),q,.042,col);
     add([at,sign*8.04,.087],[at,sign*9.97,.84],.48,'#35344b')
    }
   }
   add([base,x,34],[base,x,34.4],.33,'#ff2144')
  }
  add([base,-9.4,24],[base,9.4,24],1.16,'#4b3757',1.16);
  add([base,-9.4,23.4],[base,9.4,23.4],.15,'#f49075',.15)
 }
 for(let [i,at] of [148,369,1031,1195].entries()){
  for(let sign of [-1,1]){
   add([at,sign*8.67,0],[at,sign*8.67,8.74],.279,'#212739');
   add([at-.152,sign*8.67,1.6],[at-.152,sign*8.67,8.74],.047,'#736597');
  }
  for(let y of [7.87,8.71])add([at,-8.8,y],[at,8.8,y],.197,'#23253e');
  for(let j=-8;j<8;j++)add([at,j,7.87+(j%2?0:.84)],[at,j+1,7.87+(j%2?.84:0)],.071,'#47374d');
  for(const side of [-1,1]){
   const g=document.createElement('canvas');g.width=1024;g.height=320;
   const m=g.getContext('2d');
   m.fillStyle=side>0?'#1b4863':'#2a4665';m.fillRect(0,0,1024,320);
   m.strokeStyle='#9ce8f3';m.lineWidth=13;m.strokeRect(8,8,1008,304);
   m.fillStyle='#e0f3f0';m.font='700 89px Arial';
   m.fillText((side>0?['Seaport','Quay 17','East Loop','Old Town']:['North Pier','Riverside','West Pier','Bayview'])[i],46,138,677);
   m.font='600 49px Menlo';m.fillStyle='#8adee8';m.fillText('N  /  '+(17+i)+'    •    '+(side>0?'EXIT':'CITY'),48,248);
   m.fillStyle='#f6c46f';m.beginPath();
   const cx=846;m.moveTo(cx,55);m.lineTo(cx+86,141);m.lineTo(cx+56,167);m.lineTo(cx+22,134);m.lineTo(cx+22,258);
   m.lineTo(cx-22,258);m.lineTo(cx-22,134);m.lineTo(cx-56,167);m.lineTo(cx-86,141);m.closePath();m.fill();
   const map=new T.CanvasTexture(g);map.anisotropy=4;
   const plane=new T.Mesh(new T.PlaneGeometry(5.37,1.68),new T.MeshBasicMaterial({map}));plane.rotation.y=at/R;plane.position.copy(xyz(at-.25,side*3.14,8.17));scene.add(plane);
   add([at-.36,side*3.14-2.6,7.16],[at-.36,side*3.14+2.6,7.16],.055,'#b2edfd')
  }
 }
 const geom=new T.BoxGeometry(1,1,1),mat=new T.MeshBasicMaterial();
 const batch=new T.InstancedMesh(geom,mat,bars.length);
 bars.forEach(([m,col],i)=>{batch.setMatrixAt(i,m);batch.setColorAt(i,new T.Color(col).convertLinearToSRGB())});
 scene.add(batch)
}

