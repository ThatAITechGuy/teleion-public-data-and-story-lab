import fs from 'node:fs';
import zlib from 'node:zlib';
import {build} from 'esbuild';
for(const key of process.argv.slice(2)){
 const cd=key==='night';
 const inline='import * as T from "three";import {'+(cd?'ride':key==='lens'?'light':'spots')+' as make} from "./src/'+(cd?'ride':'explain')+'.js";'+fs.readFileSync('src/frame.js','utf8');
 const pkg=await build({stdin:{contents:inline,resolveDir:process.cwd()},bundle:true,format:'iife',target:'es2022',minify:true,legalComments:'none',write:false});
 const js=pkg.outputFiles[0].text.replaceAll('</script','<\\/script');
 let data='';
 if(key==='spots'){
   const fields=['reference','control'].map(k=>{
    const b=fs.readFileSync('work/'+k+'.u8');
    if(b.length!==291*65536)throw Error('wrong sample count');
    for(let i=b.length-1;i>1;i--)if(i%256>1)b[i]=b[i]-2*b[i-1]+b[i-2];
    return zlib.gzipSync(b,{level:4,mtime:0}).toString('base64')
   });
   const fraction=['reference','control'].map(k=>fs.readFileSync('assets/'+k+'.csv','utf8').trim().split('\n').slice(1).map(line=>+line.split(',')[3]));
   data='window.fields='+JSON.stringify(fields)+';window.fraction='+JSON.stringify(fraction)+';'
 }
 const license=fs.readFileSync('node_modules/three/LICENSE','utf8');
 const p='<!doctype html><meta charset="utf-8"><title>Teleion shot rendering</title><canvas></canvas><details><summary>Three.js license</summary><pre>'+license+'</pre></details><script>'+data+js+'</script>';
 fs.writeFileSync('work/'+key+'.html',p);
 console.log(key,p.length)
}

