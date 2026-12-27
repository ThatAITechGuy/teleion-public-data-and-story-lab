(async()=>{
 const frame=document.querySelector('canvas');
 const c=frame.getContext('2d',{alpha:false}),r=new T.WebGLRenderer({antialias:false,preserveDrawingBuffer:true,powerPreference:'high-performance'});
 const draw=await make(r);
 window.shoot=({t,w=1920,h=1080,q=.961,clean=false})=>{
  window.clean=clean;
  if(frame.width!==w||frame.height!==h){frame.width=w;frame.height=h}
  c.save();c.setTransform(w/1920,0,0,h/1080,0,0);draw(c,t);c.restore();
  return q?frame.toDataURL('image/jpeg',q):frame.toDataURL('image/png')
 }
})().catch(e=>{window.failed=e.message;console.error(e.stack)})

