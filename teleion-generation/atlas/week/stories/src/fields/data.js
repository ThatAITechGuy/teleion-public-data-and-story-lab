export const mix=(a,b,t)=>a+(b-a)*t;
export const clamp=(x,a=0,b=1)=>Math.min(b,Math.max(a,x));
export function sm(a,b,t){const x=clamp((t-a)/(b-a));return x*x*(3-2*x)}
export function lerp(rows,pos,offset){
 const i=Math.max(0,Math.floor(pos)),j=Math.min(i+1,rows.length-1);
 return mix(rows[i][offset],rows[j][offset],pos-i)
}
export function readRow(rows,pos){return rows[0].map((_,j)=>lerp(rows,pos,j))}
async function unzip(source){
 const body=Uint8Array.fromBase64?Uint8Array.fromBase64(source):Uint8Array.from(atob(source),c=>c.charCodeAt(0));
 return new Uint8Array(await new Response(new Blob([body]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer())
}
function csv(source){return source.trim().split('\n').slice(1).map(line=>line.split(',').map(Number))}
export async function loadData(){
 const [numbers,...fields]=await Promise.all(window.packed.map(unzip));
 delete window.packed;
 for(const frame of fields)for(let i=2;i<frame.length;i++)if(i%256>1)frame[i]=frame[i]+2*frame[i-1]-frame[i-2];
 const raw=JSON.parse(new TextDecoder().decode(numbers));
 const d={raw,fields};
 for(const f of Object.keys(raw))d[f.split('.')[0]]=f.endsWith('.csv')?csv(raw[f]):JSON.parse(raw[f]);
 return d;
}
// Index into the sampled data. The hold at the end leaves time to compare.
export function phase(ch,t){
 return ch===4?clamp((t-3.75)/11.25):clamp(t/15);
}
export function liftAt(t){return sm(1.35,8.8,t)}
export const number=(x,digit=0)=>x.toLocaleString('en-US',{minimumFractionDigits:digit,maximumFractionDigits:digit});
export const years=t=>phase(4,t)*19;
export const progress=(ch,t)=>phase(ch,t)*[1200,7200,200,1,19][ch];
export const palette=['#f3af61','#83e0d4','#d2a6fc'];
export const chapterNames=['Three bodies','The butterfly','A field of spots','City in layers','Stellar debris'];
export const sources=['Chenciner & Montgomery, 2000','Lorenz, 1963','Pearson, 1993','Teleion Labs original','Vink et al., 2022'];
export const urls=['https://arxiv.org/abs/math/0011268','https://cdanfort.w3.uvm.edu/research/lorenz-1963.pdf','https://arxiv.org/abs/patt-sol/9304003',null,'https://arxiv.org/abs/2201.08911'];
export const descriptions=[
 'Take the same three unit masses. Increase every initial velocity by one percent and compare both runs at the same times.',
 'Start two Lorenz systems with a difference of 0.00001 in Y. When do their paths separate by one model unit?',
 'Follow the same tiny patch on a periodic grid. Change one rate and watch the pattern spread, crowd or disappear.',
 'Lift the train, track, rooftops and façades away from the quay while the traffic keeps moving. This city is fictional.',
 'Compare a circular shell to a shell shaped by the 18 published forward shock rates of Cassiopeia A.'
];
export const pairLabels=(ch,mode=0)=>[
 ['Published initial conditions','All initial velocities +1%'],
 ['Initial Y = 1.00000','Initial Y = 1.00001'],
 ['k = 0.059  ·  reference',mode?'k = 0.060  ·  control':'k = 0.056  ·  variant'],
 ['Assembled','Exploded view'],
 ['Uniform mean','18 angular sectors']
][ch];
export function measures(d,ch,t,mode=0){
 const p=progress(ch,t);
 if(ch===0){
  const row=readRow(d.orbit,p);
  const dx=b=>Math.max(...[0,2,4].map(i=>Math.hypot(row[b+i]-d.orbit[0][b+i],row[b+i+1]-d.orbit[0][b+i+1])));
  return [number(p/400,3)+' T', ...[1,7].map(b=>(dx(b)>0&&dx(b)<.0001?dx(b).toExponential(2):number(dx(b),4))+' max. offset')];
 }
 if(ch===1){
  const row=readRow(d.lorenz,p);
  const delta=Math.hypot(row[1]-row[4],row[2]-row[5],row[3]-row[6]);
  return ['t = '+number(p/100,2), ...[1,4].map(b=>'Y = '+number(row[b+1],3)),delta];
 }
 if(ch===2){
  const i=Math.round(p);
  return [number(i*100)+' steps',...['pearson-stats',mode?'k600-stats':'k560-stats'].map(k=>number(d[k][i][3]*100,2)+'% with U < 0.5')];
 }
 if(ch===3)return [number(t,1)+' s','Seed 17',number(liftAt(t)*100)+'% apart'];
 return [t<3.75?'Artistic opening':number(years(t),1)+' years','+'+number(d.expansion.mean*years(t),2)+'% radius',number(.1518*years(t),2)+'% to '+number(.276*years(t),2)+'%'];
}

