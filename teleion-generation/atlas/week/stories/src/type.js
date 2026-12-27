export const mix=(a,b,t)=>a+(b-a)*t,sat=x=>Math.max(0,Math.min(1,x)),sm=(a,b,t)=>{let x=sat((t-a)/(b-a));return x*x*(3-2*x)};
export const fonts={serif:'Georgia, serif',plain:'-apple-system, BlinkMacSystemFont, Helvetica, Arial, sans-serif',mono:'Menlo, "Courier New", monospace',bold:'"Avenir Next Condensed","Arial Narrow",sans-serif'};
export const paper='#fff9ec',ice='#75e7e5',gold='#ffbd74',ink='#07131e',soft='#b6c8d3';
export function write(c,str,x,y,size,color=paper,weight=500,f='plain',align='left',track=0){
 c.save();c.font=weight+' '+size+'px '+fonts[f];c.fillStyle=color;c.textAlign=align;
 if(track)c.letterSpacing=track+'px';c.fillText(str,x,y);c.restore()
}
export function box(c,x,y,w,h,color,rad=0){
 c.fillStyle=color;
 if(rad){c.beginPath();c.roundRect(x,y,w,h,rad);c.fill()}else c.fillRect(x,y,w,h)
}
export function stroke(c,x,y,X,Y,color,size=2){c.lineWidth=size;c.strokeStyle=color;c.beginPath();c.moveTo(x,y);c.lineTo(X,Y);c.stroke()}
export function spot(c,x,y,r,color,solid=true,width=3){c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.lineWidth=width;c.strokeStyle=c.fillStyle=color;if(solid)c.fill();else c.stroke()}
export function layer(c,a,fn){if(a<=0)return;c.save();c.globalAlpha*=sat(a);fn();c.restore()}
export function darken(c,x,y,w,h,col='#02070e',opacity=.9){
 const g=c.createLinearGradient(x,y,x,y+h);g.addColorStop(0,col);g.addColorStop(1,col+'00');
 layer(c,opacity,()=>box(c,x,y,w,h,g))
}
export function tag(c,x,y,str,color=ice){
 c.save();c.font='600 26px '+fonts.mono;
 box(c,x,y-37,c.measureText(str).width+43,55,'#061321e8',7);
 write(c,str,x+20,y,26,color,600,'mono');c.restore()
}
export function final(c,t,span){layer(c,sm(span-.51,span,t),()=>box(c,0,0,1920,1080,'#030810'))}

