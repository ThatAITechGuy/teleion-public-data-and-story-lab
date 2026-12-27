from pathlib import Path
import json,re,html
repos={}
for p in Path('sources').glob('*.json'):
 d=json.loads(p.read_text());repos[d['name']]=d
more={
'p5.js':('Seed API','https://p5js.org/reference/p5/randomSeed/'),
'ez-tree':('Editor','https://eztree.dev/'),
'three.js':('Surface API','https://threejs.org/docs/pages/ParametricGeometry.html'),
'Graphite':('Editor','https://editor.graphite.art/'),
'blender':('Random values','https://docs.blender.org/manual/en/latest/modeling/geometry_nodes/utilities/random_value.html'),
'FastNoiseLite':('Release notes','https://github.com/Auburn/FastNoiseLite/releases'),
'FastNoise2':('Editor','https://auburn.github.io/FastNoise2/'),
'DeBroglie':('Path rules','https://boristhebrave.github.io/DeBroglie/articles/path_constraints.html'),
'WaveFunctionCollapse':('Asset terms','https://github.com/mxgmn/WaveFunctionCollapse/blob/master/LICENSE'),
'infinigen':('2.0 guide','https://github.com/princeton-vl/infinigen/blob/main/docs/source/Infinigen2.md'),
'procfunc':('Documentation','https://procfunc.readthedocs.io/'),
'mapgen4':('Demo','https://www.redblobgames.com/maps/mapgen4/'),
'lygia':('Terms','https://lygia.xyz/license'),
'tsl-textures':('Gallery','https://boytchev.github.io/tsl-textures/'),
'material-maker':('Batch export','https://rodzill4.github.io/material-maker/doc/command_line.html'),
'elkjs':('Package','https://github.com/kieler/elkjs/blob/master/package.json'),
'vsketch':('License details','https://vsketch.readthedocs.io/en/latest/license.html'),
'openscad':('License','https://github.com/openscad/openscad/blob/master/COPYING'),
'PCGExtendedToolkit':('Unreal PCG','https://dev.epicgames.com/documentation/en-us/unreal-engine/procedural-content-generation-overview-for-unreal-engine')}
rows=[]
for ln in Path('notes.txt').read_text().splitlines():
 if ln.startswith('#'): cat=ln[2:];continue
 key,name,stack,role,use,note,*lic=ln.lstrip('*').split('|')
 d=repos[key]
 license=lic[0] if lic else d['license']['spdx_id']
 assert license!='NOASSERTION'
 row=dict(name=name,category=cat,role=role,stack=stack,starting_point=ln.startswith('*'),use=use,consideration=note,license_summary=license,repo=d['full_name'],url=d['html_url'],stars=d['stargazers_count'],pushed_at=d['pushed_at'],archived=d['archived'],checked='2026-12-27')
 if key in more:row.update(extra_label=more[key][0],extra_url=more[key][1])
 rows.append(row)
assert len(rows)==len(set(x['repo'] for x in rows))==52
Path('repositories.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
samples=[]
for title,key in [('Baseline','baseline'),('Change twist','parameter'),('Change seed','seed')]:
 data=next(row for row in json.loads(Path('samples/results.json').read_text())['results'] if row['name']==key)
 svg=Path('samples/'+key+'.svg').read_text()
 paths=''.join(re.findall(r'<poly(?:gon|line) [^>]+>',svg))
 assert paths.count('<poly')==54
 samples.append(f"""<figure><svg role="img" aria-label="{title}" viewBox="0 0 400 300" stroke="currentColor" fill="none" stroke-width="1.15">{paths}</svg><figcaption><b>{title}</b>Seed {data['seed']} · Twist {data['twist']}</figcaption></figure>""")
s=Path('template.html').read_text().replace('@@SAMPLES@@',''.join(samples)).replace('@@DATA@@',json.dumps(rows,ensure_ascii=False))
Path('index.html').write_text(s)
