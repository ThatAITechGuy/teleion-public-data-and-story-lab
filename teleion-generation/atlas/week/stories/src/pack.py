from pathlib import Path as P
from zipfile import ZipFile,ZIP_DEFLATED
import json,hashlib
root=P(__file__).resolve().parents[1]
def pack(name,files):
 record={}
 with ZipFile(name,'w',compression=ZIP_DEFLATED,compresslevel=3) as z:
  for target,p in files.items():
   assert p.exists(),p
   assert not any(i in target for i in ['drive','secret','__pycache__','..','/work/','.dat'])
   record[target]=hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
   z.write(p,target)
  z.writestr('SHA256.json',json.dumps(record,indent=2))
 with ZipFile(name) as z:assert z.testzip() is None
 print(name,len(files),P(name).stat().st_size)
def items(files):return {str(p):p for p in map(P,files)}
def build():
 shared=items(['Shot-list.csv','Storyboards.pdf','Narration-and-cues.md','assets/boards.json','assets/shots.json'])
 album=dict(shared)
 album.update(items(sorted(P('audio').glob('*'))))
 album.update(items(sorted(P('board').glob('*.jpg'))))
 album['Music-and-voices.txt']=P('assets/album.txt')
 pack('Music-and-Storyboards.zip',album)
 folder=P('work/pocket')
 p=P('index.html').read_text().replace('1920 × 1080','1280 × 720').replace("['wav','mp3']","['mp3']")
 (folder/'index.html').write_text(p)
 result=dict(shared)
 result['index.html']=folder/'index.html'
 result['README.md']=P('README.md')
 result.update(items(sorted(P('board').glob('*.jpg'))))
 result.update(items(sorted(P('audio').glob('*.mp3'))))
 for tag in ['Nightline','One-Disk','One-Thousandth']:
  for ext in ['.mp4','.qa.json']:result['films/'+tag+ext]=folder/'films'/(tag+ext)
  for ext in ['.en.srt','.en.vtt','.txt','-social.txt']:result['films/'+tag+ext]=P('films')/(tag+ext)
 pack('Screening-copy.zip',result)
if __name__=='__main__':build()

