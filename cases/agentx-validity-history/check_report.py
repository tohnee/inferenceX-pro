"""Offline reader checks. Requires Playwright and Chromium."""

from pathlib import Path
from playwright.sync_api import sync_playwright
import json

root = Path(__file__).resolve().parent
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(offline=True)
    err = []
    page.on("pageerror", lambda e: err.append(str(e)))
    page.goto((root / "report.html").as_uri())
    assert (
        page.locator("article section").count() == 8 and page.locator("h1").count() == 1
    )
    N = page.locator("a[data-src]").count()
    assert N >= 20
    assert page.locator("img").count() and page.locator("img").evaluate_all(
        "els=>els.every(x=>x.complete&&x.naturalWidth>0)"
    )
    for width in (390, 1280):
        page.set_viewport_size(dict(width=width, height=780))
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    page.locator("a[data-src]").first.click()
    assert page.locator("dialog").is_visible()
    assert page.locator("dialog pre").inner_text().strip()
    page.keyboard.press("Escape")
    page.locator("nav a").last.click()
    assert page.url.endswith("#supplemental")
    assert page.locator("#README img").count() >= 1 and "439301" in page.locator(
        "#README img"
    ).first.get_attribute("alt")
    assert page.locator('header a[href="ledger.html"]').count() == 1
    assert page.locator("nav a").count() == 8
    assert page.locator('a[href^="#"]').evaluate_all(
        "els=>els.every(el=>document.getElementById(el.hash.slice(1)))"
    )
    table_ct = page.locator("table").count()
    image_ct = page.locator("img").count()
    page.locator('header a[href="ledger.html"]').click()
    assert (
        page.url.endswith("ledger.html") and page.locator("body").inner_text().strip()
    )
    assert not err
    print(
        json.dumps(
            dict(
                offline=True,
                sections=8,
                source_excerpts=N,
                images=image_ct,
                tables=table_ct,
                ledger=True,
                widths=[390, 1280],
                source_dialog=True,
                links=True,
            ),
            indent=2,
        )
    )
    browser.close()
