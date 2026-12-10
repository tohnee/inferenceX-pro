"""Render the case report offline. Optional dependency: markdown-it-py."""
from base64 import b64encode
from pathlib import Path
from markdown_it import MarkdownIt

case = Path(__file__).resolve().parents[1]
body = MarkdownIt("commonmark", {"html": False}).enable("table").render((case / "report.md").read_text())
body = body.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")
figure = b64encode((case / "evidence/token-ledgers.svg").read_bytes()).decode("ascii")
body = body.replace('src="evidence/token-ledgers.svg"', f'src="data:image/svg+xml;base64,{figure}"')
style = """
:root{color-scheme:light;--ink:#183239;--accent:#096656;--line:#cddbd8}
*{box-sizing:border-box}html{background:#f4f7f6}body{margin:0;font:16px/1.76 -apple-system,BlinkMacSystemFont,"PingFang SC","Noto Sans CJK SC",sans-serif;color:var(--ink)}
main{max-width:1080px;margin:30px auto;background:#fff;padding:clamp(22px,5vw,65px);border:1px solid var(--line)}
h1,h2{line-height:1.35;text-wrap:balance}h1{font-size:clamp(29px,4vw,44px);letter-spacing:-.04em;margin:0 0 .55em}
h1+p{color:#49635d;margin:0 0 2em;font-size:.94rem}h2{font-size:1.4rem;color:#124b42;border-top:1px solid var(--line);padding-top:1.1em;margin-top:1.8em}
p{margin:.85em 0}a{color:var(--accent);text-underline-offset:3px;text-decoration-thickness:1px}code{font-size:.85em;overflow-wrap:anywhere;background:#eef3f2;padding:.12em .28em}
.scroll{overflow:auto;margin:1.1em 0}table{border-collapse:collapse;width:100%;font-size:.90rem;font-variant-numeric:tabular-nums}th,td{border-bottom:1px solid var(--line);padding:.57rem .7rem;vertical-align:top}th{background:#e9f3f0;color:#174e43;text-align:left}tbody tr:nth-child(even){background:#f7faf9}p img{max-width:100%;width:830px;display:block;margin:1.2rem auto}
@media(max-width:650px){main{margin:0;border:0}table{min-width:600px}h2{font-size:1.26rem}}
@media print{html{background:#fff}main{margin:0;padding:5mm;border:0;max-width:none}body{font-size:10pt}.scroll{overflow:visible}table{min-width:0}tr{break-inside:avoid}h2{break-after:avoid}a{color:inherit}}
"""
page = f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AgentX GPU 缓存计数核查 · #445708 和 #445709</title><style>{style}</style></head><body><main>{body}</main></body></html>'
(case / "report.html").write_text(page + "\n")

