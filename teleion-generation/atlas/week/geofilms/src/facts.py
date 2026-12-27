from pathlib import Path as P
import concurrent.futures,json,subprocess,re,html
def get(t):
 name,u=t;dst=P('work/pages/'+name+'.html')
 if not dst.exists():
  cmd=['curl','-fLsS','--max-time','35',u,'-o',str(dst)]
  p=subprocess.run(cmd,capture_output=True)
  if p.returncode:print(name,'did not load',p.returncode,flush=True);return
 s=dst.read_text(errors='ignore')
 urls=[html.unescape(x).replace(r'\/','/') for x in re.findall(r'''(?i)(?:src|href|content|url|file)[\s="'\:]+(https[^"'<> ]{12,})''',s)]
 print(name,len(s),len(urls),flush=True)
 P('work/pages/'+name+'-links.json').write_text(json.dumps(list(dict.fromkeys(urls)),indent=1))
if __name__=='__main__':
 with concurrent.futures.ThreadPoolExecutor(4) as pool:list(pool.map(get,json.load(open('source/urls.json')).items()))
