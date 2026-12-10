"""Exercise every observed SQL step through the standalone reader while offline."""

from pathlib import Path
import json, sys
from playwright.sync_api import sync_playwright


def main(d):
    summary = json.loads((d / "summary.json").read_bytes())
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for width in (390, 1280):
            errors = []
            ctx = browser.new_context(
                offline=True, viewport=dict(width=width, height=900)
            )
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto((d / "explore.html").resolve().as_uri())
            events = 0
            for p in ("439242", "440062", "445010"):
                page.select_option("#point", p)
                choices = [row for row in summary if row["id"] == p]
                assert page.locator("#scenario option").count() == len(choices)
                assert "吻合" in page.locator("#diff").inner_text()
                for i, c in enumerate(choices):
                    page.select_option("#scenario", str(i))
                    data = json.loads((d / (c["trial"] + ".json")).read_bytes())[
                        "events"
                    ]
                    assert len(data) == page.locator(".line").count()
                    assert "首次" in page.locator("#status").inner_text()
                    page.locator(".line").first.click()
                    assert not page.locator("#prev").is_enabled()
                    for j, e in enumerate(data):
                        if j:
                            page.locator("#next").click()
                        actual = page.locator(".card strong").all_text_contents()
                        src = {
                            None: "空位",
                            "original": "无效原件",
                            "replacement": "有效重试",
                        }
                        assert actual == [
                            src[e["new_state"][k + "_source"]]
                            for k in ("metrics", "profile", "log")
                        ]
                        assert str(e["seq"]) in page.locator("#event").inner_text()
                        assert page.evaluate(
                            "document.documentElement.scrollWidth<=window.innerWidth"
                        )
                        events += 1
                    assert not page.locator("#next").is_enabled()
                    page.locator("#prev").click()
                    assert page.locator("#next").is_enabled()
                    page.locator("summary").click()
                    assert page.locator("#query").inner_text()
                    assert (
                        page.locator("#source").get_attribute("href")
                        == c["trial"] + ".json"
                    )
                    page.locator("summary").click()
            assert not errors
            print(
                width,
                "px,",
                len(summary),
                "trials,",
                events,
                "SQL observations, no errors",
            )
            ctx.close()
        browser.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent)
