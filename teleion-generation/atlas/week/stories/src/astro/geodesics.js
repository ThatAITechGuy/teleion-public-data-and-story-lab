// Geometric units with the Schwarzschild radius set to 1. See Bruneton (2020),
// equation 8. This table belongs to a fixed observer in the distant limit.
// Integrate using u = 1/r, φ in the plane containing the ray and the origin.
export const critical=Math.sqrt(27/4),impactScale=.032;
export function integrate(b,steps,angle,emit){
 let u=0,v=1/b,escaped=-1,captured=-1,drift=0;
 const h=angle/steps,accel=u=>u*(1.5*u-1);
 if(emit)emit(0,0);
 for(let i=1;i<=steps;i++){
  if(escaped<0&&captured<0){
   const pu=u;
   const a=v,k=accel(u);
   const c=v+h*.5*k,l=accel(u+h*.5*a);
   const d=v+h*.5*l,m=accel(u+h*.5*c);
   const e=v+h*m,n=accel(u+h*d);
   u+=h*(a+2*c+2*d+e)/6;v+=h*(k+2*l+2*m+n)/6;
   drift=Math.max(drift,Math.abs(v*v+u*u*(1-u)-1/(b*b)));
   if(u<=0){escaped=(i-1+pu/(pu-u))*h;u=0}
   if(u>=1){captured=(i-1+(1-pu)/(u-pu))*h;u=1}
  }
  if(emit)emit(i,u);
 }
 return {impact:b,escaped,captured,drift}
}
export function rays(width=3072,steps=512){
 const upper=4*Math.PI,lo=Math.asinh((.22-critical)/impactScale),hi=Math.asinh((32.-critical)/impactScale);
 const u=new Float32Array(width*(steps+1)),exit=new Float32Array(width);
 for(let x=0;x<width;x++){
  const b=critical+impactScale*Math.sinh(lo+(hi-lo)*x/(width-1));
  const result=integrate(b,steps,upper,(i,v)=>u[i*width+x]=v);
  exit[x]=result.escaped;
 }
 return {u,exit,width,steps,upper,lo,hi}
}

