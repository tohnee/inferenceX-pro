"""Build complete Markdown and HTML with embedded screenshots and source excerpts. Requires markdown-it-py, beautifulsoup4, git."""
from pathlib import Path
from markdown_it import MarkdownIt
from bs4 import BeautifulSoup
from urllib.parse import urlsplit,unquote
from functools import lru_cache
import base64,json,subprocess,re,html
here=Path(__file__).resolve().parent
root=here.parents[1]
files=['README','metrics','publication','dashboard']
titles=['测点与部署','从请求复算指标','正式发布判定','API 与浏览器']
md=MarkdownIt('commonmark',{'html':False}).enable('table')
ss=[];chunks=[];toc=[];excerpts=[];images=0;local=0
@lru_cache(None)
def lines(repo,version,path):
    assert repo in ('InferenceX','InferenceX-app','agentx-harness') and re.fullmatch('[0-9a-f]{40}',version)
    return subprocess.check_output(['git','-C',root/repo,'show',version+':'+path]).decode().splitlines()
for k,title in zip(files,titles):
    source=(here/(k+'.md')).read_text()
    if k=='README':
        source=source.replace('[完整离线报告](report.html) · [完整 Markdown](report.md) · ','')
        i=source.index('## 证据如何')
        source=source[:i]+'![公开主图选中测点 448824，右侧显示总吞吐 2805.977 和 P90 交互速度 319.489](dashboard/browser/chart-448824.png)\n\n'+source[i:]
    else:source=re.sub(r'(?m)^(#{1,5}) ',r'#\1 ',source)
    if k=='dashboard':source=re.sub(r'!\[([^\]]+)\]\(dashboard/browser/chart-448824.png\)',r'[查看主点截图原文件](dashboard/browser/chart-448824.png)',source)
    chunks.append(source)
    doc=BeautifulSoup(md.render(source),'html.parser')
    for i,h in enumerate(doc.select('h2,h3')):
        h['id']=k+'-'+str(i)
    toc.append(f'<a href="#{k}">{title}</a>')
    for t in doc.select('table'):t.wrap(doc.new_tag('div',attrs={'class':'scroll'}))
    for a in doc.select('a[href]'):
        u=urlsplit(a['href']);p=unquote(u.path)
        if not u.scheme and p:
            assert (here/p).exists() or p in ('report.md','report.html'),p
            local+=1
            if p in (n+'.md' for n in files):a['href']='#'+p[:-3]
        m=re.fullmatch(r'/SemiAnalysisAI/([^/]+)/blob/([0-9a-f]{40})/(.*)',p)
        anchor=re.fullmatch(r'L(\d+)(?:-L?(\d+))?',u.fragment)
        if u.hostname=='github.com' and m:
            repo,rev,f=m.groups();text=lines(repo,rev,f)
            if not anchor:continue
            start,end=int(anchor[1]),int(anchor[2] or anchor[1])
            assert 1<=start<=end<=len(text),(a['href'],len(text))
            end=min((start+10 if start==end else end),len(text),start+110)
            txt='\n'.join(f'{j:5}  {text[j-1][:400]}' for j in range(start,end+1))
            a['data-src']=len(excerpts);a['title']='查看固定提交的源码'
            excerpts.append([f'{repo} · {rev[:8]} · {f}',txt])
    for im in doc.select('img'):
        f=here/unquote(im['src']);assert f.suffix=='.png'
        im['src']='data:image/png;base64,'+base64.b64encode(f.read_bytes()).decode()
        images+=1
    ss.append(f'<section id="{k}">'+str(doc)+'</section>')
(here/'report.md').write_text('\n\n---\n\n'.join(chunks))
style="""*{box-sizing:border-box}body{margin:0;color:#1b3036;background:#f8f8f4;font:16px/1.82 system-ui,sans-serif}header{background:#123e3f;color:#effefa;padding:16px 5%;display:flex;align-items:center;gap:18px;flex-wrap:wrap}header b{margin-right:auto}header a{color:#b8e9df}main{max-width:1220px;margin:28px auto;display:grid;grid-template-columns:160px minmax(0,1fr);gap:32px;padding:0 24px}nav{position:sticky;top:15px;align-self:start;font-size:14px}nav a{display:block;margin:12px 0}article{min-width:0;overflow-wrap:anywhere}a{color:#136455;text-underline-offset:3px}h1{font-size:clamp(27px,3vw,40px);line-height:1.25;margin-top:0}h2{border-top:2px solid #28756d;margin-top:36px;padding-top:18px;font-size:23px}h3{font-size:20px;margin-top:32px}img{max-width:100%;height:auto;border:1px solid #bfccca}pre{padding:12px;background:#e8ece8;overflow:auto;line-height:1.6}code{font-size:.86em;background:#e8ece8}.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:14px;line-height:1.68;background:white}th,td{text-align:left;min-width:75px;padding:8px;border:1px solid #c7d3ce}th{background:#e1ede7}li{margin:6px 0}dialog{width:860px;max-width:94vw;background:#f9faf5;border:none;border-radius:8px}dialog::backdrop{background:#102f39bf}dialog pre{font-size:13px;max-height:60vh}dialog strong{overflow-wrap:anywhere}button{float:right;cursor:pointer}small{color:#476660}@media(max-width:760px){main{display:block;padding:0 14px}nav{position:static;margin-bottom:20px}nav a{display:inline-block;margin:4px 12px 4px 0}nav small,nav strong{display:none}}@media print{header,nav{display:none}main{display:block}body{background:white}}"""
js="""const box=document.querySelector('dialog');box.querySelector('button').onclick=()=>box.close();document.addEventListener('click',e=>{const a=e.target.closest('a[data-src]');if(!a||e.metaKey||e.ctrlKey||e.shiftKey)return;e.preventDefault();const [title,text]=ex[a.dataset.src];box.querySelector('strong').textContent=title;box.querySelector('pre').textContent=text;box.querySelector('a').href=a.href;box.showModal();box.querySelector('pre').scrollTop=0});"""
data=json.dumps(excerpts,ensure_ascii=False).replace('<','\\u003c')
page=f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>公开 AgentX 测点 #448824 的三仓复核</title><style>{style}</style><header><b>InferenceX　/　测量案例</b><a href="../../README.html">三仓导读</a><a href="report.md">Markdown</a><a href="verify.sh">复现脚本</a></header><main><nav><strong>阅读目录</strong>{''.join(toc)}<small>带行号的源码引用可离线展开。</small></nav><article>{''.join(ss)}</article></main><dialog><button>关闭</button><strong></strong><pre></pre><a>在 GitHub 查看完整源码</a></dialog><script>const ex={data};{js}</script></html>"""
(here/'report.html').write_text(page)
print(dict(images=images,source_excerpts=len(excerpts),local_links=local))
