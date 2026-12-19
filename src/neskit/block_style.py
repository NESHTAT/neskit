"""Bounded visual settings shared by Builder and exported Python."""

import re
from dataclasses import dataclass, fields, replace

from nicegui import ui

EFFECTS = {"none": "None", "fade": "Fade", "rise": "Rise", "zoom": "Zoom"}
DEVICE_KEYS = ("tablet_width", "tablet_position", "phone_width", "phone_position")
CARD_KEYS = ("card_gap", "card_padding", "tablet_columns", "phone_columns")
DESIGN_KEYS = (
    "position",
    "align",
    "weight",
    "radius",
    "border",
    "min_height",
    *DEVICE_KEYS,
    *CARD_KEYS,
)


@dataclass(frozen=True)
class BlockStyle:
    width: int = 100
    padding: int = 0
    size: int = 0
    color: str = ""
    background: str = ""
    motion: str = "none"
    duration: int = 320
    position: str = "left"
    align: str = "left"
    weight: int = 0
    radius: int = -1
    border: str = ""
    min_height: int = 0
    tablet_width: int = 0
    tablet_position: str = ""
    phone_width: int = 0
    phone_position: str = ""
    card_gap: int = -1
    card_padding: int = -1
    tablet_columns: int = 0
    phone_columns: int = 0

    def __post_init__(self) -> None:
        for width in (self.tablet_width, self.phone_width):
            if type(width) is not int or (width != 0 and not 25 <= width <= 100):
                raise ValueError("Use a whole number between 25 and 100")
        if any(
            p not in ("", "left", "center", "right")
            for p in (self.tablet_position, self.phone_position)
        ):
            raise ValueError("Choose left, center or right")
        if any(
            v not in ("left", "center", "right") for v in (self.position, self.align)
        ):
            raise ValueError("Choose left, center or right")
        if type(self.weight) is not int or self.weight not in (
            0,
            300,
            400,
            500,
            600,
            700,
        ):
            raise ValueError("Choose a supported font weight")
        if not isinstance(self.motion, str) or self.motion not in EFFECTS:
            raise ValueError("Choose a supported entrance effect")
        if self.motion == "none" and self.duration != 320:
            raise ValueError("Choose an effect before setting duration")
        for value, low, high in (
            (self.duration, 100, 1500),
            (self.width, 25, 100),
            (self.padding, 0, 48),
            (self.size, 0, 64),
            (self.radius, -1, 48),
            (self.min_height, 0, 1200),
            (self.card_gap, -1, 48),
            (self.card_padding, -1, 48),
            (self.tablet_columns, 0, 3),
            (self.phone_columns, 0, 3),
        ):
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"Use a whole number between {low} and {high}")
        if 0 < self.size < 12:
            raise ValueError("Text must be at least 12 px")
        for color in (self.color, self.background, self.border):
            if not isinstance(color, str) or (
                color and not re.fullmatch(r"#[a-fA-F0-9]{6}", color)
            ):
                raise ValueError("Use #RRGGBB or leave the color empty")

    def layout(self, device: str) -> tuple[int, str]:
        if device == "phone":
            return self.phone_width or self.width, self.phone_position or self.position
        if device == "tablet":
            return (
                self.tablet_width or self.width,
                self.tablet_position or self.position,
            )
        return self.width, self.position

    def resized(self, device: str, width: int, position: str) -> "BlockStyle":
        if not 25 <= width <= 100:
            raise ValueError("Use a whole number between 25 and 100")
        if device == "desktop":
            return replace(self, width=width, position=position)
        if device == "phone":
            return replace(self, phone_width=width, phone_position=position)
        if device == "tablet":
            return replace(self, tablet_width=width, tablet_position=position)
        raise ValueError("Unknown device")

    def source(self) -> str:
        # Preserve generated Python byte-for-byte for existing styled projects.
        args = [
            f"{f.name}={getattr(self, f.name)!r}"
            for f in fields(self)
            if (f.name in ("motion", "duration") and self.motion != "none")
            or f.name in ("width", "padding", "size", "color", "background")
            or getattr(self, f.name) != f.default
        ]
        return "BlockStyle(" + ", ".join(args) + ")"

    def frame(self) -> ui.column:
        box = ui.column().classes("ok-flow nk-block min-w-0")
        self.decorate(box)
        return box

    def decorate(self, box: ui.column, device: str = "") -> None:
        width, position = self.layout(device)
        styles = [f"width:{width}%", f"padding:{self.padding}px"]
        if self.card_gap >= 0:
            styles.append(f"--nk-card-gap:{self.card_gap}px")
        if self.card_padding >= 0:
            styles.append(f"--nk-card-padding:{self.card_padding}px")
        for mode, columns in (
            ("tablet", self.tablet_columns),
            ("phone", self.phone_columns),
        ):
            if columns and (not device or device == mode):
                key = "preview" if device else mode
                styles.append(f"--nk-{key}-cols:{columns}")
        if not device and any(getattr(self, k) for k in DEVICE_KEYS):
            for mode in ("tablet", "phone"):
                w, p = self.layout(mode)
                styles.extend(
                    [
                        f"--nk-{mode}-width:{w}%",
                        f"--nk-{mode}-left:{'0' if p == 'left' else 'auto'}",
                        f"--nk-{mode}-right:{'auto' if p == 'center' else '0'}",
                    ]
                )
        if self.min_height:
            styles.append(f"min-height:{self.min_height}px")
        if position != "left":
            styles.append("margin-left:auto")
        if position == "center":
            styles.append("margin-right:auto")
        if self.align != "left":
            styles.append(f"--nk-align:{self.align}")
        if self.weight:
            styles.append(f"--nk-weight:{self.weight}")
        if self.motion != "none":
            styles.extend(
                [
                    f"--nk-enter:nk-enter-{self.motion}",
                    f"--nk-duration:{self.duration}ms",
                ]
            )
        if self.size:
            styles.append(f"--nk-type:{self.size}px")
        if self.color:
            styles.extend([f"color:{self.color}", f"--ok-ink:{self.color}"])
        if self.background:
            styles.append(f"background-color:{self.background}")
        if self.border:
            styles.append(f"border:1px solid {self.border}")
        if self.radius >= 0:
            styles.append(f"border-radius:{self.radius}px")
        elif self.background or self.border:
            styles.append("border-radius:min(12px,var(--ok-radius))")
        box.style(replace=";".join(styles))
