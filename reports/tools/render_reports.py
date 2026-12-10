"""Build local HTML from Markdown, with inline Mermaid SVG and source excerpts.
python render_reports.py /path/to/mermaid.min.js [source root]
Requires beautifulsoup4, markdown-it-py, playwright and Chrome."""
import json,re,sys,os,html
from urllib.parse import unquote,quote,urlsplit
from pathlib import Path
from markdown_it import MarkdownIt
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
mermaid=Path(sys.argv[1]).resolve()
root=Path(__file__).resolve().parents[2]
src=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else root
md=MarkdownIt('commonmark',{'html':False}).enable('table')
files=[p for p in [root/'README.md',*sorted((root/'reports').glob('*.md'))] if p.exists()]
index={}
for f in (root/'reports/index').glob('*.jsonl'):
    for line in f.open():
        d=json.loads(line);index[f.stem+'/'+d['path']]=d
style="""*{box-sizing:border-box}body{margin:0;background:#f8f7f2;color:#1b3137;font:16px/1.85 system-ui,sans-serif}header{background:#153c3c;color:white}header div{max-width:1300px;margin:auto;padding:16px 26px;display:flex;gap:22px;align-items:center;flex-wrap:wrap}header a{color:#dcf3ea;font-size:14px}header b{margin-right:auto}main{max-width:1300px;margin:auto;padding:28px;display:grid;grid-template-columns:215px minmax(0,1fr);gap:35px}aside{position:sticky;top:20px;align-self:start;font-size:13px;line-height:1.55;max-height:90vh;overflow:auto}aside a{display:block;margin:10px 0}article{min-width:0;overflow-wrap:anywhere}a{color:#126859;text-underline-offset:3px}h1{font-size:clamp(28px,3vw,42px);letter-spacing:-.02em;margin:0 0 20px;line-height:1.25}h2{margin:40px 0 12px;padding-top:18px;border-top:2px solid #317366;font-size:24px}h3{margin:25px 0 6px}li{margin:.4em 0}code{font-size:.86em;background:#e9ede9;padding:.1em .22em}pre{background:#e9ede9;overflow:auto;padding:14px;line-height:1.6}.scroll{overflow:auto;margin:18px 0}table{width:100%;border-collapse:collapse;background:white;font-size:14px;line-height:1.65}td,th{text-align:left;border:1px solid #ccd8d3;padding:8px 12px;min-width:70px}th{background:#e1ede7}figure{margin:18px 0;background:white;padding:14px;text-align:center}figure svg{width:100%;height:auto;max-height:680px}dialog{border:0;border-radius:10px;padding:18px;max-width:94vw;width:900px;background:#fafaf5}dialog::backdrop{background:#0c2523bb}dialog pre{max-height:57vh;font-size:13px;tab-size:4}dialog strong{display:block;overflow-wrap:anywhere}button{cursor:pointer;float:right}footer{padding:30px;text-align:center;color:#517066}@media(max-width:800px){main{display:block;padding:18px}aside{display:none}}@media print{header,aside{display:none}main{display:block}body{background:white;font-size:11px}}"""
js="""const d=document.querySelector('dialog');document.addEventListener('click',e=>{const a=e.target.closest('a[data-id]');if(!a||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;e.preventDefault();const [title,txt,url]=excerpts[a.dataset.id];d.querySelector('strong').textContent=title;d.querySelector('pre').textContent=txt;d.querySelector('.local').href=a.href;d.querySelector('.up').href=url;d.showModal();d.querySelector('pre').scrollTop=0;});d.querySelector('button').onclick=()=>d.close();"""
def render(file,page):
    soup=BeautifulSoup(md.render(file.read_text()),'html.parser')
    for table in soup.select('table'):table.wrap(soup.new_tag('div',attrs={'class':'scroll'}))
    diagrams={}
    for i,code in enumerate(soup.select('.language-mermaid')):
        svg=page.evaluate("async ([i,s])=>(await mermaid.render('diagram'+i,s)).svg",[i,code.get_text()])
        key='SVGPLACEHOLDER'+str(i)+'END';diagrams[key]=svg
        fig=soup.new_tag('figure');fig.string=key;code.parent.replace_with(fig)
    toc=[]
    for i,h in enumerate(soup.select('h2')):
        h['id']='sec'+str(i);toc.append(f'<a href="#sec{i}">{html.escape(h.get_text())}</a>')
    excerpts=[];bad=[]
    for a in soup.select('a[href]'):
        u=urlsplit(a['href'])
        if u.scheme or not u.path:continue
        p=Path(os.path.abspath(file.parent/unquote(u.path)))
        key=p.relative_to(root).as_posix()
        if p in files:
            a['href']=u.path[:-3]+'.html'+('#'+u.fragment if u.fragment else '');continue
        local=src/key if key.split('/')[0] in ('InferenceX','agentx-harness','InferenceX-app') else p
        if not local.exists() and not local.is_symlink():bad.append(key);continue
        m=re.fullmatch(r'L(\d+)(?:-L?(\d+))?',u.fragment)
        if not m or key not in index:continue
        record=index[key];start=int(m[1]);end=int(m[2] or start)
        lines=local.read_text(errors='replace').split('\n')
        if not (1<=start<=end<=record.get('lines',len(lines))):bad.append(key+'#'+u.fragment);continue
        path=record['path']
        if record['owner']!='.':path=path[len(record['owner'])+1:]
        url=record['origin']+'/blob/'+record['revision']+'/'+quote(path)+'#'+u.fragment
        last=min(record['lines'],max(end,start+10)) if end==start else end
        stop=min(start+139,last)
        txt='\n'.join(f'{i:5}  {lines[i-1][:600]}' for i in range(start,stop+1))
        if last>stop:txt+='\n… 更多行见原文件'
        a['data-id']=str(len(excerpts));a['title']='查看源码节选'
        excerpts.append([key+' · L'+str(start)+'–'+str(stop),txt,url])
    body=str(soup)
    for k,v in diagrams.items():body=body.replace(k,v)
    data=json.dumps(excerpts,ensure_ascii=False).replace('<','\\u003c')
    title=html.escape(soup.h1.get_text() if soup.h1 else file.stem)
    prefix='../' if file.parent!=root else ''
    doc=f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title><style>{style}</style><header><div><b>InferenceX　/　源码研究</b><a href="{prefix}README.html">研究导读</a><a href="{prefix}reports/index/index.html">全量索引</a><a href="{file.name}">Markdown</a></div></header><main><aside><b>本页目录</b>{''.join(toc)}</aside><article>{body}</article></main><footer>研究快照　·　2026.12.05</footer><dialog><button>关闭</button><strong></strong><pre></pre><a class="local">本地文件</a>　<a class="up">GitHub 固定行号</a></dialog><script>const excerpts={data};{js}</script></html>"""
    file.with_suffix('.html').write_text(doc)
    print(file.name,len(excerpts),'excerpts',len(diagrams),'diagrams',len(bad),'broken',bad[:25])
    return len(bad)
with sync_playwright() as pw:
    b=pw.chromium.launch(channel='chrome')
    ctx=b.new_context(offline=True);page=ctx.new_page();page.add_script_tag(path=str(mermaid))
    page.evaluate("""mermaid.initialize({startOnLoad:false,theme:'neutral',securityLevel:'strict',flowchart:{htmlLabels:false,nodeSpacing:18,rankSpacing:25}})""")
    n=sum(render(f,page) for f in files)
    b.close()
sys.exit(1 if n else 0)
