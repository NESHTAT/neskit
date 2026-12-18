import asyncio
from collections.abc import Awaitable, Callable

from nicegui import ui

from .core import State

Progress = Callable[[float], None]
Work = Callable[[Progress], Awaitable[str]]


def task(label: str, work: Work, *, invalidate_on: tuple[State, ...] = ()) -> None:
    active: asyncio.Future[str] | None = None
    generation = 0
    status = ui.label("Idle").props('role="status"')
    bar = ui.linear_progress(value=0, show_value=False).classes("w-full")

    def cancel(*, reset: bool = False) -> None:
        nonlocal generation
        generation += 1
        if active is not None:
            active.cancel()
        status.set_text("Idle" if reset else "Cancelled")
        bar.set_value(0)

    async def start() -> None:
        nonlocal active, generation
        if active is not None:
            return
        generation += 1
        current = generation

        def progress(fraction: float) -> None:
            if not 0 <= fraction <= 1:
                raise ValueError("Progress must be between zero and one")
            if current == generation:
                bar.set_value(fraction)
                status.set_text(f"Running · {fraction:.0%}")

        progress(0)
        run.disable()
        stop.enable()
        try:
            active = asyncio.ensure_future(work(progress))
            result = await active
            if current == generation:
                bar.set_value(1)
                status.set_text(result)
        except asyncio.CancelledError:
            if current == generation:
                status.set_text("Cancelled")
        except Exception:
            if current == generation:
                status.set_text("Task failed")
        finally:
            generation += 1
            active = None
            run.enable()
            stop.disable()

    with ui.row():
        run = ui.button(label, on_click=start).props("no-caps")
        stop = ui.button("Cancel", on_click=lambda: cancel()).props("outline no-caps")
        stop.disable()
    for cell in invalidate_on:
        cell.subscribe(lambda _: cancel(reset=True), immediate=False)

    def dispose() -> None:
        nonlocal generation
        generation += 1
        if active is not None:
            active.cancel()

    ui.context.client.on_delete(dispose)
