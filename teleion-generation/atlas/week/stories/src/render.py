"""Render shots, storyboard proofs or the finished, mixed edition."""
from playwright.sync_api import sync_playwright
from pathlib import Path
import time,subprocess,base64,sys,json,shutil
root=Path(__file__).resolve().parents[1]
spec=json.loads((root/'assets/shots.json').read_text())
def render(key,kind,custom=None):
 dur=spec[key]['duration'];title={'night':'Nightline','lens':'One-Disk','spots':'One-Thousandth'}[key]
 fps=24 if key!='night' else 30
 errors=[];ts=time.monotonic()
 with sync_playwright() as pw:
  b=pw.chromium.launch(channel='chrome',headless=True,args=['--ignore-gpu-blocklist','--disable-backgrounding-occluded-windows','--disable-background-timer-throttling'])
  p=b.new_page(viewport=dict(width=1100,height=700));p.set_default_timeout(95000)
  p.on('pageerror',lambda e:errors.append(str(e)[:1200]));p.on('console',lambda m:errors.append(m.text[:1500]) if m.type=='error' else None)
  p.goto((root/'work'/(key+'.html')).as_uri());p.wait_for_function('!!window.shoot||!!window.failed')
  if errors or p.evaluate('!!window.failed'):raise RuntimeError(errors or p.evaluate('window.failed'))
  def shot(t,w,q):
   data=p.evaluate('o=>shoot(o)',dict(t=t,w=w,h=w*9//16,q=q,clean=kind=='art'))
   if errors:raise RuntimeError(errors[:3])
   if len(data)<100:raise RuntimeError('blank')
   return base64.b64decode(data.split(',')[1])
  if kind in ('proof','board','art'):
   seq=custom or [(w[0]+w[1])*.5 for w in spec[key]['shots']]
   dest={'proof':'work','board':'board','art':'art'}[kind]
   for n,t in enumerate(seq):
    (root/dest/f'{key}-{n:02d}.jpg').write_bytes(shot(t,{'proof':832,'board':1280,'art':3840}[kind],.948 if kind!='art' else .972))
   if kind=='proof':
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(root/'work'/(key+'-%02d.jpg')),'-vf','scale=420:-2,tile=3x'+str((len(seq)+2)//3)+':padding=3:color=gray','-frames:v','1',str(root/'work'/(key+'-proof.jpg'))],check=True)
  else:
   out=root/'films'/(title+'.mp4')
   cmd=['nice','-n','12','ffmpeg','-nostdin','-v','error','-y','-threads','1','-f','image2pipe','-vcodec','mjpeg','-framerate',str(fps),'-i','pipe:0','-i',str(root/'work'/(key+'-master.wav')),'-map','0:v','-map','1:a','-filter_threads','1','-vf','scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p',
   '-c:v','libx264','-preset','fast','-profile:v','high','-threads','2','-crf','16','-maxrate','23M','-bufsize','42M','-g',str(fps//2),'-bf','2','-x264-params','open-gop=0:scenecut=0:rc-lookahead=4:sync-lookahead=0:colorprim=bt709:transfer=bt709:colormatrix=bt709',
   '-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-movflags','+faststart+negative_cts_offsets','-use_editlist','0','-c:a','aac','-b:a','384k','-ar','48000','-ac','2','-af','atrim=end_sample='+str(48000*dur-1024)+',asetpts=PTS-STARTPTS','-metadata','title='+spec[key]['title'],'-metadata','artist=Teleion Labs','-metadata','comment=Original 3D scenes. OpenAI Sound audio. See accompanying credits.',str(out)]
   proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
   try:
    for i in range(fps*dur):
     proc.stdin.write(shot(i/fps,1920,.972))
     if i%(fps*3)==0:
      print(key,i//fps,'s /',dur,round(time.monotonic()-ts,1),'sec elapsed',flush=True)
      if shutil.disk_usage(root).free<1150*1024**2:raise OSError('low space')
   finally:
    proc.stdin.close();code=proc.wait()
   if code:raise RuntimeError('ffmpeg stopped')
  b.close();print('OK',key,kind,round(time.monotonic()-ts,2),flush=True)
if __name__=='__main__':
 render(sys.argv[1],sys.argv[2],[float(z) for z in sys.argv[3:]])

