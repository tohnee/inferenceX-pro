"""Offline report checks. Requires render dependencies, Playwright and Chromium."""

import json
import re
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
from render import (
    EXPLORER,
    HERE,
    SECTIONS,
    MarkdownIt,
    blob,
    markdown as section_markdown,
)

IDS = ("439242", "440062", "445010")


def verify(here=HERE):
    html = here / "report.html"
    doc = BeautifulSoup(html.read_text(encoding="utf8"), "html.parser")
    assert [s["id"] for s in doc.select("article section")] == list(SECTIONS)
    assert len(doc.select("h1")) == 1
    contents = doc.select_one("article").get_text()
    markdown = (here / "report.md").read_text(encoding="utf8")
    assert all(s in contents and s in markdown for s in IDS)
    sections = {k: section_markdown(k, here) for k in SECTIONS}
    assert markdown == "\n\n---\n\n".join(sections.values()), "report.md is stale"
    renderer = MarkdownIt("commonmark", {"html": False}).enable("table")
    for k, source_md in sections.items():
        expected_text = BeautifulSoup(renderer.render(source_md), "html.parser")
        assert expected_text.get_text().split() == doc.find(id=k).get_text().split(), k
    source = json.loads(doc.select_one("#sources").string)
    assert len(source) > 0
    local = 0
    for a in doc.select("a[href]"):
        u = urlsplit(a["href"])
        p = unquote(u.path)
        if not u.scheme and not u.netloc:
            if p:
                assert (here / p).exists(), p
            elif u.fragment:
                assert doc.find(id=unquote(u.fragment)), u.fragment
            local += 1
        if "data-src" in a.attrs:
            src = source[int(a["data-src"])]
            m = re.fullmatch(r"/SemiAnalysisAI/([^/]+)/blob/([0-9a-f]{40})/(.+)", p)
            ns = re.fullmatch(r"L(\d+)(?:-L?(\d+))?", u.fragment)
            assert ns
            rows = blob(*m.groups()) if m else (here / p).read_text().splitlines()
            first = int(ns[1])
            last = int(ns[2] or first)
            end = min(len(rows), first + 10) if first == last else last
            expected = "\n".join(f"{i:5}  {rows[i - 1]}" for i in range(first, end + 1))
            assert src[1] == expected, a["href"]
    widths = [390, 1280]
    errors = []
    network = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(offline=True)
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on(
            "request",
            lambda req: (
                network.append(req.url)
                if req.url.startswith(("http:", "https:"))
                else None
            ),
        )
        page.goto(html.as_uri())
        assert page.locator("img").evaluate_all(
            "els=>els.every(x=>x.complete&&x.naturalWidth>0)"
        )
        for width in widths:
            page.set_viewport_size({"width": width, "height": 800})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        for k in SECTIONS:
            page.locator(f'nav a[href="#{k}"]').click()
            assert page.url.endswith("#" + k)
            links = page.locator(f"#{k} a[data-src]")
            if links.count():
                link = links.first
                link.click()
                dialog = page.locator("dialog")
                assert dialog.is_visible()
                assert (
                    dialog.locator("pre").text_content()
                    == source[int(link.get_attribute("data-src"))][1]
                )
                assert dialog.locator("a").evaluate("a=>a.href") == link.evaluate(
                    "a=>a.href"
                )
                page.keyboard.press("Escape")
                assert not dialog.is_visible()
        explore = (here / EXPLORER).exists()
        assert explore
        if explore:
            page.locator(f'header a[href="{EXPLORER}"]').click()
            assert page.url.endswith(EXPLORER)
            assert page.locator("h1").inner_text() and "439242" in page.content()
            from app.check_browser import verify_page

            interactions = verify_page(page)
        assert not network, network
        assert not errors, errors
        browser.close()
    return dict(
        offline=True,
        sections=list(SECTIONS),
        point_ids=list(IDS),
        source_excerpts=len(source),
        source_links=len(doc.select("a[data-src]")),
        local_links=local,
        verified_source_text=True,
        source_dialog=True,
        widths=widths,
        tables=len(doc.select("table")),
        chart=explore,
        explorer_interactions=interactions,
    )


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
