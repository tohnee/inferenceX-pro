"""Assert the frozen trial, independently calculate area, and inspect both ZIPs for #440062."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent


def check(d):
    res = json.loads((d / "outcomes.json").read_bytes())
    data = json.loads(gzip.decompress((d / "projections.json.gz").read_bytes()))
    assert [res[k] for k in ["sources", "workflows", "baselineChecks"]] == [549, 75, 30]
    assert len(data) == 6
    coords = {
        "439301": (20.712510356255176, 778.46172),
        "440062": (69.93006993006993, 10015.67539),
    }
    for id, t in res["targets"].items():
        trials = t["scenarios"]
        orig = trials["public"]
        assert len(trials) == 16 and all(
            exp["projection"] in data for exp in trials.values()
        )
        for group in [
            "database",
            "regenerated",
            "selectedRuns",
            "retime/database",
            "retime/selectedRuns",
        ]:
            assert (
                trials[group + "/true"]
                == trials[group + "/false"]
                == trials[group + "/missing"]
            )
        for group in ["database", "regenerated"]:
            p = trials[group + "/false"]
            assert p == orig
            assert p["views"]["latest-rows"] == {"n": 171, "found": False}
            v = p["views"]["historical-front"]["picked"]
            assert (
                v["id"] == id
                and v["frontier"]
                and v["bestPerSku"]
                and (v["x"], v["y"]) == coords[id]
            )
        full = trials["selectedRuns/false"]
        assert full["runPoints"] == 7
        assert full["sameMeasurement"] == (id == "439301")
        if id == "439301":
            assert full == orig
        else:
            v = full["views"]["historical-front"]["picked"]
            assert (
                v["id"] == "9000003"
                and v["frontier"]
                and v["bestPerSku"]
                and (v["x"], v["y"]) == (74.29420505200595, 9651.09687)
            )
            assert not any(
                z["id"] == id
                for z in data[full["projection"]]["historical-all"]["points"]
            )
        ret = trials["retime/database/false"]
        v = ret["views"]["latest-all"]["picked"]
        assert v["frontier"] and (v["bestPerSku"] == (id == "439301"))
        points = data[orig["projection"]]["historical-all"]["points"]
        expected = {
            "mi325x_sglang": 21090.417,
            "mi355x_atom": 1168536.659,
            "mi355x_sglang": 780849.841,
        }
        for k in {pt["hwKey"] for pt in points}:
            pts = sorted(
                (pt for pt in points if pt["hwKey"] == k), key=lambda pt: -pt["x"]
            )
            high = area = 0
            for p in pts:
                ok = p["y"] > high
                assert ok == p["frontier"]
                if ok:
                    area += p["x"] * (p["y"] - high)
                    high = p["y"]
            assert round(area, 3) == expected[k]
    inventory = {
        a["id"]: a
        for a in json.loads((HERE.parent / "pipeline/inventory.json").read_text())[
            "31765309673"
        ]["artifacts"]
    }
    for aid, flag, path in [
        (9210205845, False, "upstream"),
        (9211896755, True, "pipeline"),
    ]:
        a = HERE.parent / path / "archives" / f"{aid}.zip"
        assert (
            "sha256:" + hashlib.sha256(a.read_bytes()).hexdigest()
            == inventory[aid]["digest"]
        )
        with ZipFile(a) as z:
            assert (
                json.loads(z.read("aiperf_artifacts/profile_export_aiperf.json"))[
                    "metadata"
                ]["submission_valid"]
                == flag
            )
    print(
        "OK: all state projections, identity replacement, coordinates, frontiers, area, original/retry flags"
    )


def browser(path):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for width in (390, 1280):
            ctx = b.new_context(offline=True, viewport={"width": width, "height": 880})
            p = ctx.new_page()
            errors = []
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.goto(path.resolve().as_uri())
            text = lambda: p.inner_text("#result")
            assert "通过两项筛选" in text()
            assert p.locator("#rows tr").count() == 7
            p.check("#keep")
            assert p.locator("#rows tr").count() == 3
            p.select_option("#point", "440062")
            assert p.locator("#rows tr").count() == 6
            for state in ["true", "missing", "false"]:
                p.select_option("#flag", state)
                assert "通过两项筛选" in text()
            p.select_option("#when", "latest")
            assert "未进入该时间截面" in text()
            p.select_option("#when", "retime")
            assert "未通过两项筛选" in text()
            p.select_option("#when", "historical")
            p.select_option("#method", "selectedRuns")
            assert "原测量未被选中" in text() and "新测量" in p.inner_text("#tip")
            p.click("summary")
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors
            ctx.close()
        b.close()
    print("OK: offline browser controls and overflow at 390px / 1280px")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path, nargs="?", default=HERE)
    ap.add_argument("--browser", action="store_true")
    a = ap.parse_args()
    check(a.folder)
    if a.browser:
        browser(a.folder / "explore.html")
