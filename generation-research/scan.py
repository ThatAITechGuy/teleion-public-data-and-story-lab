import subprocess,sys,json,concurrent.futures,pathlib
def get(url):
 return subprocess.check_output(['curl','--max-time','18','-fsSL',url])
def scan(repo):
 p=pathlib.Path('sources',repo.replace('/','~'))
 try:
  if not p.with_suffix(p.suffix+'.json').exists():
   d=json.loads(get('https://api.github.com/repos/'+repo))
   pathlib.Path(str(p)+'.json').write_text(json.dumps(d,indent=2))
  else:d=json.loads(pathlib.Path(str(p)+'.json').read_text())
  print(repo,d['full_name'] if repo!=d['full_name'] else '',d['stargazers_count'],d['pushed_at'][:10],(d['license'] or {}).get('spdx_id'),"ARCHIVED" if d['archived'] else '',flush=True)
  if not p.exists():
   for name in ['README.md','README.rst','README','readme.md','Readme.md']:
    try:
     p.write_bytes(get('https://raw.githubusercontent.com/'+d['full_name']+'/'+d['default_branch']+'/'+name));break
    except:pass
 except Exception as e: print(repo,e)
with concurrent.futures.ThreadPoolExecutor(5) as t:list(t.map(scan,sys.argv[1:]))
