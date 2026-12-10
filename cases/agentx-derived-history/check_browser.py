"""Smoke test the local report with network blocked and a narrow viewport."""
from pathlib import Path
from playwright.sync_api import sync_playwright
P=Path(__file__).resolve().parent
with sync_playwright() as p:
 b=p.chromium.launch(channel='chrome',headless=True)
 page=b.new_page(viewport=dict(width=1220,height=760))
 errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.route('http**://**',lambda route:route.abort())
 page.goto((P/'explore.html').as_uri())
 assert '6,462' in page.locator('#count').inner_text()
 page.locator('#next').click()
 assert '第 2 页' in page.locator('#count').inner_text()
 page.locator('#category').select_option('confirmed')
 assert '142 个' in page.locator('#count').inner_text()
 page.locator('[data-id="444916"]').click()
 for id in ('11005360460','11092647256','11045473304'):assert id in page.locator('#detail').inner_text()
 assert '未入前沿' in page.locator('#note').inner_text()
 page.locator('#after').click();assert '在前沿' in page.locator('#note').inner_text()
 page.locator('#pct').select_option('p90');assert '363.18' in page.locator('#note').inner_text() or '363.179998' in page.locator('#note').inner_text()
 page.locator('#scope').select_option('release')
 assert page.locator('circle').count()>0 and '不在该面板' not in page.locator('#note').inner_text()
 page.locator('#search').fill('445709');assert '1.0026' in page.locator('#fields').inner_text()
 page.set_viewport_size(dict(width=390,height=844))
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
 page.goto((P/'report.html').as_uri());assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
 assert not errors,errors
 b.close()
print('Passed local browser tests for search, filters, timeline evidence and frontier changes.')
