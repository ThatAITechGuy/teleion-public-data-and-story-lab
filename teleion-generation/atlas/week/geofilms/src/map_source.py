"""Registered layers for real capture locations. A service refresh is not a capture date."""
import math,json,pathlib,subprocess,sys,hashlib,concurrent.futures
from urllib.parse import urlencode
P=pathlib.Path
A='https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/export'
D='https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage'
R=6378137.
def proj(lon,lat):
 return R*math.radians(lon),R*math.asinh(math.tan(math.radians(lat)))
targets={
 'lake':[-114.735,36.069,[1980000,481000,140000,38000,6200]],
 'port':[-118.201,33.750,[1980000,448000,96000,15400,4850]],
 'lock':[-87.6064,41.8884,[1980000,440000,76000,5900,1370]]
}
def export(job):
 n,j,dem=job;lon,lat,spans=targets[n]
 res=(640 if dem else 2048)
 key=('dem' if dem else 'photo')+'-'+n+'-'+str(j)
 ext='tif' if dem else 'jpg'
 path=P('source')/(key+'.'+ext)
 x,y=proj(lon,lat);span=spans[j]/math.cos(math.radians(lat))
 bbox=[round(q,4) for q in [x-span/2,y-span/2,x+span/2,y+span/2]]
 params={'bbox':','.join(map(str,bbox)),'bboxSR':3857,'imageSR':3857,'size':str(res)+','+str(res),'format':'tiff' if dem else 'jpg','f':'image'}
 if dem:params.update({'pixelType':'F32','interpolation':'RSP_BilinearInterpolation','adjustAspectRatio':'false'})
 else:params.update({'dpi':96,'transparent':'false'})
 url=(D if dem else A)+'?'+urlencode(params)
 if not path.exists():
  p=subprocess.run(['curl','-fsSL','--max-time','85','--max-filesize','20000000',url],capture_output=True)
  if p.returncode or p.stdout[:2] not in [b'II',b'MM',b'\xff\xd8']:
   print(key,p.returncode,p.stderr[:88],p.stdout[:320],flush=True);return
  path.write_bytes(p.stdout)
 if not dem:subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-threads','1','-i',str(path),'-filter_threads','1','-vf','scale=298:298','-frames:v','1','-threads','1','work/review/'+key+'.jpg'],check=True)
 print(key,path.stat().st_size,flush=True)
 path.with_suffix('.json').write_text(json.dumps(dict(file=path.name,lon=lon,lat=lat,span_m=spans[j],bboxEPSG3857=bbox,pixels=res,source=url,sha256=hashlib.sha256(path.read_bytes()).hexdigest()),indent=2))
if __name__=='__main__':
 args=[(n,j,d) for n in targets for j in range(5) for d in [0,1]]
 if 'proof' in sys.argv:args=[('lock',3,0),('port',3,0),('lake',2,0),('lake',2,1)]
 with concurrent.futures.ThreadPoolExecutor(2) as pool:list(pool.map(export,args))
