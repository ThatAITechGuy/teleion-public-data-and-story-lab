from playwright.sync_api import sync_playwright
from pathlib import Path
import json
root=Path(__file__).resolve().parents[1]
with sync_playwright() as pw:
 b=pw.chromium.launch(channel='chrome',headless=True)
 p=b.new_page(viewport={'width':1376,'height':870});errors=[]
 p.on('pageerror',lambda e:errors.append(str(e)[:190]))
 p.on('console',lambda m:errors.append(m.text[:300]) if m.type=='error' else None)
 p.set_default_timeout(30000)
 p.goto((root/'index.html').as_uri())
 p.evaluate('Promise.all(Array.from(document.images,j=>j.decode()))')
 p.screenshot(path=root/'work/desk.jpg',quality=90)
 p.emulate_media(media='print')
 p.pdf(path=root/'Storyboards.pdf',prefer_css_page_size=True,print_background=True)
 p.emulate_media(media='screen')
 for w in [1300,1040,900,694,390,320,1320]:
  p.set_viewport_size(dict(width=w,height=900));p.wait_for_timeout(110)
  cur=p.evaluate('document.documentElement.scrollWidth')
  print('width',w,cur,flush=True)
  if w==390:p.screenshot(path=root/'work/phone.jpg')
  if cur>w:errors.append('width '+str(w)+' -> '+str(cur))
 for i in range(3):
  p.locator('#tabs button').nth(i).click()
  p.wait_for_function('v.readyState>=1')
  print(p.evaluate('[book.name,v.duration,book.shots.length]'),flush=True)
  assert p.evaluate('v.duration===book.duration')
  p.click('#score');p.evaluate('v.play()');p.wait_for_function('solo.currentTime > .22 && v.currentTime>.22')
  p.evaluate('v.pause()')
  if i>0:
   p.click('#voice');p.evaluate('v.play()');p.wait_for_function('solo.currentTime>.47&&v.currentTime>.47');p.evaluate('v.pause()')
  p.click('#all');p.locator('#strip button').nth(3).click()
  p.wait_for_function('!v.seeking')
  assert p.evaluate('shot===3 && Math.abs(v.currentTime-book.shots[3].in_s)<.2')
  p.click('#loop');p.evaluate('v.currentTime=book.shots[3].out_s-.1;v.muted=true;v.play()')
  p.wait_for_timeout(640);p.evaluate('v.pause()')
  assert p.evaluate('shot===3&&v.currentTime<book.shots[3].in_s+1.2')
  p.click('#loop');p.click('#next');assert p.evaluate('shot===4')
  for x in p.locator('a').evaluate_all("a=>a.map(e=>e.getAttribute('href'))"):assert (root/x).is_file(),x
 p.fill('#note','A test note')
 with p.expect_download() as download:p.click('#save')
 path=root/'work/test-notes.json'
 download.value.save_as(path);p.fill('#note','changed');p.set_input_files('#file',path);p.wait_for_timeout(200)
 assert p.input_value('#note')=='A test note'
 b.close()
 if errors:raise RuntimeError(errors)
 print('Passed video, score, voice, cue loop, note round trip and layout checks')

