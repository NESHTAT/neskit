from collections.abc import Iterator
from contextlib import contextmanager

from nicegui import ui


@contextmanager
def row() -> Iterator[None]:
    with ui.row().classes("ok-flow w-full items-center"):
        yield


@contextmanager
def column() -> Iterator[None]:
    with ui.column().classes("ok-flow w-full min-w-0"):
        yield


@contextmanager
def grid(columns: int = 2) -> Iterator[None]:
    if type(columns) is not int or not 1 <= columns <= 6:
        raise ValueError("Expected 1–6 columns")
    with (
        ui.element("div")
        .classes("ok-grid ok-flow w-full")
        .style(f"--ok-cols:{columns}")
    ):
        yield


@contextmanager
def card(label: str = "", *, responsive: bool = False) -> Iterator[None]:
    """Optionally stack a direct child grid when the card itself is narrow."""
    with (
        ui.card()
        .props("flat bordered")
        .classes("ok-card ok-flow w-full min-w-0") as box
    ):
        if responsive:
            box.classes("nk-responsive-card")
        if label:
            ui.label(label).props('role="heading" aria-level="2"').classes(
                "text-lg font-semibold"
            )
        yield


@contextmanager
def sidebar(label: str = "Menu") -> Iterator[None]:
    with ui.context.client:
        drawer = ui.left_drawer(bordered=True).classes("ok-side")
    ui.button(label, icon="menu", on_click=drawer.toggle).props("flat no-caps")
    with drawer:
        yield


class Tabs:
    def __init__(self, names: tuple[str, ...]) -> None:
        self._names = names
        self._used: set[str] = set()

    @contextmanager
    def panel(self, name: str) -> Iterator[None]:
        if name not in self._names or name in self._used:
            raise ValueError("Unknown or duplicate panel")
        self._used.add(name)
        with ui.tab_panel(name).classes("ok-flow px-0"):
            yield


@contextmanager
def tabs(*names: str) -> Iterator[Tabs]:
    if not names or len(set(names)) != len(names) or any(not n.strip() for n in names):
        raise ValueError("Provide unique tab names")
    with ui.tabs().classes("w-full").props("align=left no-caps") as bar:
        for name in names:
            ui.tab(name)
    panels = Tabs(names)
    with ui.tab_panels(bar, value=names[0], animated=False).classes(
        "w-full bg-transparent"
    ):
        yield panels
    if panels._used != set(names):
        raise ValueError("Each tab needs a panel")


class Modal:
    def __init__(self, dialog: ui.dialog) -> None:
        self._dialog = dialog

    def open(self) -> None:
        self._dialog.open()

    def close(self) -> None:
        self._dialog.close()


@contextmanager
def modal(label: str) -> Iterator[Modal]:
    with ui.dialog() as dialog, ui.card().classes("ok-card ok-flow"):
        ui.label(label).props('role="heading" aria-level="2"').classes(
            "text-xl font-semibold"
        )
        yield Modal(dialog)
        ui.button("Close", on_click=dialog.close).props("no-caps")
