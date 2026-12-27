from pathlib import Path as P
import csv,json,base64,subprocess,sys,shutil
files={'night':'Nightline','spots':'One-Thousandth','lens':'One-Disk'}
tracks={'night':['Nightline'],'lens':['Quiet-Orbit','One-Disk-Voice'],'spots':['Pinpoints','One-Thousandth-Voice']}
pos={'night':[2.2,5.77,9.28,14.69,18.32,22.63,26.48,30.43,34.59,37.73,44.22,47.1],
     'lens':[2.2,6.92,11.93,17.09,22.98,29.47,33.33,38.07],
     'spots':[2.5,8.09,13.14,19.7,23.13,28.81,34.7,39.43]}
def time(t):
 m,s=divmod(t,60);return f'{int(m):02d}:{s:04.1f}'
sheets=json.loads(P('assets/shots.json').read_text());transcript=json.loads(P('assets/narration.json').read_text())
def build():
 mats=[];flat=[];lines=[];instruction=[]
 for k in ['night','lens','spots']:
  book=sheets[k];f=files[k];path=P('films')/(f+'.mp4')
  if not path.is_file():raise FileNotFoundError(path)
  m=dict(key=k,file=f,tracks=tracks[k],name=book['title'],duration=book['duration'],format=book['format'],description=book['description'],
   captions='data:text/vtt;base64,'+base64.b64encode(path.with_suffix('.en.vtt').read_bytes()).decode(),shots=[])
  words=[line[2] for section in transcript[k] for line in section] if k in transcript else []
  lines.append('# '+book['title']+'\n')
  assert len(book['shots'])==len(pos[k])
  for i,(a,b,label,action,cue) in enumerate(book['shots']):
   if i>0:assert abs(book['shots'][i-1][1]-a)<.001
   t=pos[k][i];assert a<=t<b
   pic=P('board')/(f'{k}-{i+1:02d}.jpg')
   if not pic.is_file() or pic.stat().st_mtime<path.stat().st_mtime:
    subprocess.run(['nice','-n','10','ffmpeg','-nostdin','-loglevel','error','-y','-ss',str(t),'-threads','1','-i',str(path),'-map','0:v:0','-frames:v','1','-vf','scale=1152:648:flags=lanczos','-q:v','2','-threads','1',str(pic)],check=True)
   word=words[i] if words else ''
   at=time(a)+' – '+time(b)
   obj=dict(number=i+1,in_s=a,out_s=b,at=at,duration=round(b-a,2),label=label,image=str(pic),sample_s=t,action=action,sound=cue,narration=word)
   m['shots'].append(obj)
   flat.append(dict(film=book['title'],**obj))
   if word:lines.append(f'**{at}**  {word}\n')
   else:lines.append(f'**{at}**  {cue}\n')
  assert book['shots'][-1][1]==book['duration']
  mats.append(m)
 P('assets/boards.json').write_text(json.dumps(mats,indent=2))
 P('Narration-and-cues.md').write_text('\n'.join(lines))
 with P('Shot-list.csv').open('w',newline='',encoding='utf-8-sig') as handle:
  w=csv.DictWriter(handle,fieldnames=list(flat[0]));w.writeheader();w.writerows(flat)
 page=P('src/player.html').read_text().replace('@@DATA@@',json.dumps(mats,ensure_ascii=False).replace('</','<\\/'))
 P('index.html').write_text(page)
 print(len(flat),'shots')
if __name__=='__main__':build()

