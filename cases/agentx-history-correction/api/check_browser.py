"""Offline interactive chart regression."""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def check(path):
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for width in [390, 1280]:
            ctx = b.new_context(offline=True, viewport={"width": width, "height": 820})
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e, sink=errors: sink.append(str(e)))
            page.goto(path.resolve().as_uri())
            phases = page.locator("#stage option").evaluate_all(
                "els=>els.map(x=>x.value)"
            )
            assert len(phases) >= 4
            page.check("#keep")
            for id in ["439301", "440062"]:
                page.select_option("#point", id)
                for phase in phases:
                    page.select_option("#stage", phase)
                    applied = phase in ["after", "idempotent"]
                    assert ("2816" if applied else "289") in page.inner_text(
                        "#trace-title"
                    )
                    for when in ["historical", "run", "latest"]:
                        page.select_option("#when", when)
                        if when == "latest":
                            assert "最新截面" in page.inner_text("#result")
                            assert page.locator("#rows tr.hi").count() == 0
                        elif applied and id == "439301":
                            assert "已撤下" in page.inner_text("#result")
                            assert page.locator("#rows tr").count() == 2
                            assert page.locator("#rows tr.hi").count() == 0
                        elif applied and id == "440062":
                            assert "有效重试" in page.inner_text("#result")
                            assert "9440062" in page.inner_text("#tip")
                        else:
                            assert "通过两项筛选" in page.inner_text("#result")
            page.click("summary")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert not errors, errors
            ctx.close()
        b.close()
    print("Offline chart tested at 390px and 1280px")


if __name__ == "__main__":
    folder = (
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else Path(__file__).resolve().parents[1] / "evidence/api"
    )
    check(folder / "explore.html")
