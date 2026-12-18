"""Small reactive controls. Browser and Python updates share the same bounds."""

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import date
from typing import Any, TypeVar

from nicegui import ui

from .core import State

T = TypeVar("T")


class _Control(State[T]):
    def __init__(self, value: T, valid: Callable[[T], bool]) -> None:
        if not valid(value):
            raise ValueError("Invalid initial control value")
        super().__init__(value)
        self.valid = valid

    def set(self, value: T) -> None:
        if not self.valid(value):
            raise ValueError("Invalid control value")
        super().set(value)

    def bind(self, element: Any) -> State[T]:
        def changed() -> None:
            if not self.valid(element.value):
                element.set_value(self.get())
            elif element.value != self.get():
                self.set(element.value)

        element.on_value_change(changed)
        self.subscribe(element.set_value)
        return self


def _label(label: str) -> str:
    if not isinstance(label, str) or not label.strip():
        raise ValueError("A visible label is required")
    return label


def text_input(
    label: str, value: str = "", *, max_length: int = 256, multiline: bool = False
) -> State[str]:
    if type(max_length) is not int or not 1 <= max_length <= 4096:
        raise ValueError("Expected 1–4096 characters")
    state = _Control(value, lambda v: isinstance(v, str) and len(v) <= max_length)
    factory = ui.textarea if multiline else ui.input
    return state.bind(
        factory(_label(label), value=value)
        .props(f"outlined maxlength={max_length}")
        .classes("w-full")
    )


def date_input(label: str, value: str = "") -> State[str]:
    """A local calendar date as YYYY-MM-DD, or an empty string when cleared."""

    def valid(raw: str) -> bool:
        if not isinstance(raw, str):
            return False
        if not raw:
            return True
        try:
            return date.fromisoformat(raw).isoformat() == raw
        except ValueError:
            return False

    state = _Control(value, valid)
    return state.bind(
        ui.input(_label(label), value=value)
        .props("outlined stack-label type=date")
        .classes("w-full")
    )


def checkbox(label: str, value: bool = False) -> State[bool]:
    state = _Control(value, lambda v: type(v) is bool)
    return state.bind(ui.checkbox(_label(label), value=value))


def switch(label: str, value: bool = False) -> State[bool]:
    state = _Control(value, lambda v: type(v) is bool)
    return state.bind(ui.switch(_label(label), value=value))


def select(
    label: str, options: Sequence[str], *, value: str | None = None
) -> State[str]:
    if isinstance(options, str) or not 1 <= len(options) <= 200:
        raise ValueError("Supply 1–200 options")
    names = [_label(item) for item in options]
    if len(set(names)) != len(names):
        raise ValueError("Options must be unique")
    state = _Control(names[0] if value is None else value, lambda v: v in names)
    return state.bind(
        ui.select(names, label=_label(label), value=state.get())
        .props("outlined")
        .classes("w-full")
    )


def slider(
    label: str, minimum: int, maximum: int, *, value: int | None = None, step: int = 1
) -> State[int]:
    if (
        any(type(n) is not int or abs(n) > 2**53 - 1 for n in (minimum, maximum, step))
        or minimum >= maximum
        or step <= 0
        or (maximum - minimum) % step
    ):
        raise ValueError("Use increasing integer bounds evenly divided by step")
    state = _Control(
        minimum if value is None else value,
        lambda v: (
            type(v) is int and minimum <= v <= maximum and not (v - minimum) % step
        ),
    )
    with ui.column().classes("w-full gap-1"):
        caption = ui.label(_label(label))
        track = ui.slider(
            min=minimum, max=maximum, step=step, value=state.get()
        ).classes("w-full")
        track.props(f'aria-labelledby="{caption.html_id}"')
        state.subscribe(lambda n: caption.set_text(f"{label}: {n}"))
        return state.bind(track)


def progress(label: str, percent: State[int]) -> None:
    with ui.column().classes("w-full gap-2"):
        caption = ui.label(_label(label))
        bar = ui.linear_progress(show_value=False, size="8px").props(
            f'rounded aria-labelledby="{caption.html_id}"'
        )

        def draw(n: int) -> None:
            if type(n) is not int or not 0 <= n <= 100:
                raise ValueError("Progress must be an integer from 0 to 100")
            caption.set_text(f"{label}: {n}%")
            bar.set_value(n / 100)

        percent.subscribe(draw)


def badge(value: str | State[str]) -> None:
    node = ui.label().classes(
        "ok-soft text-xs font-medium rounded-full px-3 py-1 break-words max-w-full"
    )
    if isinstance(value, State):
        value.subscribe(node.set_text)
    else:
        node.set_text(value)


@contextmanager
def expander(label: str, *, opened: bool = False) -> Iterator[None]:
    with ui.expansion(_label(label), value=opened).classes("w-full").props("dense"):
        with ui.column().classes("ok-flow w-full p-3"):
            yield
