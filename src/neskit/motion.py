"""Browser-local effects driven by Python values."""

import re

from nicegui.element import Element

from .core import State


class _Banner(Element, component="pixel_banner.js"):
    def __init__(self, label: str, accent: str):
        super().__init__()
        self._props.update(label=label, accent=accent)


class _Tally(Element, component="animated_metric.js"):
    def __init__(self, label: str, duration: int):
        super().__init__()
        self._props.update(label=label, duration=duration)

    def show(self, value: int) -> None:
        if type(value) is not int:
            raise ValueError("Animated metrics require an integer")
        # Send the exact value even when it exceeds JavaScript's safe range.
        self._props["amount"] = str(value)
        self.update()


def pixel_banner(label: str, accent: str = "#1745df") -> None:
    """Draw a responsive pixel cover with a pointer trail and tap wave."""
    if not isinstance(accent, str) or not re.fullmatch(r"#[a-fA-F0-9]{6}", accent):
        raise ValueError("Use #RRGGBB for the accent")
    _Banner(label, accent)


def animated_metric(label: str, value: State[int], *, duration: int = 480) -> None:
    """Animate integer changes locally, announcing only the final value."""
    if type(duration) is not int or not 100 <= duration <= 1500:
        raise ValueError("Use a duration of 100–1500 ms")
    value.subscribe(_Tally(label, duration).show)
