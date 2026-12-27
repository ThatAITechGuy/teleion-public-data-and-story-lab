from playwright.sync_api import sync_playwright
from pathlib import Path
with sync_playwright() as pl:
 b=pl.chromium.launch(channel='chrome',headless=True)
 page=b.new_page(viewport=dict(width=1240,height=900))
 page.on('pageerror',lambda e: print(e))
 page.goto(Path('index.html').absolute().as_uri())
 print(page.locator('article').count(),page.locator('svg polygon,svg polyline').count())
 assert page.locator('article').count()==52
 page.screenshot(path='preview.png')
 page.fill('#query','Python')
 print(page.locator('#count').inner_text())
 page.select_option('#category',label='CAD & fabrication')
 assert page.locator('article').count()==4
 page.click('#picks')
 assert page.locator('article').count()==1
 page.click('#reset')
 page.select_option('#sort',label='Stars')
 assert page.locator('article h3 a').first.inner_text()=='Three.js'
 page.set_viewport_size(dict(width=375,height=800))
 page.evaluate('scrollTo(0,0)')
 page.screenshot(path='mobile.png')
 assert page.evaluate('document.documentElement.scrollWidth')==375
 b.close()
