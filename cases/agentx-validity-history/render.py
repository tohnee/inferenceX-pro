"""Build complete Markdown and HTML with embedded screenshots and source excerpts. Requires markdown-it-py, beautifulsoup4, git."""

from pathlib import Path
from markdown_it import MarkdownIt
from bs4 import BeautifulSoup
from urllib.parse import urlsplit, unquote
from functools import lru_cache
import base64, json, subprocess, re, html

here = Path(__file__).resolve().parent
root = here.parents[1]
files = [
    "README",
    "visibility",
    "audit",
    "publication",
    "population",
    "acquisition",
    "matching",
    "supplemental",
]
titles = [
    "结论与统计",
    "历史看板反例",
    "原始测量与原因",
    "生产发布证据",
    "历史分母",
    "工件获取",
    "逐点匹配",
    "不可得项补查",
]
md = MarkdownIt("commonmark", {"html": False}).enable("table")
ss = []
chunks = []
toc = []
excerpts = []
images = 0
local = 0


@lru_cache(None)
def lines(repo, version, path):
    assert repo in ("InferenceX", "InferenceX-app", "agentx-harness") and re.fullmatch(
        "[0-9a-f]{40}", version
    )
    return (
        subprocess.check_output(
            ["git", "-C", root / repo, "show", version + ":" + path]
        )
        .decode()
        .splitlines()
    )


for k, title in zip(files, titles):
    source = (here / (k + ".md")).read_text()
    if k == "README":
        source = source.replace(
            "[完整离线报告](report.html) · [完整 Markdown](report.md) · ", ""
        )
        i = source.find("## 哪个反例")
        if i < 0:
            i = len(source)
        source = (
            source[:i]
            + "![历史前沿上的点 439301，显示每芯片吞吐 778.462 和 P90 交互速度 20.713](visibility/browser/chart-439301.png)\n\n*历史点 #439301 · MI325X · 并发 2。来源工件标记为 false，图表开启最优筛选后仍保留此点。见[浏览器记录](visibility/browser/observations.json)。*\n\n"
            + source[i:]
        )
    else:
        source = re.sub(r"(?m)^(#{1,5}) ", r"#\1 ", source)
    if k == "visibility":
        source = re.sub(
            r"!\[([^\]]+)\]\(visibility/browser/chart-439301.png\)",
            r"[查看主点截图原文件](visibility/browser/chart-439301.png)",
            source,
        )
    chunks.append(source)
    doc = BeautifulSoup(md.render(source), "html.parser")
    for i, h in enumerate(doc.select("h2,h3")):
        h["id"] = k + "-" + str(i)
    toc.append(f'<a href="#{k}">{title}</a>')
    for t in doc.select("table"):
        t.wrap(doc.new_tag("div", attrs={"class": "scroll"}))
    for a in doc.select("a[href]"):
        u = urlsplit(a["href"])
        p = unquote(u.path)
        if not u.scheme and p:
            assert (here / p).exists() or p in ("report.md", "report.html"), p
            local += 1
            if p in (n + ".md" for n in files):
                a["href"] = "#" + p[:-3]
        m = re.fullmatch(r"/SemiAnalysisAI/([^/]+)/blob/([0-9a-f]{40})/(.*)", p)
        anchor = re.fullmatch(r"L(\d+)(?:-L?(\d+))?", u.fragment)
        if u.hostname == "github.com" and m:
            repo, rev, f = m.groups()
            text = lines(repo, rev, f)
            if not anchor:
                continue
            start, end = int(anchor[1]), int(anchor[2] or anchor[1])
            assert 1 <= start <= end <= len(text), (a["href"], len(text))
            end = min((start + 10 if start == end else end), len(text), start + 110)
            txt = "\n".join(
                f"{j:5}  {text[j - 1][:400]}" for j in range(start, end + 1)
            )
            a["data-src"] = len(excerpts)
            a["title"] = "查看固定提交的源码"
            excerpts.append([f"{repo} · {rev[:8]} · {f}", txt])
    for im in doc.select("img"):
        f = here / unquote(im["src"])
        assert f.suffix == ".png"
        im["src"] = "data:image/png;base64," + base64.b64encode(f.read_bytes()).decode()
        images += 1
    ss.append(f'<section id="{k}">' + str(doc) + "</section>")
(here / "report.md").write_text("\n\n---\n\n".join(chunks))
style = """*{box-sizing:border-box}body{margin:0;color:#1b3036;background:#f8f8f4;font:16px/1.82 system-ui,sans-serif}header{background:#123e3f;color:#effefa;padding:16px 5%;display:flex;align-items:center;gap:18px;flex-wrap:wrap}header b{margin-right:auto}header a{color:#b8e9df}main{max-width:1220px;margin:28px auto;display:grid;grid-template-columns:160px minmax(0,1fr);gap:32px;padding:0 24px}nav{position:sticky;top:15px;align-self:start;font-size:14px}nav a{display:block;margin:12px 0}article{min-width:0;overflow-wrap:anywhere}a{color:#136455;text-underline-offset:3px}h1{font-size:clamp(27px,3vw,40px);line-height:1.25;margin-top:0}h2{border-top:2px solid #28756d;margin-top:36px;padding-top:18px;font-size:23px}h3{font-size:20px;margin-top:32px}img{max-width:100%;height:auto;border:1px solid #bfccca}pre{padding:12px;background:#e8ece8;overflow:auto;line-height:1.6}code{font-size:.86em;background:#e8ece8}.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:14px;line-height:1.68;background:white}th,td{text-align:left;min-width:75px;padding:8px;border:1px solid #c7d3ce}th{background:#e1ede7}li{margin:6px 0}dialog{width:860px;max-width:94vw;background:#f9faf5;border:none;border-radius:8px}dialog::backdrop{background:#102f39bf}dialog pre{font-size:13px;max-height:60vh}dialog strong{overflow-wrap:anywhere}button{float:right;cursor:pointer}small{color:#476660}@media(max-width:760px){main{display:block;padding:0 14px}nav{position:static;margin-bottom:20px}nav a{display:inline-block;margin:4px 12px 4px 0}nav small,nav strong{display:none}}@media print{header,nav{display:none}main{display:block}body{background:white}}"""
js = """const box=document.querySelector('dialog');box.querySelector('button').onclick=()=>box.close();document.addEventListener('click',e=>{const a=e.target.closest('a[data-src]');if(!a||e.metaKey||e.ctrlKey||e.shiftKey)return;e.preventDefault();const [title,text]=ex[a.dataset.src];box.querySelector('strong').textContent=title;box.querySelector('pre').textContent=text;box.querySelector('a').href=a.href;box.showModal();box.querySelector('pre').scrollTop=0});"""
style += "header .ledger{border:1px solid #8fb4ad;border-radius:5px;text-decoration:none;padding:4px 12px;font-weight:650}header{padding-block:12px}a:focus-visible,button:focus-visible{outline:3px solid #e97a3e;outline-offset:2px}article em{font-style:normal;font-size:.88em;color:#47665a}section+section{margin-top:3em}section+section h2{font-size:1.65em}h1{max-width:24em}header b{letter-spacing:.035em}nav a{text-decoration-thickness:1px}h3{line-height:1.45}.scroll table{font-variant-numeric:tabular-nums}@media(max-width:760px){header{gap:10px;padding:10px 14px;font-size:13px}nav{padding-bottom:12px}main{margin:15px auto}h1{font-size:28px}h2{margin-top:26px}.scroll th{white-space:nowrap}}"
data = json.dumps(excerpts, ensure_ascii=False).replace("<", "\\u003c")
page = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>AgentX 历史测点审计 · 无效标记与正式发布</title><style>{style}</style><header><b>InferenceX　/　历史审计</b><a class="ledger" href="ledger.html">查阅 6,448 个测点 →</a><a href="report.md">Markdown</a><a href="verify.sh">复现脚本</a></header><main><nav><strong>阅读目录</strong>{"".join(toc)}<small>带行号的源码引用可离线展开。</small></nav><article>{"".join(ss)}</article></main><dialog><button>关闭</button><strong></strong><pre></pre><a>在 GitHub 查看完整源码</a></dialog><script>const ex={data};{js}</script></html>"""
(here / "report.html").write_text(page)
print(dict(images=images, source_excerpts=len(excerpts), local_links=local))
