import json,subprocess,concurrent.futures
from pathlib import Path as P
services={'3dep':'https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer?f=pjson','basemap':'https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer?f=pjson','map':'https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer?f=pjson','s3':'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/6/11/24.png','imagery':'https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/tile/7/49/23','height':'https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage?bbox=-115%2C35.8%2C-114.1%2C36.5&bboxSR=4326&imageSR=4326&size=256%2C192&format=tiff&pixelType=F32&f=image'}
def get(item):
 n,u=item
 p=subprocess.run(['curl','-sSLf','--max-time','30','--max-filesize','3000000',u],capture_output=True)
 if p.returncode:print(n,p.returncode,p.stderr[:100],flush=True);return
 b=p.stdout
 P('work/'+n+'-test.bin').write_bytes(b)
 try:
  j=json.loads(b);print(n,[j.get(k,'') for k in ('error','name','copyrightText','maxImageHeight','maxImageWidth')],flush=True)
 except:print(n,len(b),b[:12],flush=True)
with concurrent.futures.ThreadPoolExecutor(3) as pool:list(pool.map(get,services.items()))
