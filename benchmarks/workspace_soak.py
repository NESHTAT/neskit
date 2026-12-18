"""Exercise four independent Order insights projects with rolling restarts."""

import argparse
import asyncio
import json
import os
import platform
import re
import sqlite3
import tempfile
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from time import perf_counter

import psutil
from playwright.async_api import async_playwright, expect

import neskit as nk
from neskit.layouts import order_insights
from neskit.workspace import Workspace


async def totals(charts, index, count):
    for column, value in (
        ("Units", str(index * count)),
        ("Amount", f"{Decimal(f'{index}.25') * count:.2f}"),
    ):
        pattern = rf"Sum of {column} by .*? · Total: {re.escape(value)}(?: ·|$)"
        await expect(charts.get_by_text(re.compile(pattern))).to_be_visible(
            timeout=10000
        )


async def start(manager, context, index, count):
    name = f"orders-{index}"
    project = manager.projects[name]
    manager.start(name)
    async with asyncio.timeout(25):
        while project.state == "Starting":
            await asyncio.sleep(0.05)
    assert project.state == "Running", list(project.logs)
    orders, charts = await asyncio.gather(context.new_page(), context.new_page())
    await asyncio.gather(
        orders.goto(project.address), charts.goto(project.address + "insights")
    )
    await expect(orders.get_by_role("button", name="Add record")).to_be_visible()
    if count:
        await totals(charts, index, count)
    return orders, charts


async def write(pages, index, count):
    orders, charts = pages
    await orders.get_by_role("button", name="Add record").click()
    customer = f"Demo-{index}-{count}"
    for field, value in (
        ("Customer", customer),
        ("Region", f"Region-{index}"),
        ("Units", str(index)),
        ("Amount", f"{index}.25"),
    ):
        await orders.get_by_label(field, exact=True).fill(value)
    await orders.get_by_role("button", name="Save record").click()
    await expect(orders.get_by_role("dialog")).to_have_count(0)
    await charts.get_by_role("button", name="Refresh linked charts").click()
    await totals(charts, index, count)


def verify_db(project, index, count):
    path = project.directory / "app.sqlite3"
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        customers = [
            json.loads(row[0])["Customer"]
            for row in db.execute("SELECT payload FROM neskit_records ORDER BY seq")
        ]
    assert customers == [f"Demo-{index}-{n}" for n in range(1, count + 1)]


async def exercise(manager, context, rounds, interval):
    indices = range(1, 5)
    for i in indices:
        manager.create_draft(f"orders-{i}", order_insights())
    manager.create("spare", "counter")
    projects = [manager.projects[f"orders-{i}"] for i in indices]
    pages = await asyncio.gather(*(start(manager, context, i, 0) for i in indices))
    assert len({p.address for p in projects}) == 4
    try:
        manager.start("spare")
    except ValueError as exc:
        assert "Four apps" in str(exc)
    else:
        raise AssertionError("Fifth app started")
    samples = []
    for n in range(1, rounds + 1):
        tick = perf_counter()
        await asyncio.gather(*(write(pages[i - 1], i, n) for i in indices))
        sample = {
            "round": n,
            "write_and_refresh_ms": round((perf_counter() - tick) * 1000),
            "rss_bytes": [
                psutil.Process(p.process.pid).memory_info().rss for p in projects
            ],
        }
        if n % interval == 0:
            slot = (n // interval - 1) % 4
            project = projects[slot]
            old = project.process
            await asyncio.gather(*(page.close() for page in pages[slot]))
            await project.stop()
            assert old.returncode is not None and not project.active
            verify_db(project, slot + 1, n)
            pages[slot] = await start(manager, context, slot + 1, n)
            sample["restart"] = slot + 1
        samples.append(sample)
    return samples


async def run(root, rounds, interval):
    tick = perf_counter()
    async with async_playwright() as pw:
        manager = Workspace(Path(root))
        browser = await pw.chromium.launch(
            headless=True,
            channel=os.getenv("BROWSER_CHANNEL", "chrome"),
            args=["--disable-gpu"],
        )
        context = await browser.new_context()
        context.set_default_timeout(12000)
        try:
            samples = await exercise(manager, context, rounds, interval)
            children = [p.process for p in manager.projects.values() if p.active]
            assert len(children) == 4
        finally:
            await manager.shutdown()
            await browser.close()
        assert all(
            child is not None and child.returncode is not None for child in children
        )
        for i in range(1, 5):
            verify_db(manager.projects[f"orders-{i}"], i, rounds)
    report = {
        "sdk": nk.__version__,
        "python": platform.python_version(),
        "browser": browser.version,
        "seconds": round(perf_counter() - tick, 2),
        "orders": rounds * 4,
        "restarts": rounds // interval,
        "samples": samples,
    }
    target = (
        Path("dist/review") / f"workspace-{nk.__version__}-{rounds}x{interval}.json"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2) + "\n")
    print(target, report["orders"], "orders in", report["seconds"], "seconds")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=40)
    parser.add_argument("--restart-every", type=int, default=10)
    args = parser.parse_args()
    if not 1 <= args.restart_every <= args.rounds <= 500:
        parser.error("Expected 1 <= restart-every <= rounds <= 500")
    with tempfile.TemporaryDirectory() as root:
        asyncio.run(run(root, args.rounds, args.restart_every))
