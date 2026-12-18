"""Paired-tab contention and teardown on the local synthetic fixture only."""

import argparse
import asyncio
import json
import os
import platform
import tempfile
from importlib.metadata import version
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter

from local import serve
from playwright.async_api import async_playwright, expect


async def gather_pages(contexts, url):
    async def open_page(context):
        page = await context.new_page()
        await page.goto(url)
        await expect(page.get_by_role("status")).to_have_text("Count: 0", timeout=10000)
        return page

    # Establish one cookie per browser before opening its second tab.
    first = await asyncio.gather(*(open_page(c) for c in contexts))
    second = await asyncio.gather(*(open_page(c) for c in contexts))
    return list(zip(first, second, strict=True))


async def wave(browser, url, process, snapshot):
    async def measure(sessions, clients):
        async with asyncio.timeout(20):
            while True:
                if snapshot.exists():
                    counts = json.loads(snapshot.read_text())
                    if (counts["clients"], counts["sessions"], counts["listeners"]) == (
                        clients,
                        sessions,
                        clients,
                    ):
                        return {**counts, "rss_bytes": process.memory_info().rss}
                await asyncio.sleep(0.05)

    start = await measure(0, 0)
    contexts = await asyncio.gather(*(browser.new_context() for _ in range(8)))
    pairs = await gather_pages(contexts, url)
    loaded = await measure(8, 16)

    async def update(index, pair):
        samples = []
        count = 0
        for step in range(12 + index):
            tick = perf_counter()
            targets = pair if step < 12 else pair[:1]
            await asyncio.gather(
                *(
                    page.get_by_role("button", name="Increment").click(timeout=5000)
                    for page in targets
                )
            )
            count += len(targets)
            await asyncio.gather(
                *(
                    expect(page.get_by_role("status")).to_have_text(f"Count: {count}")
                    for page in pair
                )
            )
            samples.append(round((perf_counter() - tick) * 1000, 2))
        return samples

    tick = perf_counter()
    series = await asyncio.gather(*(update(i, pair) for i, pair in enumerate(pairs)))
    elapsed = perf_counter() - tick
    expected = [24 + i for i in range(len(pairs))]
    for pair, count in zip(pairs, expected, strict=True):
        for page in pair:
            assert await page.get_by_role("status").inner_text() == f"Count: {count}"
    busy = await measure(8, 16)
    await asyncio.gather(*(pair[1].close() for pair in pairs))
    half = await measure(8, 8)

    # Each surviving tab must still see its own value after a document reload.
    async def restore(page, count):
        await page.reload()
        await expect(page.get_by_role("status")).to_have_text(f"Count: {count}")

    await asyncio.gather(
        *(restore(pair[0], n) for pair, n in zip(pairs, expected, strict=True))
    )
    tick = perf_counter()
    await asyncio.gather(*(c.close() for c in contexts))
    drained = await measure(0, 0)
    samples = [ms for batch in series for ms in batch]
    return {
        "start": start,
        "loaded": loaded,
        "busy": busy,
        "half_closed": half,
        "drained": drained,
        "drain_seconds": round(perf_counter() - tick, 2),
        "seconds": round(elapsed, 2),
        "clicks": sum(expected),
        "final_counts": expected,
        "round_median_ms": median(samples),
        "round_p95_ms": round(quantiles(samples, n=100, method="inclusive")[94], 2),
        "rounds_ms": series,
    }


async def run(waves):
    sdk = version("neskit")
    collect = os.environ.get("NESKIT_BENCH_GC") == "1"
    with tempfile.TemporaryDirectory() as temp:
        snapshot = Path(temp) / "counts.json"
        env = {**os.environ, "NESKIT_BENCH_SNAPSHOT": str(snapshot)}
        with serve("sessions", script="benchmarks/session_app.py", env=env) as (
            url,
            process,
            _,
        ):
            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    channel=os.getenv("BROWSER_CHANNEL", "chrome"),
                    args=["--disable-gpu"],
                )
                results = {
                    "sdk": sdk,
                    "python": platform.python_version(),
                    "browser": browser.version,
                    "ttl_seconds": 2,
                    "collect_on_drain": collect,
                    "waves": [
                        await wave(browser, url, process, snapshot)
                        for _ in range(waves)
                    ],
                }
                await browser.close()
    mode = "sessions-gc" if collect else "sessions"
    if waves != 3:
        mode += f"-{waves}waves"
    path = Path(f"benchmarks/{mode}-{sdk}.json")
    path.write_text(json.dumps(results, indent=2) + "\n")
    print(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--waves", type=int, default=3, help="1–100 cycles of 16 tabs")
    args = parser.parse_args()
    if not 1 <= args.waves <= 100:
        parser.error("Use 1–100 waves")
    asyncio.run(run(args.waves))
