"""用无登录 Chromium 打开公开图表，点击指定点并验证链接和读数。"""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import re
from urllib.parse import urlencode
from playwright.sync_api import sync_playwright

RUN = 47192298516
URL = 'https://inferencex.semianalysis.com/zh/infx/inference/glm-5-3?' + urlencode({
    'i_gpus':'b300_sglang','i_seq':'agentic-traces','i_prec':'fp4','i_metric':'y_tpPerGpu',
    'i_best':'0','i_optimal':'0','i_xmode':'interactivity','g_runid':RUN, 'g_rundate':'2026-12-03'})
HERE = Path(__file__).resolve().parent
TICKS = """els => els.map(t=> {
  const g=t.parentElement, u=g.getAttribute('transform') || '';
  const m=u.match(/^translate\\(([-0-9.]+),\\s*([-0-9.]+)\\)/);
  if (!m || !/^[-0-9.,]+k?$/i.test(t.textContent.trim())) return null;
  const matrix=g.getScreenCTM();
  const value=parseFloat(t.textContent.replaceAll(',',''))*(/k$/i.test(t.textContent)?1000:1);
  return {axis:+m[2]===0?'x':'y',value,x:matrix.e,y:matrix.f};
}).filter(Boolean)"""
def coord(ticks, axis, value):
    ts=sorted((t for t in ticks if t['axis']==axis),key=lambda t:t['value'])
    low,high=ts[0],ts[-1]
    assert low['value']<=value<=high['value'],(low,high,value)
    return low[axis]+(value-low['value'])/(high['value']-low['value'])*(high[axis]-low[axis])
def now():return datetime.now(timezone.utc).isoformat()
def screen_number(x):
    return f'{x:.3f}'.rstrip('0').rstrip('.')
def one(context,view,d):
    id=view['id']
    page=context.new_page()
    r=page.goto(URL,wait_until='domcontentloaded')
    assert r.status==200
    svg=page.locator('svg.notranslate').first
    svg.wait_for(state='visible')
    page.locator('canvas.canvas-point-surface').first.wait_for(state='visible')
    svg.evaluate('x=>x.scrollIntoView({block:"center"})')
    page.wait_for_timeout(2000)
    ticks=svg.locator('text').evaluate_all(TICKS)
    x,y=coord(ticks,'x',view['x']),coord(ticks,'y',view['y'])
    page.mouse.move(x,y)
    page.get_by_text('点击查看完整信息',exact=True).wait_for(state='visible')
    hover=page.locator('body').inner_text().split('版权所有。')[-1].strip()
    assert f"并发 {view['concurrency']}" in hover and 'P90 tok/s/user' in hover, hover
    page.mouse.click(x,y)
    link=page.locator(f'a[href*="/agentic/{id}"]').first
    link.wait_for(state='visible')
    panel=link.locator('xpath=ancestor::section[1]')
    result=panel.inner_text()
    urls=panel.locator('a').evaluate_all('els=>els.map(e=>e.href)')
    assert str(RUN) in ' '.join(urls), urls
    for v in (view['x'],view['y']):
        assert screen_number(v) in result.replace(',',''),(v,result)
    # 只定位并截图页面上的图表与详情栏。未修改 DOM 内容。
    block=link.locator('xpath=ancestor::div[contains(@class,"lg:flex-row")][1]/parent::div')
    page.mouse.move(1,1)
    block.evaluate('x=>x.scrollIntoView({block:"center"})')
    page.wait_for_timeout(500)
    path=d/f'chart-{id}.png'
    block.screenshot(path=str(path),animations='disabled')
    record={'id':id,'capturedUtc':now(),'url':page.url,'hoverText':hover,'selectedText':result,
            'links':urls,'chartScreenshot':path.name,'tickCoordinates':ticks,'clickedPixel':[x,y]}
    detail_url=next(u for u in urls if f'/agentic/{id}' in u)
    page.goto(detail_url,wait_until='domcontentloaded')
    page.get_by_text('输入序列长度分布',exact=True).wait_for(state='visible')
    record['detailUrl']=page.url
    if id==448824:
        page.get_by_text(re.compile('282 个请求')).first.wait_for(state='visible')
        path=d/f'detail-{id}.png'
        page.screenshot(path=str(path),animations='disabled')
        text=page.locator('body').inner_text()
        detail_links=page.locator(f'a[href*="{RUN}"]').evaluate_all('els=>els.map(e=>e.href)')
        assert detail_links and 'TP8 · c=1' in text
        record.update({'detailUrl':page.url,'detailScreenshot':path.name,'detailTopText':text[:950],
                       'detailRunLinks':detail_links})
    section=page.get_by_text('交互性随时间变化',exact=True).locator('xpath=ancestor::section[1]')
    target=section.locator('rect[fill="transparent"]').last
    target.wait_for(state='visible')
    section.evaluate('x=>x.scrollIntoView({block:"center"})')
    page.wait_for_timeout(500)
    area=target.bounding_box()
    # 最右可悬浮的像素略早于横轴终点。保留页面自己的时间和读数。
    page.mouse.move(area['x']+area['width']-0.1,area['y']+40)
    page.wait_for_timeout(350)
    record['seriesNearEndText']=section.inner_text()
    path=d/f'series-{id}.png'
    section.screenshot(path=str(path),animations='disabled')
    record['seriesScreenshot']=path.name
    page.close()
    return record
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('directory',type=Path)
    ap.add_argument('--api-dir',type=Path,default=HERE/'api')
    opts=ap.parse_args()
    opts.directory.mkdir(parents=True,exist_ok=False)
    views=json.loads((opts.api_dir/'selected.json').read_text())['points']
    proxy=os.getenv('HTTPS_PROXY') or os.getenv('https_proxy')
    with sync_playwright() as pw:
        b=pw.chromium.launch(headless=True,proxy={'server':proxy} if proxy else None)
        ctx=b.new_context(viewport={'width':1440,'height':1040},device_scale_factor=1,
                          locale='zh-CN',timezone_id='Asia/Shanghai',reduced_motion='reduce')
        ctx.set_default_timeout(55000)
        out={'chromiumVersion':b.version,'playwright':version('playwright'),'viewport':[1440,1040],
             'points':[one(ctx,s['view'],opts.directory) for s in views]}
        b.close()
    out['fileSha256']={p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(opts.directory.glob('*.png'))}
    (opts.directory/'observations.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':main()
