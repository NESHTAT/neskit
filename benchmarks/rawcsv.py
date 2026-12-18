"""Run with PYTHONPATH=examples. Direct NiceGUI control."""

import asyncio
import csv
import io
import os

from delivery import FIELDS, REDUCERS, REGIONS, aggregate, select, summarize, validate
from nicegui import ui


@ui.page("/")
def home():
    ui.label("Delivery times")
    ui.label("Upload a CSV with region, day and minutes. Local demo · no AI requests.")
    records = []
    rows = []
    points = {}
    offset = 0
    active = None

    def show(start):
        nonlocal offset
        offset = start
        grid.rows = rows[start : start + 3]
        grid.update()
        previous.set_enabled(start > 0)
        following.set_enabled(start + 3 < len(rows))
        page.set_text(
            f"{start + 1 if rows else 0}–{min(start + 3, len(rows))} of {len(rows)}"
        )

    def cancel(status="Cancelled"):
        if active:
            active.cancel()
        result.set_text(status)
        bar.set_value(0)

    def refresh():
        nonlocal rows, points
        cancel("Idle")
        rows = select(records, region.value)
        points = aggregate(rows, method.value)
        plot.options["xAxis"]["data"] = list(points)
        plot.options["series"][0]["data"] = list(points.values())
        plot.update()
        show(0)

    async def accept(e):
        nonlocal records
        try:
            if e.file.size() > 512000:
                raise ValueError()
            reader = csv.DictReader(
                io.StringIO(await e.file.text("utf-8-sig")), strict=True
            )
            records = validate(list(reader))
        except (ValueError, csv.Error, KeyError):
            info.set_text("Invalid CSV")
        else:
            info.set_text(f"Loaded {len(records)} rows")
            refresh()
        finally:
            upload.reset()

    def progress(value):
        bar.set_value(value)
        result.set_text(f"Running · {value:.0%}")

    async def start():
        nonlocal active
        if active:
            return
        run.disable()
        stop.enable()
        progress(0)
        active = asyncio.create_task(summarize(points, progress))
        try:
            result.set_text(await active)
        except asyncio.CancelledError:
            pass
        except Exception:
            result.set_text("Task failed")
        finally:
            active = None
            run.enable()
            stop.disable()

    upload = ui.upload(
        label="Upload CSV", auto_upload=True, max_file_size=512000, on_upload=accept
    )
    info = ui.label("Waiting for CSV")
    region = ui.toggle(REGIONS, value="All", on_change=refresh).props("no-caps")
    method = ui.toggle(list(REDUCERS), value="Sum", on_change=refresh).props("no-caps")
    plot = ui.echart(
        {
            "animation": False,
            "xAxis": {"type": "category", "data": []},
            "yAxis": {},
            "series": [
                {"type": "bar", "data": [], "label": {"show": True, "position": "top"}}
            ],
        },
        renderer="svg",
    )
    result = ui.label("Idle")
    bar = ui.linear_progress(value=0, show_value=False)
    run = ui.button("Summarize", on_click=start).props("no-caps")
    stop = ui.button("Cancel", on_click=lambda: cancel()).props("no-caps")
    stop.disable()
    grid = ui.table(
        rows=[], columns=[{"name": k, "field": k, "label": k} for k in FIELDS]
    )
    previous = ui.button("Previous", on_click=lambda: show(offset - 3)).props("no-caps")
    page = ui.label()
    following = ui.button("Next", on_click=lambda: show(offset + 3)).props("no-caps")
    show(0)
    ui.context.client.on_delete(lambda: active.cancel() if active else None)


ui.run(
    host="127.0.0.1",
    port=int(os.getenv("NESKIT_PORT", "8080")),
    show=False,
    reload=False,
)
