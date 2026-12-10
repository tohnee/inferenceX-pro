"""Check the offline comparison for both targets without contacting a dashboard."""

import sys
from pathlib import Path
from playwright.sync_api import sync_playwright


def browser(path):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for width in [390, 1280]:
            ctx = browser.new_context(
                offline=True, viewport={"width": width, "height": 820}
            )
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(path.resolve().as_uri())
            assert "已排除" in page.inner_text("#result")
            assert "#439301" in page.inner_text("#delta")
            page.check("#oldversion")
            assert "通过两项筛选" in page.inner_text("#result")
            page.check("#keep")
            page.check("#patched")
            for point in ["439301", "440062"]:
                page.select_option("#point", point)
                for flag in ["true", "missing"]:
                    page.select_option("#flag", flag)
                    assert "通过两项筛选" in page.inner_text("#result")
                page.select_option("#flag", "false")
                assert "已排除" in page.inner_text("#result")
            page.select_option("#method", "selectedRuns")
            assert "重试接替" in page.inner_text("#result")
            assert "新测量" in page.inner_text("#tip")
            page.select_option("#when", "latest")
            assert page.locator("#rows tr.hi").count() == 0
            page.click("summary")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert not errors
            ctx.close()
        browser.close()
    print("OK offline browser at 390px and 1280px")


if __name__ == "__main__":
    browser(
        (Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent)
        / "explore.html"
    )
