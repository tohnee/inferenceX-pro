"""Optional Chromium UI checks. Run with Playwright and its Chromium installed."""
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(offline=True, viewport={"width": 1280, "height": 900})
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.goto((ROOT / "ledger.html").as_uri())

        def cat(c):
            page.locator('[data-cat="' + c + '"]').click()

        search = page.locator("#q").fill
        hits = page.locator("tr[data-id]")
        assert hits.count() == 7, errors
        assert (
            page.locator('[data-cat="false"]').get_attribute("aria-pressed") == "true"
        )
        page.locator('tr[data-id="439242"] button').click()
        detail = page.locator(".more")
        assert "73.77%" in detail.inner_text() and "18/18" in detail.inner_text()
        for a in detail.locator('a[href^="matching/"]').all():
            assert (ROOT / a.get_attribute("href")).exists()
        first = hits.first
        assert (
            first.locator("a")
            .first.get_attribute("href")
            .endswith("reproduce?id=439242")
        )
        assert (
            first.locator("a")
            .last.get_attribute("href")
            .startswith("https://storage.googleapis.com/")
        )
        page.locator('tr[data-id="439242"] button').click()
        assert detail.count() == 0
        search("MI355x run_cancelled")
        assert hits.count() == 1 and hits.first.get_attribute("data-id") == "445010"
        search("8983565236")
        assert hits.count() == 1 and hits.first.get_attribute("data-id") == "439242"
        search("")
        for c, n in [
            ("all", "6,448"),
            ("true", "6,157"),
            ("artifact_unavailable", "284"),
            ("field_missing", "0"),
        ]:
            cat(c)
            assert page.locator("#num").inner_text().startswith(n + " ")
        assert hits.count() == 0 and page.locator("#next").is_disabled()
        cat("all")
        assert hits.count() == 25
        id1 = hits.first.get_attribute("data-id")
        page.locator("#next").click()
        assert (
            id1 != hits.first.get_attribute("data-id")
            and page.locator("#page").inner_text() == "2 / 258"
        )
        page.locator("#prev").click()
        assert id1 == hits.first.get_attribute("data-id")
        cat("false")
        page.set_viewport_size({"width": 390, "height": 820})
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        search("439301")
        assert hits.count() == 1
        assert not errors, errors
        browser.close()
    print("本地 file:// 清单离线交互验证通过。")
