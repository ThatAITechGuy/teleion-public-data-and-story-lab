"""Read only container metadata of public, publisher-hosted ISO media before deciding on use."""
from pathlib import Path
import subprocess,struct,json,sys,urllib.parse
def read(url,start,length):
 p=subprocess.run(['curl','-sSLf','--max-time','45','--max-filesize',str(length+1),'-r',str(start)+'-'+str(start+length-1),url],check=True,capture_output=True)
 if len(p.stdout)!=length: raise ValueError('unexpected range length')
 return p.stdout
def box(s,offset=0):
 l,tag=struct.unpack_from('>I4s',s,offset)
 return (struct.unpack_from('>Q',s,offset+8)[0] if l==1 else l,tag)
def get(url):
 u=urllib.parse.urlsplit(url)
 if u.scheme!='https' or u.hostname not in ['svs.gsfc.nasa.gov','assets.science.nasa.gov','www.eso.org','cdn.eso.org','esahubble.org','cdn.esahubble.org','d34w7g4gy10iej.cloudfront.net']:raise ValueError('Specify a publisher source')
 start=0
 for i in range(18):
  size,key=box(read(url,start,16))
  if key==b'moov':
   if size>22e6:raise ValueError('large metadata')
   body=read(url,start,size)
   off=8;tracks=[]
   while off<len(body):
    count,kind=box(body,off)
    if count<8 or off+count>len(body):raise ValueError("bad atom")
    if kind==b'trak':
     tr=body[off:off+count];hdlr=tr.index(b'hdlr')
     tag=tr[hdlr+12:hdlr+16].decode('ascii','replace')
     j=tr.index(b'tkhd')-4;v=box(tr,j)[0]
     width,height=struct.unpack_from('>II',tr,j+v-8)
     tracks.append(dict(handler=tag,width=width/65536,height=height/65536))
    off+=count
   return dict(url=url,tracks=tracks,has_audio=b'soun' in body,metadata_bytes=size)
  if size<8:break
  start+=size
 raise ValueError('moov not found')
if __name__=='__main__':
 source=json.loads(Path('work/urls.json').read_text())
 for f in sys.argv[1:]:
  try:
   meta=get(source[f]);print(f,meta['tracks'],meta['has_audio'],flush=True)
   Path('work/'+f+'.json').write_text(json.dumps(meta,indent=2))
  except Exception as e:print(f,str(e)[-200:],flush=True)

