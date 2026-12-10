"""Offline reader checks. Requires Playwright and Google Chrome."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import json
root=Path(__file__).resolve().parent
with sync_playwright() as p:
    browser=p.chromium.launch(channel='chrome')
    page=browser.new_page(offline=True)
    err=[];page.on('pageerror',lambda e:err.append(str(e)))
    page.goto((root/'report.html').as_uri())
    assert page.locator('article section').count()==4 and page.locator('h1').count()==1
    N=page.locator('a[data-src]').count();assert N>35
    assert page.locator('img').count() and page.locator('img').evaluate_all('els=>els.every(x=>x.complete&&x.naturalWidth>0)')
    for width in (390,1280):
        page.set_viewport_size(dict(width=width,height=780))
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
    page.locator('a[data-src]').first.click();assert page.locator('dialog').is_visible()
    assert page.locator('dialog pre').inner_text().strip()
    page.keyboard.press('Escape')
    page.locator('nav a').last.click();assert page.url.endswith('#dashboard')
    assert not err
    print(json.dumps(dict(offline=True,sections=4,source_excerpts=N,images=page.locator('img').count(),tables=page.locator('table').count(),widths=[390,1280],source_dialog=True,links=True),indent=2))
    browser.close()
