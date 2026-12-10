"""Smoke-test the generated reports and index with Chrome in offline mode."""
from playwright.sync_api import sync_playwright
from pathlib import Path
import json
root=Path(__file__).resolve().parents[2]
reports=root/'reports'; out={};errors=[]
files=[root/'README.html',*sorted(reports.glob('*.html'))]
with sync_playwright() as pw:
    b=pw.chromium.launch(channel='chrome');ctx=b.new_context(offline=True)
    page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
    for f in files:
        page.goto(f.as_uri())
        assert page.locator('h1').count()==1
        n=page.locator('a[data-id]').count()
        if n:
            page.locator('a[data-id]').first.click()
            assert page.locator('dialog').is_visible()
            assert page.locator('dialog pre').inner_text().strip()
            page.keyboard.press('Escape')
        for width in (390,1280):
            page.set_viewport_size({'width':width,'height':820})
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),f
        out[f.name]=dict(excerpts=n,figures=page.locator('figure svg').count(),tables=page.locator('table').count(),links=page.locator('article a').count())
    page.goto((reports/'index/index.html').as_uri())
    c=page.evaluate('catalog.length');assert c==10096
    page.locator('#next').click();assert page.evaluate('page')==1
    page.locator('#repo').select_option('InferenceX')
    page.locator('#owner').select_option('sub')
    assert page.evaluate('rows.length')==1928
    page.locator('#owner').select_option('main')
    page.locator('#role').select_option('实现')
    page.locator('#term').fill('results/agentic/__init__.py build_result')
    page.locator('summary').first.click();s=page.locator('li a').first
    assert s.inner_text().startswith('build_result') and '#L190' in s.get_attribute('href')
    page.locator('#term').fill('___no_match___');assert page.evaluate('rows.length')==0
    out['index']=dict(entries=c,filters='passed',pagination='passed',line_link='passed')
    b.close()
assert not errors,errors
print(json.dumps(out,ensure_ascii=False,indent=2))
