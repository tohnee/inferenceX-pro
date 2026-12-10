"""Build a local HTML reader and a combined Markdown report. Requires markdown-it-py, beautifulsoup4 and git."""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup
from markdown_it import MarkdownIt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SECTIONS = {
    "README": "结论与逐点结果",
    "upstream": "上游传递标记",
    "app": "入库与重试筛选",
    "regression": "七点回归实验",
    "frontier": "两次测量的图表前沿",
}
REPOS = {"InferenceX", "InferenceX-app", "agentx-harness"}
SELF = {"report.html", "report.md"}
EXPLORER = "frontier/explore.html"


@lru_cache(None)
def blob(repo, sha, path):
    if repo not in REPOS:
        raise ValueError(f"unexpected repository {repo}")
    root = os.getenv(repo.upper().replace("-", "_") + "_REPO", str(ROOT / repo))
    return (
        subprocess.check_output(
            ["git", "-C", root, "show", sha + ":" + path],
            env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
        )
        .decode()
        .splitlines()
    )


def slug(text):
    return re.sub(r"[^\w -]", "", text.lower()).replace(" ", "-")


def markdown(k, here):
    source = (here / (k + ".md")).read_text(encoding="utf8")
    if k == "README":
        source = re.sub(
            r"\[[^\]]+\]\(report\.(?:html|md)\)(?:[ \t]*·[ \t]*)?", "", source
        )
        return source
    # Increment ATX heading levels outside fenced blocks for a single top-level heading.
    out = []
    mark = None
    for line in source.splitlines(keepends=True):
        if m := re.match(r"^ {0,3}(`{3,}|~{3,})", line):
            fence = m[1]
            if mark is None:
                mark = fence
            elif fence.startswith(mark):
                mark = None
        elif mark is None:
            line = re.sub(r"^(#{1,5}) ", r"#\1 ", line)
        out.append(line)
    return "".join(out)


STYLE = """*{box-sizing:border-box}body{--ink:#183632;--green:#0d6056;--muted:#476761;color:var(--ink);margin:0;background:#fafaf4;font:16px/1.8 system-ui,-apple-system,'PingFang SC',sans-serif}header{background:#173c38;color:#fff}header>div,main{max-width:1260px;margin:auto;padding:0 26px}header>div{padding-block:13px;display:flex;align-items:center;gap:18px;flex-wrap:wrap}header b{margin-right:auto;font-size:15px;letter-spacing:.025em}header a{color:#d7f7e7;font-size:14px}header .explore{padding:4px 13px;border:1px solid #98c3b2;border-radius:5px;text-decoration:none}main{display:grid;grid-template-columns:190px minmax(0,1fr);gap:32px;padding-block:32px}article{min-width:0;overflow-wrap:anywhere}a{color:var(--green);text-underline-offset:3px;text-decoration-thickness:1px}a:hover{text-decoration-thickness:2px}a:focus-visible,button:focus-visible{outline:3px solid #bd6629;outline-offset:3px}nav{font-size:14px;align-self:start;position:sticky;top:20px}nav a{display:block;padding:6px 10px;text-decoration:none}nav a:hover,nav a[aria-current]{background:#e1eee4;border-radius:4px}nav span{display:inline-block;margin-right:8px;font:12px ui-monospace,monospace;opacity:.75}nav b,nav small{display:block;margin:4px 9px 9px}nav small{color:var(--muted);margin-top:16px}h1,h2,h3,h4{line-height:1.42}h1{font-size:clamp(27px,3.25vw,40px);letter-spacing:-.025em;margin:0 0 .55em}h2{font-size:24px;margin:32px 0 14px;border-top:2px solid #318275;padding-top:15px}h3{font-size:20px;margin:28px 0 12px}section+section{margin-top:3.2em}section+section>h2:first-child{font-size:28px}li{margin:.42em 0}img{max-width:100%;height:auto}code,pre{background:#edf0e8;font: .86em/1.65 ui-monospace,SFMono-Regular,monospace}code{padding:1px 2px}pre{padding:13px;overflow-x:auto;border-radius:4px}pre>code{font-size:1em}blockquote{margin:1.4em 0;padding:2px 17px;background:#e7f1e9;border-left:3px solid var(--green)}.tablewrap{max-width:100%;overflow-x:auto;border:1px solid #bdcbc4;border-radius:5px}table{width:100%;background:white;border-collapse:collapse;font-size:14px;line-height:1.65;font-variant-numeric:tabular-nums}th,td{min-width:76px;text-align:left;padding:8px 10px;border:1px solid #d2ddd7}th{background:#e0ece4}tr:nth-child(2n) td{background:#f6f9f6}dialog{width:min(900px,94vw);border:0;border-radius:8px;background:#fafbf4;color:var(--ink)}dialog strong{display:block;overflow-wrap:anywhere;line-height:1.5;font-size:14px}dialog::backdrop{background:rgba(10,28,31,.78)}dialog button{cursor:pointer;float:right;margin-left:12px;padding:5px 12px;border:1px solid #a9bdb3;border-radius:4px;background:#fff}dialog pre{max-height:59vh;font-size:13px}footer{margin-top:3em;border-top:1px solid #91ab9f;padding:15px 0;font-size:14px}@media(max-width:780px){main{display:block;padding:15px}header>div{padding-inline:15px;gap:10px}nav{position:static;padding-bottom:18px}nav b,nav small{display:none}nav a{display:inline-block;padding:4px 8px}h2{font-size:21px}.tablewrap th{white-space:nowrap}}@media print{nav,header,footer,dialog{display:none}body{font-size:11px;background:#fff}main{display:block;max-width:none}.tablewrap{overflow:visible}td,th{min-width:0;padding:3px}table{font-size:10px}pre{white-space:pre-wrap}}"""
SCRIPT = """const d=document.querySelector('dialog'),source=JSON.parse(document.querySelector('#sources').textContent);
d.querySelector('button').onclick=()=>d.close();
document.addEventListener('click',e=>{const a=e.target.closest('a[data-src]');if(!a||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;e.preventDefault();const [label,body]=source[a.dataset.src];d.querySelector('strong').textContent=label;const pre=d.querySelector('pre');pre.textContent=body;d.querySelector('a').href=a.href;d.showModal();pre.scrollTop=0;pre.scrollLeft=0});
const list=[...document.querySelectorAll('article section')];function change(){const visible=list.filter(x=>x.getBoundingClientRect().top<window.innerHeight*.3).pop()||list[0];document.querySelectorAll('nav a').forEach(a=>{if(a.hash==='#'+visible.id)a.setAttribute('aria-current','location');else a.removeAttribute('aria-current')})}
window.addEventListener('scroll',change,{passive:true});change();"""


def build(here=HERE):
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    docs, headings = {}, {}
    chunks = []
    src = []
    indices = {}
    locals_ = 0
    citations = 0
    images = 0
    for k in SECTIONS:
        raw = markdown(k, here)
        chunks.append(raw)
        doc = BeautifulSoup(md.render(raw), "html.parser")
        docs[k] = doc
        slugs = {}
        for i, h in enumerate(doc.select("h1,h2,h3,h4,h5,h6")):
            key = slug(h.get_text())
            dup = slugs.get(key, 0)
            slugs[key] = dup + 1
            h["id"] = f"{k}-{i}"
            headings[(k, key + ("-" + str(dup) if dup else ""))] = h["id"]
        for t in doc.select("table"):
            t.wrap(
                doc.new_tag(
                    "div",
                    attrs={
                        "class": "tablewrap",
                        "tabindex": "0",
                        "aria-label": "可横向滚动的表格",
                    },
                )
            )
    for k, doc in docs.items():
        for a in doc.select("a[href]"):
            url = a["href"]
            u = urlsplit(url)
            p = unquote(u.path)
            fragment = unquote(u.fragment)
            if not u.scheme and not u.netloc:
                if p and p not in SELF and not (here / p).exists():
                    raise FileNotFoundError(f"{k}.md links to {p}")
                locals_ += 1
                target = (
                    Path(p).stem
                    if p and Path(p).parent == Path(".") and p.endswith(".md")
                    else (k if not p else None)
                )
                if target in SECTIONS:
                    if fragment:
                        a["href"] = "#" + (
                            fragment
                            if fragment in SECTIONS
                            else headings[(target, fragment)]
                        )
                    else:
                        a["href"] = "#" + target
            m = re.fullmatch(r"/SemiAnalysisAI/([^/]+)/blob/([\da-f]{40})/(.+)", p)
            line = re.fullmatch(r"L(\d+)(?:-L?(\d+))?", fragment)
            if not line:
                continue
            if u.hostname == "github.com" and m and m[1] in REPOS:
                rows = blob(*m.groups())
                prefix = f"{m[1]} · {m[2][:10]} · {m[3]}"
            elif not u.scheme and not u.netloc and (here / p).is_file():
                rows = (here / p).read_text().splitlines()
                prefix = p
            else:
                continue
            first = int(line[1])
            last = int(line[2] or first)
            if not 1 <= first <= last <= len(rows):
                raise ValueError(f"{url} outside {len(rows)} lines")
            end = min(len(rows), first + 10) if first == last else last
            if url not in indices:
                indices[url] = len(src)
                label = f"{prefix} · L{first}–L{end}"
                src.append(
                    [
                        label,
                        "\n".join(
                            f"{i:5}  {rows[i - 1]}" for i in range(first, end + 1)
                        ),
                    ]
                )
            a["data-src"] = str(indices[url])
            a["title"] = "查看固定提交的源码"
            citations += 1
        for img in doc.select("img"):
            file = here / unquote(img["src"])
            mime = mimetypes.guess_type(file.name)[0]
            if not mime or not mime.startswith("image/"):
                raise ValueError(file)
            img["src"] = (
                "data:"
                + mime
                + ";base64,"
                + base64.b64encode(file.read_bytes()).decode()
            )
            images += 1
    toc = "".join(
        f'<a href="#{k}"><span>{i:02d}</span>{title}</a>'
        for i, (k, title) in enumerate(SECTIONS.items(), 1)
    )
    article = "".join(f'<section id="{k}">{doc}</section>' for k, doc in docs.items())
    data = json.dumps(src, ensure_ascii=False).replace("<", r"\u003c")
    explore = (
        f'<a class="explore" href="{EXPLORER}">比较修复前后前沿 →</a>'
        if (here / EXPLORER).exists()
        else '<a href="#frontier">图表前沿</a>'
    )
    script = (
        '<a href="verify.sh">复现脚本</a>' if (here / "verify.sh").is_file() else ""
    )
    html = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>AgentX 有效性修复 · 七个历史测点</title><style>{STYLE}</style></head><body><header><div><b>InferenceX　/　有效性修复</b>{explore}<a href="report.md">Markdown</a>{script}</div></header><main><nav aria-label="报告章节"><b>报告章节</b>{toc}<small>点击带行号的引用，可离线核对相应代码。</small></nav><article>{article}<footer><a href="#README">返回结论</a></footer></article></main><dialog aria-labelledby="source-title"><button>关闭</button><strong id="source-title"></strong><pre></pre><a>打开完整文件</a></dialog><script type="application/json" id="sources">{data}</script><script>{SCRIPT}</script></body></html>"""
    (here / "report.html").write_text(html, encoding="utf8")
    (here / "report.md").write_text("\n\n---\n\n".join(chunks), encoding="utf8")
    return dict(
        sections=len(docs),
        sources=len(src),
        source_links=citations,
        local_links=locals_,
        images=images,
    )


if __name__ == "__main__":
    print(json.dumps(build()))
