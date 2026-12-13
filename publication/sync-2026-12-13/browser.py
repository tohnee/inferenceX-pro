"""Exercise the App replay and upstream AgentX chart keyboard component in local Chromium."""

import json
import subprocess
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
source = ROOT / "cases/agentx-validity-history/population/points.jsonl"
ids = {439309, 439222, 439228, 439270, 439524}
samples = {
    str(r["id"]): r
    for r in map(json.loads, source.read_bytes().splitlines())
    if int(r["id"]) in ids
}
rates = [
    [r["point"], r["checked"]["server_gpu_cache_hit_rate"]]
    for r in json.loads((HERE / "results.json").read_bytes())["results"]
    if r["decision"] == "cache"
]
assert len(samples) == 5 and len(rates) == 4
with tempfile.TemporaryDirectory() as d, sync_playwright() as pw:
    js = Path(d) / "app.js"
    subprocess.run(
        [
            "bun",
            "build",
            HERE / "browser.ts",
            "--target=browser",
            "--format=iife",
            "--outfile",
            js,
            "--define",
            'process.env.NODE_ENV="production"',
        ],
        check=True,
        cwd=ROOT / "InferenceX-app/packages/app",
    )
    browser = pw.chromium.launch()
    page = browser.new_page(offline=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_content('<main id="app"></main>')
    page.evaluate(
        "data=>Object.assign(window,data)", dict(samples=samples, counters=rates)
    )
    page.add_script_tag(path=str(js))
    if errors:
        raise RuntimeError(errors)
    result = page.evaluate("()=>window.projection")
    assert abs(result["deployed"] - 34.74697) < 1e-6
    assert abs(result["uncached"] - 115.39848) < 1e-5
    first, last = result["frames"]
    assert first == [[439228, 10833.10515]]
    assert [439524, 10965.61491] in last and 439228 not in dict(last)
    slider = page.get_by_role("slider", name="AgentX")
    seen = []
    for key, index in [
        ("Home", 0),
        ("ArrowRight", 1),
        ("ArrowRight", 2),
        ("End", 3),
        ("ArrowLeft", 2),
    ]:
        slider.press(key)
        expect(slider).to_have_attribute("aria-valuenow", str(index + 1))
        text = slider.get_attribute("aria-valuetext")
        assert rates[index][0] in text and f"{rates[index][1]:.9f}" in text
        seen.append(rates[index][0])
    assert not errors, errors
    print(json.dumps(dict(chromium=browser.version, keyboard=seen, projection=result)))
    browser.close()
