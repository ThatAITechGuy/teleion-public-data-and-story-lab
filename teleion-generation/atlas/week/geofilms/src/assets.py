from pathlib import Path as P
import json,subprocess
from concurrent.futures import ThreadPoolExecutor
import container_tracks as media
def get(row):
 n,u=row
 if n.endswith('.jpg'):
  dest=P('source')/n
  if not dest.exists():
   p=subprocess.run(['curl','-fLsS','--max-time','70','--max-filesize','36000000',u,'-o',str(dest)],capture_output=True)
   if p.returncode:print(n,'failed',p.returncode,flush=True);return
  subprocess.run(['ffmpeg','-v','error','-y','-threads','1','-i',str(dest),'-filter_threads','1','-vf','scale=420:330:force_original_aspect_ratio=decrease','-q:v','3','-frames:v','1','-threads','1','work/review/'+n])
  print(n,dest.stat().st_size,flush=True)
 else:
  try:
   meta=media.get(u);P('source/'+n+'.json').write_text(json.dumps(meta,indent=2))
   print(n,meta['tracks'],meta['has_audio'],flush=True)
  except Exception as e:print(n,str(e)[-217:],flush=True)
picks={}
for name in ['port','portT','lake','chi','mead','lb1','lb2','lockvid']:
 for u in json.load(open('work/pages/'+name+'-links.json')):
  if u.endswith('.mp4'):picks[name+('-web' if 'Web.mp4' in u else '')]=u
  if 'content/dam/science/' in u and any(k in u for k in ['/150111/','/148956/','/84943/','PIA24902']) and u.endswith(('_lrg.jpg','PIA24902.jpg')):picks[u.split('/')[-1]]=u
P('source/chosen.json').write_text(json.dumps(picks,indent=2))
with ThreadPoolExecutor(2) as pool:list(pool.map(get,picks.items()))
