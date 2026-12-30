"""Page-local visual editor. Drafts contain data, never Python expressions."""

import json
import re
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import asdict, dataclass, field, replace
from datetime import date
from importlib.resources import files
from typing import TYPE_CHECKING
from uuid import uuid4

from nicegui import events, ui

import neskit as nk

from .api_table import ApiSource, ApiTable
from .block_style import CARD_KEYS, DESIGN_KEYS, DEVICE_KEYS, BlockStyle
from .conditions import CONDITION_INPUTS, COUNTERS, SOURCES, STRINGS, Rule, rule_editor
from .conditions import LIMIT as RULE_LIMIT
from .core import _ARITHMETIC, _SLOT, _check_slots
from .dataset import Dataset, Report, Sum, aggregate
from .formats import DataIssue, check_columns
from .forms import FormSpec
from .i18n import t
from .records_table import (
    ParentSpec,
    RecordsTable,
    check_sum,
    fields,
    form_value,
    schema_editor,
)
from .studio import PRESETS, theme_dialog

if TYPE_CHECKING:
    from .components import Library
    from .revisions import History, Revision
    from .theme_library import ThemeLibrary

LIMIT = 24
VERSION = 37
FORMAT = f"neskit/{VERSION}"
FORM_COLUMN_TYPES = {
    "select": "text",
    "date": "date",
    "checkbox": "boolean",
    "switch": "boolean",
    "textarea": "text",
}
TABLES = ("table", "sqlite", "api")
PAGE_LIMIT = 8
TEXT_FIELDS = ("text_input", "select", "date_input", *SOURCES)
CHANGE_FIELDS = (*TEXT_FIELDS, "checkbox", "switch")
ACTIONS = {"add": "Add", "subtract": "Subtract", "set": "Set value", "reset": "Reset"}
VISIBILITY = {"show": "Show block", "hide": "Hide block", "toggle": "Toggle visibility"}
VISUAL_ACTIONS = {*VISIBILITY, "toggle:hidden", "show:hidden"}
# SDK name: display name, sample label, initial setting, setting label
TOOLS = {
    "title": ("Heading", "Project brief", "", ""),
    "container": ("Container", "Section", "2", "Inner columns"),
    "pixel_banner": ("Pixel banner", "Studio report", "#1745df", "Accent (#RRGGBB)"),
    "animated_metric": ("Animated metric", "Orders", "40", "Initial count (0–9999)"),
    "text": ("Text", "Set a target for this release.", "", ""),
    "badge": ("Badge", "In review", "", ""),
    "text_input": ("Text input", "Owner", "", "Initial text"),
    "form": ("Form", "Registration", "", ""),
    "date_input": ("Date", "Due date", "", "Initial date (YYYY-MM-DD)"),
    "select": (
        "Dropdown",
        "Priority",
        "Low, Normal, High",
        "Options, separated by commas",
    ),
    "checkbox": ("Checkbox", "Ready for review", "Off", "Initial state"),
    "switch": ("Switch", "Notifications", "On", "Initial state"),
    "slider": ("Slider", "Capacity", "50", "Initial value (0–100)"),
    "formula": ("Formula", "Result", "+", "Operation"),
    "progress": ("Progress", "Completion", "60", "Initial value (0–100)"),
    "counter": ("Counter", "Reviews", "0", "Initial count (0–9999)"),
    "action": ("Action button", "Add 10", "add:10", "Amount"),
    "api": (
        "API table",
        "Regional sales",
        "Region, Units",
        "JSON columns, separated by commas",
    ),
    "sqlite": (
        "SQLite table",
        "Orders",
        "Customer:text,Region:text,Units:integer",
        "Fields",
    ),
    "table": (
        "Data table",
        "Sales",
        "Region, Units",
        "CSV / JSON columns, separated by commas",
    ),
    "chart": (
        "Bar chart",
        "Tasks by month",
        "Jan:12, Feb:19, Mar:16",
        "Points (name:number, …)",
    ),
}


def _compact_slots(text: str, refs: list[str]) -> tuple[str, tuple[str, ...]]:
    """Drop deleted placeholders without changing the meaning of remaining slots."""
    if not refs:
        return text, ()
    used = set(_SLOT.findall(text))
    mapping = {str(j): uid for j, uid in enumerate(refs, 1) if str(j) in used}
    if used != mapping.keys():
        raise ValueError("Choose each field via Insert value.")
    numbers = {key: "{" + str(n) + "}" for n, key in enumerate(mapping, 1)}
    return _SLOT.sub(lambda m: numbers[m[1]], text), tuple(mapping.values())


@dataclass(frozen=True)
class Step:
    target: str
    value: str

    def __post_init__(self) -> None:
        if (
            not isinstance(self.target, str)
            or not self.target
            or not isinstance(self.value, str)
            or (
                self.value not in VISIBILITY
                and self.value != "reset"
                and not re.fullmatch(
                    r"(add|subtract|set):(0|[1-9][0-9]{0,3})", self.value
                )
            )
        ):
            raise ValueError("Invalid action step.")


@dataclass
class _ActionRow:
    panel: ui.column
    title: ui.label
    up: ui.button
    down: ui.button
    duplicate: ui.button
    op: ui.select
    target: ui.select
    number: ui.input


def _step_editor(
    blocks: tuple["Block", ...],
    options: dict[str, str],
    visual: dict[int, str],
    numeric: dict[int, str],
    existing: "Block | None",
    primary: tuple[ui.select, ui.select, ui.input] | None,
) -> Callable[[], tuple[tuple[Step, ...], str]]:
    choices = {k: v for k, v in options.items() if k != "page"}
    rows: list[_ActionRow] = []
    with ui.column().classes("event-flow w-full gap-1"):
        ui.label(
            t("Click sequence", "Порядок действий при нажатии")
            if primary
            else t("Else", "Иначе")
        ).classes("text-weight-medium")
        summary = (
            ui.label().classes("w-full whitespace-pre-line").props('aria-live="polite"')
        )
    panel = ui.column().classes("w-full gap-2")

    def describe(op: ui.select, target: ui.select, number: ui.input) -> str:
        amount = (
            f" {number.value.strip() or '…'}"
            if op.value in ("set", "add", "subtract")
            else ""
        )
        return f"{options[op.value]}{amount} · {visual.get(target.value, '')}"

    def refresh() -> None:
        lines = [f"1. {describe(*primary)}"] if primary else []
        for index, item in enumerate(rows):
            i = index + (2 if primary else 1)
            item.title.set_text(f"{t('Step', 'Шаг')} {i}")
            item.up.set_enabled(index > 0)
            item.down.set_enabled(index + 1 < len(rows))
            item.duplicate.set_enabled(len(rows) < 4)
            lines.append(f"{i}. {describe(item.op, item.target, item.number)}")
        if notice.value.strip():
            lines.append(f"{t('Message', 'Сообщение')}: {notice.value.strip()}")
        summary.set_text("\n".join(lines) or t("Do nothing", "Ничего не делать"))
        add.set_enabled(len(rows) < 4 and bool(choices))

    def append(mode: str, initial: int | None, amount: str, position: int) -> None:
        if len(rows) >= 4 or not choices:
            return

        def move(delta: int) -> None:
            index = rows.index(item)
            if 0 <= index + delta < len(rows):
                rows.insert(index + delta, rows.pop(index))
                row.move(panel, index + delta)
                refresh()

        def remove() -> None:
            if item not in rows:
                return
            rows.remove(item)
            # The clicked button belongs to the row being removed. Keep the
            # locale lookup in refresh bound to the surviving parent panel.
            with panel:
                row.delete()
                refresh()

        def copy_step() -> None:
            append(op.value, target.value, number.value, rows.index(item) + 1)

        def control(icon: str, label: str, handler: Callable[[], None]) -> ui.button:
            return (
                ui.button(icon=icon, on_click=handler)
                .props(f'flat round dense aria-label="{label}"')
                .tooltip(label)
            )

        with (
            panel,
            ui.column().classes("event-step w-full gap-2 border rounded-lg p-3") as row,
        ):
            with ui.row().classes("w-full items-center gap-1"):
                title = ui.label().classes("grow text-weight-medium")
                up = control(
                    "keyboard_arrow_up", t("Move step up", "Шаг выше"), lambda: move(-1)
                )
                down = control(
                    "keyboard_arrow_down",
                    t("Move step down", "Шаг ниже"),
                    lambda: move(1),
                )
                duplicate = control(
                    "content_copy", t("Duplicate step", "Дублировать шаг"), copy_step
                )
                control("delete_outline", t("Remove step", "Удалить шаг"), remove)
            op = (
                ui.select(
                    choices, label=t("Next action", "Следующее действие"), value=mode
                )
                .props("outlined dense")
                .classes("w-full")
            )
            available = visual if mode in VISIBILITY else numeric
            target = (
                ui.select(
                    available,
                    label=t("Step target", "Блок для действия"),
                    value=initial or next(iter(available)),
                )
                .props("outlined dense")
                .classes("w-full")
            )
            number = (
                ui.input(t("Step amount", "Значение шага"), value=amount)
                .props("outlined dense maxlength=4 inputmode=numeric")
                .classes("w-full")
            )

            def configure() -> None:
                available = visual if op.value in VISIBILITY else numeric
                target.set_options(
                    available,
                    value=target.value
                    if target.value in available
                    else next(iter(available)),
                )
                number.set_visibility(op.value in ("set", "add", "subtract"))

            op.on_value_change(configure)
            configure()
            item = _ActionRow(row, title, up, down, duplicate, op, target, number)
            rows.insert(position, item)
            row.move(panel, position)
            for widget in (op, target, number):
                widget.on_value_change(refresh)
            refresh()

    add = ui.button(
        t("Add step", "Добавить шаг")
        if primary
        else t("Add else step", "Добавить шаг иначе"),
        icon="add",
        on_click=lambda: append(next(iter(choices)), None, "1", len(rows)),
    ).props("flat no-caps")
    notice = (
        ui.input(
            t("Message after actions", "Сообщение после действий")
            if primary
            else t("Else message", "Сообщение иначе"),
            value=(existing.message if primary else existing.else_message)
            if existing
            else "",
        )
        .props("outlined maxlength=160")
        .classes("w-full")
    )
    for widget in (*(primary or ()), notice):
        widget.on_value_change(refresh)
    if existing:
        positions = {b.uid: i for i, b in enumerate(blocks, 1)}
        for step in existing.steps if primary else existing.else_steps:
            mode, _, amount = step.value.partition(":")
            append(mode, positions[step.target], amount or "1", len(rows))
    refresh()

    def read() -> tuple[tuple[Step, ...], str]:
        result = []
        for item in rows:
            value = item.op.value
            if value in ("add", "subtract", "set"):
                value += ":" + item.number.value.strip()
            result.append(Step(blocks[item.target.value - 1].uid, value))
        return tuple(result), notice.value.strip()

    return read


@dataclass(frozen=True)
class Block:
    kind: str
    label: str
    value: str = ""
    source: int = 0
    binding: Sum | None = None
    uid: str = field(default_factory=lambda: uuid4().hex)
    report: Report | None = None
    style: BlockStyle = BlockStyle()
    api: ApiSource = ApiSource()
    linked_uid: str = ""
    parent_uid: str = ""
    stock: str = ""
    catalog_uid: str = ""
    price: str = ""
    cost: str = ""
    container_uid: str = ""
    when: str = ""
    text_refs: tuple[str, ...] = ()
    steps: tuple[Step, ...] = ()
    message: str = ""
    guard: str = ""
    else_steps: tuple[Step, ...] = ()
    else_message: str = ""
    rules: tuple[Rule, ...] = ()
    change_uid: str = ""
    parent_display: str = ""
    form_spec: FormSpec | None = None
    form_columns: tuple[str, ...] = ()

    @property
    def form_target(self) -> bool:
        return self.kind == "sqlite" and not (
            self.parent_uid or self.stock or self.catalog_uid
        )

    def form_keys(self) -> tuple[str, ...]:
        assert self.form_spec
        return self.form_columns or tuple(
            f"field_{i}" for i in range(1, len(self.form_spec.fields) + 1)
        )

    @property
    def checks(self) -> tuple[Rule, ...]:
        if self.rules or not self.guard:
            return self.rules
        return (Rule(self.guard_uid, self.guard.partition(":")[0]),)

    @property
    def guard_refs(self) -> set[str]:
        return {uid for r in self.checks for uid in (r.field, r.other) if uid}

    @property
    def guard_uid(self) -> str:
        return self.guard.partition(":")[2]

    @property
    def condition_uid(self) -> str:
        return self.when.partition(":")[2]

    def catalog_spec(
        self, links: dict[str, tuple["Page", "Block"]]
    ) -> tuple[str, str, str, str] | None:
        if not self.catalog_uid:
            return None
        product = links[self.catalog_uid][1]
        return product.uid, product.value, product.label, product.stock

    def parent_spec(
        self, links: dict[str, tuple["Page", "Block"]]
    ) -> ParentSpec | None:
        if not self.parent_uid:
            return None
        parent = links[self.parent_uid][1]
        if self.parent_display:
            return (
                parent.uid,
                parent.value,
                parent.label,
                parent.stock,
                self.parent_display,
            )
        if parent.stock:
            return parent.uid, parent.value, parent.label, parent.stock
        return parent.uid, parent.value, parent.label

    def __post_init__(self) -> None:
        if not isinstance(self.kind, str) or self.kind not in TOOLS:
            raise ValueError("Unknown component")
        if (self.kind == "form" and not isinstance(self.form_spec, FormSpec)) or (
            self.kind != "form" and self.form_spec is not None
        ):
            raise ValueError("Invalid form configuration")
        if not isinstance(self.when, str) or (
            self.when and not re.fullmatch(r"(on|off):[a-zA-Z0-9_-]{1,40}", self.when)
        ):
            raise ValueError("Invalid visibility condition.")
        if not isinstance(self.container_uid, str) or (
            self.kind == "container"
            and (self.container_uid or self.value not in ("1", "2", "3"))
        ):
            raise ValueError("Use a top-level container with 1–3 columns.")
        if not isinstance(self.style, BlockStyle):
            raise ValueError("Invalid block style")
        if not isinstance(self.api, ApiSource) or (
            self.kind != "api" and self.api != ApiSource()
        ):
            raise ValueError("Choose an API table for this connection")
        if self.report is not None and (
            self.kind != "table" or not isinstance(self.report, Report)
        ):
            raise ValueError("Reports require a table")
        if not isinstance(self.uid, str) or not re.fullmatch(
            r"[a-zA-Z0-9_-]{1,40}", self.uid
        ):
            raise ValueError("Invalid block ID")
        if not isinstance(self.parent_uid, str) or (
            self.parent_uid
            and (
                self.kind != "sqlite"
                or not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", self.parent_uid)
            )
        ):
            raise ValueError("Invalid parent table")
        if not isinstance(self.parent_display, str) or (
            self.parent_display and not self.parent_uid
        ):
            raise ValueError("Choose a valid parent display field.")
        if not isinstance(self.linked_uid, str) or (
            self.linked_uid
            and (
                self.source
                or self.kind != "chart"
                or not self.binding
                or not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", self.linked_uid)
            )
        ):
            raise ValueError("Invalid linked SQLite chart")
        if self.binding is not None and (
            not (self.source or self.linked_uid) or not isinstance(self.binding, Sum)
        ):
            raise ValueError("Choose a table")
        if (
            type(self.source) is not int
            or self.source < 0
            or (self.source and self.kind not in ("chart", "action", "form"))
        ):
            raise ValueError("Invalid source")
        if (
            not isinstance(self.form_columns, tuple)
            or any(not isinstance(c, str) or not c for c in self.form_columns)
            or bool(self.form_columns) != (self.kind == "form" and bool(self.source))
            or (
                self.form_columns
                and (
                    not self.form_spec
                    or len(self.form_columns) != len(self.form_spec.fields)
                )
            )
            or (self.kind == "form" and self.binding)
        ):
            raise ValueError("Map each table column exactly once.")
        for text, limit in (
            (self.label, 160),
            (self.value, 360 if self.kind == "sqlite" else 160),
        ):
            if (
                not isinstance(text, str)
                or len(text) > limit
                or not (text or " ").isprintable()
            ):
                raise ValueError(f"Use up to {limit} printable characters per field")
        if not self.label.strip():
            raise ValueError("Enter a label")
        if not isinstance(self.text_refs, tuple) or (
            self.text_refs
            and (
                self.kind not in ("text", "formula")
                or len(self.text_refs) >= LIMIT
                or not all(isinstance(uid, str) and uid for uid in self.text_refs)
                or (
                    self.kind == "text"
                    and len(set(self.text_refs)) != len(self.text_refs)
                )
            )
        ):
            raise ValueError("Invalid text fields.")
        if self.kind == "formula":
            if len(self.text_refs) != 2 or self.value not in _ARITHMETIC:
                raise ValueError("Choose two numeric fields.")
        elif self.text_refs:
            _check_slots(self.label, len(self.text_refs))
        if (
            not isinstance(self.change_uid, str)
            or not isinstance(self.guard, str)
            or not isinstance(self.rules, tuple)
            or len(self.rules) > RULE_LIMIT
            or not all(isinstance(r, Rule) for r in self.rules)
            or (self.rules and self.guard not in ("all", "any"))
            or (
                self.guard
                and not self.rules
                and not re.fullmatch(r"(on|off):[a-zA-Z0-9_-]{1,40}", self.guard)
            )
            or ((self.else_steps or self.else_message) and not self.guard)
            or any(
                not isinstance(steps, tuple)
                or len(steps) > 4
                or not all(isinstance(s, Step) for s in steps)
                for steps in (self.steps, self.else_steps)
            )
            or any(
                not isinstance(msg, str) or len(msg) > 160 or not msg.isprintable()
                for msg in (self.message, self.else_message)
            )
            or (
                (self.steps or self.message or self.guard or self.change_uid)
                and (self.kind != "action" or self.destination)
            )
        ):
            raise ValueError("Invalid action step.")
        if self.kind == "action":
            if self.binding or bool(self.source) == bool(self.destination):
                raise ValueError("Choose an action target.")
            if self.destination:
                if not re.fullmatch(r"/(?:[a-z][a-z0-9-]{0,39})?", self.destination):
                    raise ValueError("Choose a project page.")
            elif (
                self.value not in VISUAL_ACTIONS
                and self.value != "reset"
                and not re.fullmatch(
                    r"(add|subtract|set):(0|[1-9][0-9]{0,3})", self.value
                )
            ):
                raise ValueError("Use a whole amount from 0 to 9999")
        if not TOOLS[self.kind][3] and self.value:
            raise ValueError("Unexpected setting")
        if self.kind == "pixel_banner" and not re.fullmatch(
            r"#[a-fA-F0-9]{6}", self.value
        ):
            raise ValueError("Use #RRGGBB for the accent")
        if self.kind in SOURCES:
            maximum = 9999 if self.kind in COUNTERS else 100
            if not self.value.isdecimal() or int(self.value) > maximum:
                raise ValueError(f"Enter a whole number from 0 to {maximum}")
        if self.kind in ("switch", "checkbox") and self.value not in ("On", "Off"):
            raise ValueError("Choose On or Off")
        if self.kind == "date_input" and self.value:
            if date.fromisoformat(self.value).isoformat() != self.value:
                raise ValueError("Use YYYY-MM-DD")
        if self.kind == "select":
            items = self.options()
            if not all(items) or len(set(items)) != len(items):
                raise ValueError("Enter distinct, non-empty options")
        if self.kind == "chart" and not self.binding:
            self.points()
        if not isinstance(self.cost, str) or (self.cost and not self.price):
            raise ValueError(
                "Choose a separate decimal unit cost field and a product label."
            )
        if not isinstance(self.price, str) or (self.price and not self.catalog_uid):
            raise ValueError("Select a stock table.")
        if not isinstance(self.catalog_uid, str) or (
            self.catalog_uid
            and (
                not self.parent_uid
                or self.catalog_uid == self.parent_uid
                or not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", self.catalog_uid)
            )
        ):
            raise ValueError("Choose separate customer and stock tables.")
        if not isinstance(self.stock, str) or (
            self.stock and (self.kind != "sqlite" or self.parent_uid)
        ):
            raise ValueError("Stock tracking requires an independent SQLite table.")
        if self.stock:
            RecordsTable(self.uid, self.value, stock=self.stock)
        if self.kind == "sqlite":
            fields(self.value)
        if self.kind in ("table", "api"):
            check_columns(self.options())
            if self.report:
                self.report.check(self.options())

    def points(self) -> dict[str, float]:
        result: dict[str, float] = {}
        for pair in self.options():
            name, _, raw = pair.partition(":")
            name = name.strip()
            try:
                number = float(raw)
            except ValueError:
                raise ValueError("Use name:number pairs, e.g. Jan:12, Feb:19") from None
            if not 1 <= len(name) <= 32 or name in result or not abs(number) <= 1e12:
                raise ValueError(
                    "Use unique names (1–32 characters) and numbers within ±10¹²"
                )
            result[name] = number
        return result

    @property
    def destination(self) -> str:
        if self.kind == "action" and self.value.startswith("page:"):
            return self.value[5:]
        return ""

    def action(self) -> tuple[str, int]:
        operation, _, amount = self.value.partition(":")
        return operation, int(amount) if amount.isdecimal() else 0

    def sequence(
        self, positions: dict[str, int], *, otherwise: bool = False
    ) -> list["Block"]:
        actions = [] if otherwise else [self]
        for step in self.else_steps if otherwise else self.steps:
            actions.append(
                Block("action", self.label, step.value, source=positions[step.target])
            )
        return actions

    def change(self, target: nk.State[int], target_kind: str) -> None:
        operation, amount = self.action()
        if operation == "reset":
            target.reset()
        elif operation == "set":
            target.set(amount)
        elif operation == "subtract":
            target.update(lambda n: max(0, n - amount))
        elif target_kind in COUNTERS:
            target.update(lambda n: n + amount)
        else:
            target.update(lambda n: min(100, n + amount))

    def statement(self, target_kind: str) -> str:
        operation, amount = self.action()
        if self.destination:
            return f"app.navigate({self.destination!r})"
        if operation in VISIBILITY:
            target = f"block_{self.source}"
            visible = (
                f"not {target}.visible"
                if operation == "toggle"
                else str(operation == "show")
            )
            return f"{target}.set_visibility({visible})"
        add = f"n + {amount}" if target_kind in COUNTERS else f"min(100, n + {amount})"
        call = {
            "add": f"update(lambda n: {add})",
            "subtract": f"update(lambda n: max(0, n - {amount}))",
            "set": f"set({amount})",
            "reset": "reset()",
        }[operation]
        return f"value_{self.source}.{call}"

    def options(self) -> list[str]:
        if self.kind == "sqlite":
            return list(fields(self.value))
        return [s.strip() for s in self.value.split(",")]

    def arguments(self) -> tuple:
        if self.kind == "select":
            return (self.label, self.options())
        if self.kind in ("switch", "checkbox"):
            return (self.label, self.value == "On")
        if self.kind in ("date_input", "text_input", "pixel_banner"):
            return (self.label, self.value)
        return (self.label,)

    def render(
        self,
        index: int,
        controls: dict[int, nk.State[int]],
        charts: dict[int, nk.State[dict[str, float]]],
        tables: dict[int, Dataset],
        target_kind: str = "",
    ) -> None:
        if self.kind == "action":

            def click() -> None:
                self.change(controls[self.source], target_kind)

            nk.button(self.label, click)
        elif self.kind == "chart":
            if self.binding:
                tables[self.source].chart(self.binding, title=self.label)
                return
            nk.text(self.label)
            charts[index] = nk.State(self.points())
            nk.chart(charts[index])
        elif self.form_spec:
            spec = self.form_spec
            nk.title(self.label)

            async def submit(values: dict[str, str]) -> None:
                if self.source:
                    target = tables[self.source]
                    assert isinstance(target, RecordsTable)
                    await target.submit_form(values)
                ui.notify(spec.success)

            nk.form(
                dict(zip(self.form_keys(), spec.fields, strict=True)),
                submit,
                label=spec.button,
                clear_on_success=bool(self.source),
            )
        elif self.kind in TABLES:
            tables[index].table(title=self.label)
        elif self.kind in COUNTERS:
            count = nk.State(int(self.value))
            controls[index] = count
            display = nk.metric if self.kind == "counter" else nk.animated_metric
            display(self.label, count)
            nk.button(
                t("Increment", "Увеличить"), lambda: count.update(lambda n: n + 1)
            )
        elif self.kind in ("slider", "progress"):
            level = nk.slider(self.label, 0, 100, value=int(self.value))
            controls[index] = level
            if self.kind == "progress":
                nk.progress(t("Progress"), level)
                nk.button(t("Reset"), level.reset)
        else:
            getattr(nk, self.kind)(*self.arguments())

    def lines(
        self, index: int, target_kind: str = "", *, language: str = "en"
    ) -> list[str]:
        if self.form_spec:
            spec = self.form_spec
            reset = ", clear_on_success=True" if self.source else ""
            return [
                f"nk.title({self.label!r})",
                f"{'async ' if self.source else ''}def submit_{index}(values):",
                *(
                    [f"    await data_{self.source}.submit_form(values)"]
                    if self.source
                    else []
                ),
                f"    ui.notify({spec.success!r})",
                "nk.form({",
                *(
                    f"    {key!r}: nk.Field({field.label!r}, required={field.required!r}, "
                    f"max_length={field.max_length}, hint={field.hint!r}, default={field.default!r}, "
                    f"min_length={field.min_length}, kind={field.kind!r}"
                    + (f", options={field.options!r}" if field.options else "")
                    + (
                        f", visible_when={field.visible_when!r}"
                        if field.visible_when
                        else ""
                    )
                    + (
                        f", required_when={field.required_when!r}"
                        if field.required_when
                        else ""
                    )
                    + "),"
                    for key, field in zip(self.form_keys(), spec.fields, strict=True)
                ),
                f"}}, submit_{index}, label={spec.button!r}{reset})",
            ]
        if self.kind == "action":
            return [f"nk.button({self.label!r}, lambda: {self.statement(target_kind)})"]
        if self.kind in TABLES:
            return [f"data_{index}.table(title={self.label!r})"]
        if self.binding:
            return [
                f"data_{self.source}.chart({self.binding!r}, title={self.label!r})",
            ]
        if self.kind == "chart":
            return [
                f"nk.text({self.label!r})",
                f"points_{index} = {self.points()!r}",
                f"chart_{index} = nk.State(points_{index})",
                f"nk.chart(chart_{index})",
            ]
        if self.kind in COUNTERS:
            display = "metric" if self.kind == "counter" else "animated_metric"
            var = f"value_{index}"
            return [
                f"{var} = nk.State({int(self.value)})",
                f"nk.{display}({self.label!r}, {var})",
                f'nk.button("{"Увеличить" if language == "ru" else "Increment"}", lambda: {var}.update(lambda n: n + 1))',
            ]
        if self.kind in ("slider", "progress"):
            slider = f"nk.slider({self.label!r}, 0, 100, value={int(self.value)})"
            if self.kind == "slider":
                return [f"value_{index} = {slider}"]
            var = f"value_{index}"
            return [
                f"{var} = {slider}",
                f'nk.progress("{"Прогресс" if language == "ru" else "Progress"}", {var})',
                f'nk.button("{"Сбросить" if language == "ru" else "Reset"}", {var}.reset)',
            ]
        args = ", ".join(map(repr, self.arguments()))
        return [f"nk.{self.kind}({args})"]


@dataclass(frozen=True)
class Page:
    name: str
    path: str
    blocks: tuple[Block, ...]
    columns: int = 1


@dataclass(frozen=True)
class Draft:
    blocks: tuple[Block, ...]
    columns: int = 1
    theme: str = "Monochrome"
    pages: tuple[Page, ...] = ()
    home: str = "Home"
    language: str = "en"
    custom_theme: nk.Theme | None = None

    def base_theme(self) -> nk.Theme:
        grid = any(p.columns > 1 and p.blocks for p in self.screens())
        return replace(PRESETS[self.theme], width=1120 if grid else 760)

    def screens(self) -> tuple[Page, ...]:
        return (Page(self.home, "/", self.blocks, self.columns), *self.pages)

    def links(self) -> dict[str, tuple[Page, Block]]:
        """Resolve remote references only on complete projects, not page slices."""
        pages = self.screens()
        sources = {}
        for page in pages:
            for block in page.blocks:
                if block.destination and not any(
                    p.path == block.destination and p.path != page.path for p in pages
                ):
                    raise ValueError(
                        "Reassign page buttons before removing their destination."
                    )
                target = block.linked_uid or block.parent_uid
                if not target:
                    continue
                matches = [
                    (p, b)
                    for p in pages
                    for b in p.blocks
                    if b.kind == "sqlite" and b.uid == target
                ]
                if len(matches) != 1 or matches[0][0] is page:
                    raise ValueError(
                        f"Rebind or remove “{block.label}” on {page.name} first."
                    )
                owner, table = matches[0]
                if block.parent_uid:
                    if table.parent_uid or block.uid == table.uid:
                        raise ValueError("Choose an independent parent table.")
                    sources[table.uid] = (owner, table)
                    if block.catalog_uid:
                        catalogs = [
                            (p, b)
                            for p in pages
                            for b in p.blocks
                            if b.kind == "sqlite" and b.uid == block.catalog_uid
                        ]
                        if (
                            len(catalogs) != 1
                            or catalogs[0][0] is page
                            or not catalogs[0][1].stock
                            or block.uid == block.catalog_uid
                        ):
                            raise ValueError("Select a stock table.")
                        sources[block.catalog_uid] = catalogs[0]
                    RecordsTable(
                        block.uid,
                        block.value,
                        parent=block.parent_spec(sources),
                        catalog=block.catalog_spec(sources),
                        price=block.price,
                        cost=block.cost,
                    )
                    continue
                assert block.binding
                try:
                    check_sum(fields(table.value), block.binding)
                except ValueError as exc:
                    raise ValueError(
                        f"Check the columns for “{block.label}” on {page.name}."
                    ) from exc
                sources[table.uid] = (owner, table)
        return sources

    def screen(self, index: int) -> "Draft":
        page = self.screens()[index]
        return Draft(
            page.blocks,
            page.columns,
            self.theme,
            language=self.language,
            custom_theme=self.custom_theme,
        )

    def with_screen(self, index: int, content: "Draft") -> "Draft":
        if not index:
            return replace(
                self,
                blocks=content.blocks,
                columns=content.columns,
                theme=content.theme,
                custom_theme=content.custom_theme,
            )
        pages = list(self.pages)
        pages[index - 1] = replace(
            pages[index - 1], blocks=content.blocks, columns=content.columns
        )
        return replace(
            self,
            pages=tuple(pages),
            theme=content.theme,
            custom_theme=content.custom_theme,
        )

    def __post_init__(self) -> None:
        if self.language not in ("en", "ru"):
            raise ValueError("Unsupported app language")
        if len(self.pages) >= PAGE_LIMIT:
            raise ValueError(f"Use up to {PAGE_LIMIT} pages")
        for page in self.pages:
            if (
                not isinstance(page, Page)
                or not isinstance(page.path, str)
                or not re.fullmatch(r"/[a-z][a-z0-9-]{0,39}", page.path)
                or page.path in {"/docs", "/redoc", "/static"}
            ):
                raise ValueError(
                    "Use a path like /sales with lowercase letters, digits or hyphens"
                )
            Draft(page.blocks, page.columns, self.theme)
        screens = self.screens()
        if any(
            not isinstance(p.name, str)
            or not 1 <= len(p.name) <= 40
            or p.name.strip() != p.name
            or not p.name.isprintable()
            for p in screens
        ):
            raise ValueError("Use a page name of 1–40 characters")
        if len({p.name.casefold() for p in screens}) != len(screens) or len(
            {p.path for p in screens}
        ) != len(screens):
            raise ValueError("Page names and paths must be unique")
        if (
            type(self.columns) is not int
            or not 1 <= self.columns <= 3
            or self.theme not in PRESETS
            or (
                self.custom_theme is not None
                and not isinstance(self.custom_theme, nk.Theme)
            )
        ):
            raise ValueError("Invalid layout or theme")
        if len(self.blocks) > LIMIT:
            raise ValueError("Too many blocks")
        if len({b.uid for b in self.blocks}) != len(self.blocks):
            raise ValueError("Duplicate block ID")
        containers = {b.uid for b in self.blocks if b.kind == "container"}
        by_id = {b.uid: b for b in self.blocks}
        for b in self.blocks:
            if b.change_uid and (
                b.change_uid not in by_id
                or by_id[b.change_uid].kind not in CHANGE_FIELDS
            ):
                raise ValueError("Choose a field on this page to watch.")
            for rule in b.checks:
                rule.validate(by_id)
            for step in (*b.steps, *b.else_steps):
                target = by_id.get(step.target)
                if not target or target.uid == b.uid:
                    raise ValueError("Choose a different target block.")
                if step.value not in VISIBILITY:
                    if target.kind not in SOURCES:
                        raise ValueError("Choose a slider, progress control or counter")
                    if (
                        step.value.startswith("set:")
                        and int(step.value[4:]) > 100
                        and target.kind not in COUNTERS
                    ):
                        raise ValueError("Set a percentage from 0 to 100")
        manual = self.visibility_targets()
        checked: set[str] = set()

        def check_condition(block: Block, path: set[str]) -> None:
            if block.uid in checked:
                return
            if block.uid in path:
                raise ValueError("Visibility cannot depend on itself.")
            if block.when:
                control = by_id.get(block.condition_uid)
                if not control or control.kind not in CONDITION_INPUTS:
                    raise ValueError(
                        "Choose a switch, checkbox or text input on this page."
                    )
                check_condition(control, path | {block.uid})
            if block.container_uid in containers:
                check_condition(by_id[block.container_uid], path | {block.uid})
            checked.add(block.uid)

        for i, b in enumerate(self.blocks, 1):
            if b.kind == "formula" and any(
                uid not in by_id or by_id[uid].kind not in SOURCES
                for uid in b.text_refs
            ):
                raise ValueError("Choose two numeric fields.")
            if any(
                uid not in by_id or by_id[uid].kind not in TEXT_FIELDS
                for uid in b.text_refs
            ):
                raise ValueError("Choose text fields on this page.")
            if b.when and i in manual:
                raise ValueError("Remove the visibility button or the condition first.")
            check_condition(b, set())
        for item in self.blocks:
            if item.container_uid and item.container_uid not in containers:
                raise ValueError("Select a container on this page.")
            if item.linked_uid:
                continue
            if item.kind == "form" and item.source:
                if (
                    item.source > len(self.blocks)
                    or not self.blocks[item.source - 1].form_target
                ):
                    raise ValueError("Choose an independent SQLite table on this page.")
                schema = fields(self.blocks[item.source - 1].value)
                if len(schema) != len(item.form_columns) or set(schema) != set(
                    item.form_columns
                ):
                    raise ValueError("Map each table column exactly once.")
                assert item.form_spec
                for column, control in zip(
                    item.form_columns, item.form_spec.fields, strict=True
                ):
                    if control.visible_when or control.required_when:
                        raise ValueError(
                            "Disconnect the SQLite table before adding field conditions."
                        )
                    if not control.required:
                        raise ValueError("Make all fields required to save records.")
                    kind = schema[column]
                    expected = FORM_COLUMN_TYPES.get(control.kind)
                    if expected and kind != expected:
                        raise ValueError(
                            "Check field types and lengths against table columns."
                        )
                    low, high = {
                        "text": (1, 80),
                        "integer": (1, 15),
                        "decimal": (1, 24),
                        "boolean": (1, 5),
                        "date": (10, 10),
                    }[kind]
                    if (
                        control.kind == "email"
                        and (kind != "text" or control.max_length < 5)
                        or control.kind == "number"
                        and kind in ("date", "boolean")
                        or control.min_length > high
                        or control.max_length < low
                    ):
                        raise ValueError(
                            "Check field types and lengths against table columns."
                        )
                    if control.default:
                        try:
                            form_value(kind, control.default)
                        except ValueError as exc:
                            raise ValueError(
                                "A default value does not fit its table column."
                            ) from exc
                continue
            if item.binding:
                if item.source > len(self.blocks):
                    raise ValueError("Unknown table")
                table = self.blocks[item.source - 1]
                if table.report and table.report.sample and item.binding.value != "USD":
                    raise ValueError("Use USD for the sample ledger sum")
                if table.kind not in TABLES or not {
                    item.binding.group,
                    item.binding.value,
                } <= set(table.options()):
                    raise ValueError(
                        f"Rebind the chart “{item.label}” before removing its columns."
                    )
                if table.kind == "sqlite":
                    check_sum(fields(table.value), item.binding)
                continue
            if item.kind == "action" and item.value in VISUAL_ACTIONS:
                if (
                    item.source > len(self.blocks)
                    or self.blocks[item.source - 1].uid == item.uid
                ):
                    raise ValueError("Choose a different target block.")
                continue
            if item.source and (
                item.source > len(self.blocks)
                or self.blocks[item.source - 1].kind not in SOURCES
            ):
                raise ValueError("Choose a slider, progress control or counter")
            if item.kind == "action":
                operation, amount = item.action()
                if (
                    operation == "set"
                    and amount > 100
                    and self.blocks[item.source - 1].kind not in COUNTERS
                ):
                    raise ValueError("Set a percentage from 0 to 100")

        self._check_field_events()

    def _check_field_events(self) -> None:
        """Bound cascades before subscribing; either branch can write another field."""
        handlers: dict[str, list[Block]] = {}
        for button in self.blocks:
            if button.change_uid:
                handlers.setdefault(button.change_uid, []).append(button)
        costs: dict[str, int] = {}

        def cost(uid: str, path: set[str]) -> int:
            if uid in path:
                raise ValueError("Field changes cannot trigger a loop.")
            if uid in costs:
                return costs[uid]
            count = 0
            for button in handlers.get(uid, []):
                writes = (
                    []
                    if button.value in VISUAL_ACTIONS
                    else [self.blocks[button.source - 1].uid]
                )
                writes.extend(
                    s.target for s in button.steps if s.value not in VISIBILITY
                )
                fallback = [
                    s.target for s in button.else_steps if s.value not in VISIBILITY
                ]
                count += 1 + max(
                    sum(cost(target, path | {uid}) for target in branch)
                    for branch in (writes, fallback)
                )
            if count > 128:
                raise ValueError("Simplify the chain of field changes.")
            costs[uid] = count
            return count

        for uid in handlers:
            cost(uid, set())

    def reroute(self, old: str, new: str) -> "Draft":
        def rewrite(blocks: tuple[Block, ...]) -> tuple[Block, ...]:
            return tuple(
                replace(b, value="page:" + new) if b.destination == old else b
                for b in blocks
            )

        return replace(
            self,
            blocks=rewrite(self.blocks),
            pages=tuple(replace(p, blocks=rewrite(p.blocks)) for p in self.pages),
        )

    def visibility_targets(self) -> dict[int, bool]:
        """A show or toggle button may request a hidden initial state."""
        visible: dict[int, bool] = {}
        positions = {b.uid: i for i, b in enumerate(self.blocks, 1)}
        for b in self.blocks:
            for step in (*b.steps, *b.else_steps):
                if step.value in VISIBILITY:
                    visible.setdefault(positions[step.target], True)
            if b.kind == "action" and b.value in VISUAL_ACTIONS:
                visible[b.source] = visible.get(
                    b.source, True
                ) and not b.value.endswith(":hidden")
        return visible

    def children(self, uid: str = "") -> list[int]:
        """Indices within the original page; data bindings use these positions."""
        return [i for i, b in enumerate(self.blocks) if b.container_uid == uid]

    def place(self, index: int, container_uid: str) -> "Draft":
        blocks = list(self.blocks)
        blocks[index] = replace(blocks[index], container_uid=container_uid)
        return replace(self, blocks=tuple(blocks))

    def copies(
        self, indices: list[int], offset: int = 0, *, destination: "Draft | None" = None
    ) -> tuple[Block, ...]:
        ids = {self.blocks[i].uid: uuid4().hex for i in indices}
        positions = {i + 1: offset + j + 1 for j, i in enumerate(indices)}
        if destination is not None:
            # External numeric links must follow the original block after reordering.
            live = {b.uid: j + 1 for j, b in enumerate(destination.blocks)}
            for i in indices:
                source = self.blocks[i].source
                if source and source not in positions:
                    uid = self.blocks[source - 1].uid
                    if uid not in live:
                        raise ValueError("The original source is missing.")
                    positions[source] = live[uid]
        return tuple(
            replace(
                b,
                uid=ids[b.uid],
                change_uid=ids.get(b.change_uid, b.change_uid),
                steps=tuple(
                    replace(s, target=ids.get(s.target, s.target)) for s in b.steps
                ),
                else_steps=tuple(
                    replace(s, target=ids.get(s.target, s.target)) for s in b.else_steps
                ),
                guard=b.guard.partition(":")[0] + ":" + ids[b.guard_uid]
                if b.guard_uid in ids
                else b.guard,
                rules=tuple(
                    replace(
                        r,
                        field=ids.get(r.field, r.field),
                        other=ids.get(r.other, r.other),
                    )
                    for r in b.rules
                ),
                text_refs=tuple(ids.get(uid, uid) for uid in b.text_refs),
                when=b.when.partition(":")[0] + ":" + ids[b.condition_uid]
                if b.condition_uid in ids
                else b.when,
                container_uid=ids.get(b.container_uid, b.container_uid),
                source=positions.get(b.source, b.source),
            )
            for b in (self.blocks[i] for i in indices)
        )

    def paste_group(
        self, original: "Draft", selected: frozenset[str], at: int
    ) -> tuple["Draft", list[str]]:
        roots = [i for i, b in enumerate(original.blocks) if b.uid in selected]
        if (
            len(roots) != len(selected)
            or not 0 <= at <= len(self.blocks)
            or len({original.blocks[i].container_uid for i in roots}) != 1
        ):
            raise ValueError("Select blocks in the same container.")
        indices = roots + [
            i for i, b in enumerate(original.blocks) if b.container_uid in selected
        ]
        count = len(self.blocks)
        if count + len(indices) > LIMIT:
            raise ValueError("Too many blocks")
        copies = original.copies(indices, count, destination=self)
        appended = replace(self, blocks=(*self.blocks, *copies))
        ids = [b.uid for b in copies[: len(roots)]]
        return appended.move_group(set(ids), at), ids

    def wrap_group(self, selected: set[str], label: str) -> "Draft":
        """Replace the first selected page slot with a card containing the selection."""
        members = [
            i
            for i, b in enumerate(self.blocks)
            if b.uid in selected and not b.container_uid and b.kind != "container"
        ]
        if len(members) < 2 or len(members) != len(selected):
            raise ValueError("Select at least two top-level blocks without containers.")
        if len(self.blocks) >= LIMIT:
            raise ValueError("Too many blocks")
        card = Block("container", label, "1")
        blocks = list(self.blocks)
        for i in members:
            blocks[i] = replace(blocks[i], container_uid=card.uid)
        return replace(self, blocks=(*blocks, card)).reorder(len(blocks), members[0])

    def move_group(self, selected: set[str], at: int) -> "Draft":
        """Insert siblings at a gap in the original order, keeping source links."""
        moving = [i for i, b in enumerate(self.blocks) if b.uid in selected]
        if (
            len(moving) != len(selected)
            or not 0 <= at <= len(self.blocks)
            or len({self.blocks[i].container_uid for i in moving}) != 1
        ):
            raise ValueError("Select blocks in the same container.")
        rest = [i for i in range(len(self.blocks)) if i not in moving]
        gap = sum(i < at for i in rest)
        return self._ordered(rest[:gap] + moving + rest[gap:])

    def reorder(self, start: int, end: int | None) -> "Draft":
        order = list(range(len(self.blocks)))
        old = order.pop(start)
        if end is not None:
            order.insert(end, old)
        elif self.blocks[old].kind == "container":
            # Keep the children together where the card was displayed.
            children = self.children(self.blocks[old].uid)
            before = [i for i in order if i < start and i not in children]
            after = [i for i in order if i > start and i not in children]
            order = before + children + after
        return self._ordered(order, self.blocks[old].uid if end is None else None)

    def _ordered(self, order: list[int], removed: str | None = None) -> "Draft":
        positions = {
            previous + 1: current + 1 for current, previous in enumerate(order)
        }
        return replace(
            self,
            blocks=tuple(
                replace(
                    self.blocks[i],
                    source=positions.get(self.blocks[i].source, 0),
                    container_uid=""
                    if self.blocks[i].container_uid == removed
                    else self.blocks[i].container_uid,
                )
                for i in order
            ),
        )

    def sums(self, index: int) -> list[Sum]:
        return [b.binding for b in self.blocks if b.source == index and b.binding]

    def render(
        self,
        previous: dict[str, Dataset],
        decorate: Callable[[int, ui.column], None],
        *,
        links: dict[str, tuple[Page, Block]] | None = None,
        page_data: dict[str, dict[str, Dataset]] | None = None,
        navigate: Callable[[str], None] | None = None,
    ) -> dict[str, Dataset]:
        frames: dict[int, ui.column] = {}
        callbacks: dict[int, Callable[[], None]] = {}
        inputs: dict[str, nk.State[str] | nk.State[bool]] = {}
        outputs: dict[int, nk.State[str]] = {}
        visible = self.visibility_targets()
        controls: dict[int, nk.State[int]] = {}
        charts: dict[int, nk.State[dict[str, float]]] = {}
        tables: dict[int, Dataset] = {}
        current: dict[str, Dataset] = {}
        for i, block in enumerate(self.blocks, 1):
            if block.kind == "sqlite":
                parent_preview = None
                if block.parent_uid and links and page_data:
                    parent_preview = page_data.get(
                        links[block.parent_uid][0].path, {}
                    ).get(block.parent_uid)
                tables[i] = current[block.uid] = RecordsTable(
                    block.uid,
                    block.value,
                    self.sums(i),
                    previous=previous.get(block.uid),
                    parent=block.parent_spec(links or {}),
                    catalog=block.catalog_spec(links or {}),
                    price=block.price,
                    cost=block.cost,
                    catalog_preview=page_data.get(
                        links[block.catalog_uid][0].path, {}
                    ).get(block.catalog_uid)
                    if block.catalog_uid and links and page_data
                    else None,
                    stock=block.stock,
                    parent_preview=parent_preview,
                    previews=page_data,
                )
            elif block.kind == "api":
                api = ApiTable(block.api, block.options(), self.sums(i))
                old = previous.get(block.uid)
                if (
                    isinstance(old, ApiTable)
                    and old.source == api.source
                    and old.columns == api.columns
                    and old.refreshes
                ):
                    try:
                        api.accept(old.rows.get())
                        api.refreshes = old.refreshes
                    except DataIssue as exc:
                        ui.notify(f"Refresh {block.label}: {exc}", type="warning")
                tables[i] = current[block.uid] = api
            elif block.kind == "table":
                dataset = Dataset(block.options(), self.sums(i), report=block.report)
                old = previous.get(block.uid)
                if old and not isinstance(old, ApiTable) and old.rows.get():
                    try:
                        dataset.load(old.rows.get())
                    except DataIssue as exc:
                        ui.notify(f"Reload {block.label}: {exc}", type="warning")
                tables[i] = current[block.uid] = dataset

        def draw(index: int) -> None:
            i = index + 1
            block = self.blocks[index]
            with block.style.frame() as frame:
                frames[i] = frame
                if not visible.get(i, True):
                    frame.set_visibility(False)
                if block.text_refs:
                    outputs[i] = nk.State("")
                    nk.text(outputs[i])
                    decorate(index, frame)
                    return
                if block.kind in (*CONDITION_INPUTS, "select", "date_input"):
                    inputs[block.uid] = getattr(nk, block.kind)(*block.arguments())
                    decorate(index, frame)
                    return
                if block.destination:

                    def open_page() -> None:
                        if navigate:
                            navigate(block.destination)

                    nk.button(block.label, open_page)
                    decorate(index, frame)
                    return
                if block.kind == "action":
                    positions = {b.uid: j for j, b in enumerate(self.blocks, 1)}
                    actions = block.sequence(positions)
                    fallback = block.sequence(positions, otherwise=True)

                    def switch() -> None:
                        combine = any if block.guard == "any" else all
                        matched = combine(
                            rule.matches(lambda uid: values_by_uid[uid].get())
                            for rule in block.checks
                        )
                        for action in actions if matched else fallback:
                            if action.value in VISUAL_ACTIONS:
                                target = frames[action.source]
                                operation, _ = action.action()
                                target.set_visibility(
                                    not target.visible
                                    if operation == "toggle"
                                    else operation == "show"
                                )
                            else:
                                action.change(
                                    controls[action.source],
                                    self.blocks[action.source - 1].kind,
                                )
                        message = block.message if matched else block.else_message
                        if message:
                            ui.notify(message)

                    nk.button(block.label, switch)
                    if block.change_uid:
                        callbacks[i] = switch
                    decorate(index, frame)
                    return
                if block.kind == "container":
                    frame.classes("canvas-container")
                    children = self.children(block.uid)
                    with nk.card(block.label, responsive=True):
                        if not children:
                            ui.label(
                                t("Drop components here", "Перетащите компоненты сюда")
                            ).classes("canvas-empty")
                        else:
                            with nk.grid(int(block.value)):
                                for child in children:
                                    draw(child)
                    decorate(index, frame)
                    return
                target_kind = self.blocks[block.source - 1].kind if block.source else ""
                if block.linked_uid:
                    assert links and block.binding and page_data is not None
                    owner, table = links[block.linked_uid]
                    linked = RecordsTable(
                        table.uid,
                        table.value,
                        [block.binding],
                        previous=page_data.get(owner.path, {}).get(table.uid),
                        parent=table.parent_spec(links),
                        catalog=table.catalog_spec(links),
                        price=table.price,
                        cost=table.cost,
                        stock=table.stock,
                    )
                    linked.linked_chart(
                        block.binding,
                        title=block.label,
                        source=f"{owner.name} / {table.label}",
                    )
                else:
                    block.render(i, controls, charts, tables, target_kind)
                decorate(i - 1, frame)

        with nk.grid(self.columns) if self.columns > 1 else nullcontext():
            for root in self.children():
                draw(root)
        values_by_uid: dict[str, nk.State] = {
            **inputs,
            **{self.blocks[i - 1].uid: state for i, state in controls.items()},
        }
        for i, block in enumerate(self.blocks, 1):
            if block.kind == "formula":
                left, right = block.text_refs
                nk.bind_formula(
                    outputs[i],
                    block.label,
                    block.value,
                    values_by_uid[left],
                    values_by_uid[right],
                )
            elif block.text_refs:
                nk.bind_text(
                    outputs[i],
                    block.label,
                    *(values_by_uid[uid] for uid in block.text_refs),
                )
            if block.when:
                _bind_visibility(
                    inputs[block.condition_uid], frames[i], block.when.startswith("on:")
                )
            if block.kind == "chart" and block.source and not block.binding:
                _bind_chart(controls[block.source], charts[i], block.points())
            if block.change_uid:
                values_by_uid[block.change_uid].on_change(callbacks[i])
        return current


def _active(value: str | bool) -> bool:
    return bool(value.strip()) if isinstance(value, str) else value


def _bind_visibility(
    control: nk.State[str] | nk.State[bool], frame: ui.column, positive: bool
) -> None:
    def refresh(value: str | bool) -> None:
        frame.set_visibility(_active(value) == positive)

    control.subscribe(refresh)


def _bind_chart(
    control: nk.State[int], chart: nk.State[dict[str, float]], points: dict[str, float]
) -> None:
    control.subscribe(
        lambda percent: chart.set(
            {k: round(v * percent / 100, 4) for k, v in points.items()}
        )
    )


def _page_body(draft: Draft, links: dict[str, tuple[Page, Block]]) -> str:
    blocks = draft.blocks
    grid = draft.columns > 1 and bool(blocks)
    lines = [
        f"data_{i} = Dataset({block.options()!r}, {draft.sums(i)!r}, report={block.report!r})"
        for i, block in enumerate(blocks, 1)
        if block.kind == "table"
    ]
    linked_vars: dict[str, str] = {}

    def parent_arg(block: Block) -> str:
        if block.stock:
            return f", stock={block.stock!r}"
        args = f", parent={block.parent_spec(links)!r}" if block.parent_uid else ""
        if block.catalog_uid:
            args += f", catalog={block.catalog_spec(links)!r}"
            if block.price:
                args += f", price={block.price!r}"
            if block.cost:
                args += f", cost={block.cost!r}"
        return args

    for i, block in enumerate(blocks, 1):
        if block.linked_uid and block.linked_uid not in linked_vars:
            uid = block.linked_uid
            table = links[uid][1]
            sums = [b.binding for b in blocks if b.linked_uid == uid]
            linked_vars[uid] = f"linked_{i}"
            lines.append(
                f"linked_{i} = RecordsTable({uid!r}, {table.value!r}, {sums!r}, path=Path(__file__).with_suffix('.sqlite3'){parent_arg(table)})"
            )
        if block.kind == "api":
            lines.append(
                f"data_{i} = ApiTable({block.api!r}, {block.options()!r}, {draft.sums(i)!r})"
            )
        if block.kind == "sqlite":
            lines.append(
                f"data_{i} = RecordsTable({block.uid!r}, {block.value!r}, {draft.sums(i)!r}, path=Path(__file__).with_suffix('.sqlite3'){parent_arg(block)})"
            )
    if grid:
        lines.append(f"with nk.grid({draft.columns}):")
    visible = draft.visibility_targets()
    referenced = {v.condition_uid for v in blocks if v.when}
    referenced.update(b.change_uid for b in blocks if b.change_uid)
    referenced.update(uid for b in blocks for uid in b.guard_refs)
    referenced.update(uid for b in blocks for uid in b.text_refs)
    inputs = {
        b.uid: i
        for i, b in enumerate(blocks, 1)
        if b.uid in referenced and b.kind not in SOURCES
    }
    variables = {
        b.uid: f"value_{i}" if b.kind in SOURCES else f"input_{i}"
        for i, b in enumerate(blocks, 1)
        if b.uid in referenced
    }

    def emit(index: int, indent: str, in_grid: bool) -> None:
        i = index + 1
        block = blocks[index]
        if i in visible or block.when:
            lines.append(f"{indent}with {block.style.source()}.frame() as block_{i}:")
            indent += "    "
            if not visible.get(i, True):
                lines.append(f"{indent}block_{i}.set_visibility(False)")
        elif block.style != BlockStyle():
            lines.append(f"{indent}with {block.style.source()}.frame():")
            indent += "    "
        elif in_grid:
            lines.append(f"{indent}with nk.column():")
            indent += "    "
        if block.kind == "container":
            lines.append(f"{indent}with nk.card({block.label!r}, responsive=True):")
            children = draft.children(block.uid)
            if children:
                lines.append(f"{indent}    with nk.grid({int(block.value)}):")
                for child in children:
                    emit(child, indent + "        ", True)
            else:
                lines.append(f"{indent}    pass")
            return
        target_kind = blocks[block.source - 1].kind if block.source else ""
        if block.steps or block.message or block.guard or block.change_uid:
            lines.append(f"{indent}def click_{i}():")
            positions = {b.uid: j for j, b in enumerate(blocks, 1)}
            body = indent + "    "
            if block.guard:
                join = " or " if block.guard == "any" else " and "
                text_fields = {b.uid for b in blocks if b.kind == "text_input"}
                expr = join.join(
                    rule.source(variables, text_fields) for rule in block.checks
                )
                lines.append(f"{body}if {expr}:")
                body += "    "
            for otherwise, message in (
                (False, block.message),
                (True, block.else_message),
            ):
                if otherwise:
                    if not block.else_steps and not message:
                        break
                    lines.append(f"{indent}    else:")
                for action in block.sequence(positions, otherwise=otherwise):
                    lines.append(
                        f"{body}{action.statement(blocks[action.source - 1].kind)}"
                    )
                if message:
                    lines.append(f"{body}ui.notify({message!r})")
            lines.append(f"{indent}nk.button({block.label!r}, click_{i})")
        elif block.text_refs:
            lines.extend(
                [f'{indent}text_{i} = nk.State("")', f"{indent}nk.text(text_{i})"]
            )
        elif block.uid in inputs:
            lines.append(f"{indent}input_{i} = {block.lines(i)[0]}")
        elif block.linked_uid:
            owner, table = links[block.linked_uid]
            source = f"{owner.name} / {table.label}"
            lines.append(
                f"{indent}{linked_vars[block.linked_uid]}.linked_chart({block.binding!r}, title={block.label!r}, source={source!r})"
            )
        else:
            lines.extend(
                indent + line
                for line in block.lines(i, target_kind, language=draft.language)
            )

    for root in draft.children():
        emit(root, "    " if grid else "", grid)
    for i, block in enumerate(blocks, 1):
        if block.change_uid:
            lines.append(f"{variables[block.change_uid]}.on_change(click_{i})")
        if block.text_refs:
            refs = ", ".join(variables[uid] for uid in block.text_refs)
            if block.kind == "formula":
                lines.append(
                    f"nk.bind_formula(text_{i}, {block.label!r}, {block.value!r}, {refs})"
                )
            else:
                lines.append(f"nk.bind_text(text_{i}, {block.label!r}, {refs})")
        if block.when:
            source = inputs[block.condition_uid]
            expression = (
                "bool(value.strip())"
                if blocks[source - 1].kind == "text_input"
                else "value"
            )
            if block.when.startswith("off:"):
                expression = "not " + expression
            lines.append(
                f"input_{source}.subscribe(lambda value: block_{i}.set_visibility({expression}))"
            )
        if block.kind == "chart" and block.source and not block.binding:
            lines.extend(
                [
                    f"def scale_{i}(percent):",
                    f"    chart_{i}.set({{k: round(v * percent / 100, 4) for k, v in points_{i}.items()}})",
                    f"value_{block.source}.subscribe(scale_{i})",
                ]
            )
    return "\n".join(f"    {line}" for line in lines or ["pass"])


def python_source(draft: Draft) -> str:
    links = draft.links()
    screens = draft.screens()
    title = next(
        (b.label for b in draft.blocks if b.kind in ("title", "pixel_banner")), "My app"
    )
    imports = ""
    if any(
        b.message or b.else_message or b.form_spec for p in screens for b in p.blocks
    ):
        imports += "\nfrom nicegui import ui"
    if any(b.kind == "sqlite" for p in screens for b in p.blocks):
        imports += (
            "\nfrom pathlib import Path\nfrom neskit.records_table import RecordsTable"
        )
    if any(b.kind == "api" for p in screens for b in p.blocks):
        imports += "\nfrom neskit.api_table import ApiSource, ApiTable"
    if any(b.kind in TABLES for p in screens for b in p.blocks):
        imports += "\nfrom neskit.dataset import Dataset, Report, Sum"
    if any(
        b.when
        or b.style != BlockStyle()
        or (b.kind == "action" and b.value in VISUAL_ACTIONS)
        or any(step.value in VISIBILITY for step in (*b.steps, *b.else_steps))
        for p in screens
        for b in p.blocks
    ):
        imports += "\nfrom neskit.block_style import BlockStyle"
    routes = []
    for i, page in enumerate(screens):
        decorator = (
            f"@app.page({page.path!r}, label={page.name!r})"
            if draft.pages
            else '@app.page("/")'
        )
        name = f"page_{i}" if i else "home"
        routes.append(
            f"{decorator}\ndef {name}():\n{_page_body(draft.screen(i), links)}"
        )
    body = "\n\n\n".join(routes)
    theme = draft.custom_theme or draft.base_theme()
    language = ', language="ru"' if draft.language == "ru" else ""
    return f"""import neskit as nk{imports}

app = nk.App({title!r}, theme=nk.{theme!r}{language})


{body}


if __name__ == "__main__":
    app.run()
"""


def _items(draft: Draft) -> list[dict]:
    items = []
    default_style = BlockStyle()
    for block in draft.blocks:
        item = asdict(block)
        if not block.form_columns:
            item.pop("form_columns")
        if block.form_spec:
            for entry in item["form_spec"]["fields"]:
                entry.pop("validate")
                for condition in ("visible_when", "required_when"):
                    if entry[condition] is None:
                        entry.pop(condition)
                if not entry["options"]:
                    entry.pop("options")
        else:
            item.pop("form_spec")
        for key in ("guard", "else_steps", "else_message", "rules", "change_uid"):
            if not item[key]:
                item.pop(key)
        if not block.steps:
            item.pop("steps")
        if not block.message:
            item.pop("message")
        if not block.text_refs:
            item.pop("text_refs")
        if not block.when:
            item.pop("when")
        if not block.container_uid:
            item.pop("container_uid")
        if not block.cost:
            item.pop("cost")
        if not block.price:
            item.pop("price")
        if not block.catalog_uid:
            item.pop("catalog_uid")
        if not block.stock:
            item.pop("stock")
        if not block.parent_uid:
            item.pop("parent_uid")
        if not block.parent_display:
            item.pop("parent_display")
        if not block.linked_uid:
            item.pop("linked_uid")
        if block.kind != "api":
            item.pop("api")
        if block.style == default_style:
            item.pop("style")
        elif block.style.motion == "none":
            item["style"].pop("motion")
            item["style"].pop("duration")
        if "style" in item:
            for key in DESIGN_KEYS:
                if item["style"][key] == getattr(default_style, key):
                    item["style"].pop(key)
        item["source"] = draft.blocks[block.source - 1].uid if block.source else None
        items.append(item)
    return items


def serialize(draft: Draft) -> str:
    draft.links()
    return json.dumps(
        {
            "format": FORMAT,
            "language": draft.language,
            "columns": draft.columns,
            "theme": draft.theme,
            **(
                {"custom_theme": asdict(draft.custom_theme)}
                if draft.custom_theme
                else {}
            ),
            "blocks": _items(draft),
            "home": draft.home,
            "pages": [
                {
                    "name": p.name,
                    "path": p.path,
                    "columns": p.columns,
                    "blocks": _items(draft.screen(i)),
                }
                for i, p in enumerate(draft.pages, 1)
            ],
        },
        ensure_ascii=False,
    )


def restore(raw: str) -> Draft:
    if len(raw.encode()) > 32768:
        raise ValueError("Draft exceeds 32 KiB")
    try:
        data = json.loads(raw)
        items = data["blocks"]
        version = {f"neskit/{i}": i for i in range(1, VERSION + 1)}[data["format"]]
        if not isinstance(items, list) or len(items) > LIMIT:
            raise ValueError

        def decode(items: list) -> tuple[Block, ...]:
            if not isinstance(items, list) or len(items) > LIMIT:
                raise ValueError
            if not all(isinstance(item, dict) for item in items):
                raise ValueError
            if version < 35 and any(
                "form_columns" in item
                or (item.get("kind") == "form" and item.get("source") is not None)
                for item in items
            ):
                raise ValueError
            if version < 34 and any(
                "form_spec" in item or item.get("kind") == "form" for item in items
            ):
                raise ValueError
            if version < 33 and any("parent_display" in item for item in items):
                raise ValueError
            if version < 31 and any("change_uid" in item for item in items):
                raise ValueError
            if version < 30 and any("rules" in item for item in items):
                raise ValueError
            if version < 29 and any(
                {"guard", "else_steps", "else_message"}.intersection(item)
                for item in items
            ):
                raise ValueError
            if version < 28 and any(
                set(CARD_KEYS).intersection(item.get("style", {})) for item in items
            ):
                raise ValueError
            if version < 27 and any(
                set(DEVICE_KEYS).intersection(item.get("style", {})) for item in items
            ):
                raise ValueError
            if version < 26 and any(
                "min_height" in item.get("style", {}) for item in items
            ):
                raise ValueError
            if version < 25 and any(
                "steps" in item or "message" in item for item in items
            ):
                raise ValueError
            if version < 24 and any(item.get("kind") == "formula" for item in items):
                raise ValueError
            if version < 23 and any("text_refs" in item for item in items):
                raise ValueError
            if version < 22 and any("when" in item for item in items):
                raise ValueError
            if version < 21 and any(
                item.get("kind") == "action"
                and (
                    str(item.get("value", "")).startswith("page:")
                    or item.get("value") in VISUAL_ACTIONS
                )
                for item in items
            ):
                raise ValueError
            if version < 20 and any(
                "container_uid" in item or item.get("kind") == "container"
                for item in items
            ):
                raise ValueError
            if version < 19 and any(
                set(DESIGN_KEYS).intersection(item.get("style", {})) for item in items
            ):
                raise ValueError
            if version < 18 and any("cost" in item for item in items):
                raise ValueError
            if version < 17 and any("price" in item for item in items):
                raise ValueError
            if version < 16 and any("catalog_uid" in item for item in items):
                raise ValueError
            if version < 15 and any("stock" in item for item in items):
                raise ValueError
            if version < 14 and any("parent_uid" in item for item in items):
                raise ValueError
            if version < 12 and any("linked_uid" in item for item in items):
                raise ValueError
            if version < 11 and any(
                item["kind"] in ("pixel_banner", "animated_metric") for item in items
            ):
                raise ValueError
            if version < 10 and any(
                {"motion", "duration"}.intersection(item.get("style", {}))
                for item in items
            ):
                raise ValueError
            if version < 9 and any(
                item["kind"] == "api" or "api" in item for item in items
            ):
                raise ValueError
            if version < 8 and any(item["kind"] == "action" for item in items):
                raise ValueError
            if version < 3:
                return tuple(Block(**item) for item in items)
            positions = {item["uid"]: i for i, item in enumerate(items, 1)}
            for item in items:
                if "form_columns" in item:
                    if (
                        item.get("kind") != "form"
                        or not isinstance(item["form_columns"], list)
                        or not item["form_columns"]
                    ):
                        raise ValueError
                    item["form_columns"] = tuple(item["form_columns"])
                if "form_spec" in item:
                    spec = item["form_spec"]
                    if (
                        item.get("kind") != "form"
                        or not isinstance(spec, dict)
                        or set(spec) != {"fields", "button", "success"}
                        or not isinstance(spec["fields"], list)
                        or not 1 <= len(spec["fields"]) <= 8
                        or any(
                            not isinstance(f, dict) or "validate" in f
                            for f in spec["fields"]
                        )
                    ):
                        raise ValueError
                    for entry in spec["fields"]:
                        for condition in ("visible_when", "required_when"):
                            if condition in entry:
                                if version < 37 or not isinstance(
                                    entry[condition], list
                                ):
                                    raise ValueError
                                entry[condition] = tuple(entry[condition])
                        if version < 36 and (
                            "options" in entry
                            or entry.get("kind", "text")
                            not in ("text", "email", "number")
                        ):
                            raise ValueError
                        if "options" in entry:
                            if entry.get("kind") != "select" or not isinstance(
                                entry["options"], list
                            ):
                                raise ValueError
                            entry["options"] = tuple(entry["options"])
                    item["form_spec"] = FormSpec(
                        tuple(nk.Field(**f) for f in spec["fields"]),
                        spec["button"],
                        spec["success"],
                    )
                if "rules" in item:
                    if (
                        not isinstance(item["rules"], list)
                        or not 1 <= len(item["rules"]) <= RULE_LIMIT
                    ):
                        raise ValueError
                    item["rules"] = tuple(Rule(**r) for r in item["rules"])
                for key in ("steps", "else_steps"):
                    if key not in item:
                        continue
                    if not isinstance(item[key], list) or len(item[key]) > 4:
                        raise ValueError
                    item[key] = tuple(Step(**s) for s in item[key])
                if "text_refs" in item:
                    if not isinstance(item["text_refs"], list):
                        raise ValueError
                    item["text_refs"] = tuple(item["text_refs"])
                item["source"] = (
                    positions[item["source"]] if item.get("source") is not None else 0
                )
                if item.get("binding") is not None:
                    item["binding"] = Sum(**item["binding"])
                if item.get("report") is not None:
                    item["report"] = Report(**item["report"])
                if "style" in item:
                    item["style"] = BlockStyle(**item["style"])
                if "api" in item:
                    item["api"] = ApiSource(**item["api"])
            return tuple(Block(**item) for item in items)

        pages = data.get("pages", [])
        if (
            not isinstance(pages, list)
            or len(pages) >= PAGE_LIMIT
            or (pages and version < 6)
        ):
            raise ValueError
        custom = None
        if "custom_theme" in data:
            if version < 32 or not isinstance(data["custom_theme"], dict):
                raise ValueError
            custom = nk.Theme(**data["custom_theme"])
        project = Draft(
            decode(items),
            data.get("columns", 1),
            data.get("theme", "Monochrome"),
            tuple(
                Page(p["name"], p["path"], decode(p["blocks"]), p.get("columns", 1))
                for p in pages
            ),
            data.get("home", "Home"),
            data.get("language", "en") if version >= 13 else "en",
            custom,
        )
        if version >= 34:
            if len(serialize(project).encode()) > 32768:
                raise ValueError("Draft exceeds 32 KiB")
        else:
            project.links()
        return project
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        raise ValueError("Invalid Neskit draft") from exc


def motion_draft() -> Draft:
    return Draft(
        (
            Block("pixel_banner", "Studio pulse", "#1745df"),
            Block(
                "animated_metric",
                "Orders",
                "40",
                style=BlockStyle(
                    motion="rise", padding=20, background="#edf1ff", color="#182448"
                ),
            ),
            Block("action", "Add 10 orders", "add:10", source=2),
            Block("action", "Reset orders", "reset", source=2),
            Block(
                "chart",
                "Projected hours",
                "Design:80, Research:60, Delivery:120",
                source=2,
            ),
            Block(
                "chart",
                "Estimated cost (USD)",
                "Design:4000, Research:3600, Delivery:4800",
                source=2,
            ),
        ),
        columns=2,
    )


def api_draft() -> Draft:
    return Draft(
        (
            Block("api", "Regional sales", "Region, Units", uid="sales"),
            Block(
                "chart",
                "Units by region",
                source=1,
                binding=Sum("Region", "Units"),
                uid="regions",
            ),
        ),
        columns=2,
    )


def actions_draft() -> Draft:
    return Draft(
        (
            Block("title", "Sales plan", uid="plan"),
            Block("slider", "Target", "60", uid="target"),
            Block("action", "Add 10", "add:10", source=2, uid="raise"),
            Block("action", "Subtract 10", "subtract:10", source=2, uid="lower"),
            Block("action", "Full plan", "set:100", source=2, uid="full"),
            Block("action", "Reset plan", "reset", source=2, uid="reset"),
            Block(
                "chart",
                "Forecast",
                "East:200, West:160, North:120, South:240",
                source=2,
                uid="forecast",
            ),
        ),
        columns=2,
    )


def orders_draft() -> Draft:
    return Draft(
        (
            Block("title", "Order book"),
            Block(
                "sqlite",
                "Orders",
                "Customer:text,Region:text,Units:integer,Amount:decimal,Due:date,Paid:boolean",
            ),
            Block(
                "chart",
                "Sales by region",
                source=2,
                binding=Sum("Region", "Amount", True),
            ),
        ),
        theme="Ocean",
    )


def finance_draft() -> Draft:
    return Draft(
        (
            Block("title", "Cash flow", uid="heading"),
            Block(
                "chart",
                "Cash flow by category",
                source=3,
                binding=Sum("Category", "USD"),
                uid="bars",
            ),
            Block(
                "table",
                "Transactions",
                "Date, Category, Flow, USD, Note",
                uid="ledger",
                report=Report("Category", "Date", "USD", "Flow", sample=True),
            ),
        ),
        theme="Ocean",
    )


def builder(
    save: Callable[[str, Draft], "History | None"] | None = None,
    *,
    project_history: "History | None" = None,
    library: "Library | None" = None,
    themes: "ThemeLibrary | None" = None,
    revision: "Revision | None" = None,
) -> None:
    from .layouts import LAYOUTS, local_example

    example = ui.context.client.request.query_params.get("example", "")
    guided = not revision and example == "first-app"
    if revision:
        project = revision.draft
    elif guided:
        project = local_example(
            Draft(
                (
                    Block(
                        "title",
                        t("My reading tracker", "Мой дневник чтения"),
                        uid="heading",
                    ),
                    Block(
                        "counter",
                        t("Pages read", "Прочитано страниц"),
                        "0",
                        uid="reading",
                    ),
                )
            )
        )
    elif example == "blank":
        project = local_example(Draft(()))
    elif example in LAYOUTS:
        project = local_example(LAYOUTS[example].build())
    else:
        project = local_example(
            Draft(
                (
                    Block("title", "Release planner"),
                    Block("text", "Set the scope for the next release."),
                    Block("select", "Priority", "Normal, High, Urgent"),
                    Block("progress", "Capacity", "65"),
                    Block("checkbox", "Ready for review", "Off"),
                )
            )
        )
    active = 0
    draft = project.screen(active)
    blocks = draft.blocks
    page_data: dict[str, dict[str, Dataset]] = {}
    datasets: dict[str, Dataset] = {}
    changing = False
    undo: list[tuple[Draft, int]] = []
    redo: list[tuple[Draft, int]] = []
    saved = project
    try:
        saved_layers = project_history.read_layers() if project_history else {}
    except (ValueError, OSError) as exc:
        ui.notify(str(exc), type="warning")
        saved_layers = {}
    page_layers = saved_layers.copy()

    def collect_layers() -> dict[str, dict[str, dict]]:
        page_layers[project.screens()[active].path] = canvas.layer_settings()
        return {
            p.path: page_layers[p.path]
            for p in project.screens()
            if page_layers.get(p.path)
        }

    def layer_status() -> None:
        if revision:
            clean = project == saved and collect_layers() == saved_layers
            status.set_text(
                f"{t('Saved' if clean else 'Unsaved')} · v{revision.number}"
            )

    # Dialogs must outlive the outline rows replaced by refresh().
    dialog_host = ui.context.slot
    autosave: ui.switch | None = None
    ui.add_css(files("neskit").joinpath("builder.css").read_text(encoding="utf-8"))

    def persist() -> None:
        nonlocal revision, saved, saved_layers
        if not project_history or not revision:
            return
        from .revisions import Changed

        try:
            settings = collect_layers()
            if (
                settings != saved_layers
                and project_history.read_layers() != saved_layers
            ):
                raise Changed(
                    "Another tab saved newer layer settings. Reopen or save a copy."
                )
            revision = project_history.save(revision, project)
            project_history.save_layers(saved_layers, settings)
            saved_layers = settings
        except Changed as exc:
            if autosave:
                autosave.set_value(False)
            compare(str(exc))
        except (ValueError, OSError) as exc:
            ui.notify(str(exc), type="negative")
        else:
            saved = project
            status.set_text(f"{t('Saved')} · v{revision.number}")

    def compare(warning: str = "") -> None:
        if not project_history or not revision:
            return
        store = project_history
        try:
            versions = store.versions()
            delta = store.diff(project)
        except (OSError, ValueError) as exc:
            ui.notify(str(exc), type="negative")
            return
        with (
            dialog_host,
            ui.dialog() as dialog,
            ui.card().classes("ok-card w-full max-w-3xl"),
        ):
            ui.label(t("Version history", "История версий")).classes("text-2xl")
            if warning:
                ui.label(warning).classes("text-negative").props('role="alert"')
            version = (
                ui.select(
                    {0: t("Current preview", "Текущий макет"), **versions},
                    label=t("Compare with app.py", "Сравнить с app.py"),
                    value=0,
                )
                .props("outlined")
                .classes("w-full")
            )
            diff = (
                ui.label()
                .classes("w-full ok-soft p-3")
                .style(
                    "font:14px/1.6 monospace;white-space:pre-wrap;overflow-wrap:anywhere;max-height:42vh;overflow:auto"
                )
            )
            diff.set_text(delta or t("No code changes.", "Код не изменился."))

            def choose() -> None:
                try:
                    choice = (
                        store.get(version.value).draft if version.value else project
                    )
                    diff.set_text(
                        store.diff(choice) or t("No code changes.", "Код не изменился.")
                    )
                    restore_button.set_enabled(bool(version.value))
                except (OSError, ValueError) as exc:
                    diff.set_text(str(exc))
                    restore_button.disable()

            def checkout() -> None:
                try:
                    choice = store.get(version.value).draft
                except (OSError, ValueError) as exc:
                    ui.notify(str(exc), type="negative")
                    return
                if autosave:
                    autosave.set_value(False)
                load_project(choice)
                dialog.close()
                ui.notify(
                    t(
                        "Restored in preview. Save changes to create a revision.",
                        "Версия открыта для просмотра. Сохраните изменения, чтобы создать новую версию.",
                    )
                )

            def copy() -> None:
                dialog.close()
                creator.open()

            with ui.row():
                restore_button = ui.button(
                    t("Restore in preview", "Открыть в предпросмотре"),
                    on_click=checkout,
                ).props("no-caps")
                restore_button.disable()
                ui.button(t("Save a copy"), on_click=copy).props("outline no-caps")
                ui.button(t("Close"), on_click=dialog.close).props("flat no-caps")
            version.on_value_change(choose)
        dialog.on("hide", dialog.delete)
        dialog.open()

    def show(new: Draft, index: int, *, reset: bool = False) -> None:
        nonlocal project, active, draft, blocks, datasets
        old_path = project.screens()[active].path
        path = new.screens()[index].path
        if reset:
            page_data.clear()
            page_layers.clear()
        else:
            collect_layers()
            page_data[old_path] = datasets
            paths = {p.path for p in new.screens()}
            if len(project.pages) == len(new.pages):
                for before, after in zip(project.pages, new.pages, strict=True):
                    if before.path not in paths and before.blocks == after.blocks:
                        page_data[after.path] = page_data.get(before.path, {})
                        page_layers[after.path] = page_layers.get(before.path, {})
            for removed in page_data.keys() - paths:
                del page_data[removed]
            for removed in page_layers.keys() - paths:
                del page_layers[removed]
        if (
            reset
            or old_path != path
            or [(p.name, p.path) for p in project.screens()]
            != [(p.name, p.path) for p in new.screens()]
        ):
            canvas.frames.clear()
            canvas.selected = ""
            canvas.group.clear()
            canvas.clipboard = None
            canvas.load_layers(page_layers.get(path, {}))
            layer_search.set_value("")
        datasets = page_data.get(path, {})
        project, active = new, index
        draft = project.screen(active)
        blocks = draft.blocks
        # Refresh replaces the initiating page button and its parent slot.
        with dialog_host:
            refresh()

    def change(new: Draft, index: int, *, reset: bool = False) -> bool:
        try:
            raw = serialize(new)
        except ValueError as exc:
            ui.notify(t(str(exc)), type="negative")
            return False
        if len(raw.encode()) > 32768:
            ui.notify(
                t("Draft exceeds 32 KiB", "Размер макета превышает 32 КиБ"),
                type="negative",
            )
            return False
        if new != project:
            undo.append((project, active))
            del undo[:-40]
            redo.clear()
        show(new, index, reset=reset)
        return True

    def try_update(new: Draft) -> bool:
        if new != draft:
            if canvas.changes_locked(new):
                ui.notify(
                    t(
                        "Unlock the layer in Layers first.",
                        "Сначала снимите блокировку в «Слоях».",
                    ),
                    type="warning",
                )
                canvas.select(
                    canvas.selected if canvas.selected in canvas.frames else ""
                )
                return False
            return change(project.with_screen(active, new), active)
        return True

    def update(new: Draft) -> None:
        try_update(new)

    def load_project(new: Draft) -> None:
        change(new, 0, reset=True)

    def history(src: list[tuple[Draft, int]], dst: list[tuple[Draft, int]]) -> None:
        if src:
            dst.append((project, active))
            show(*src.pop())

    def condition_options(index: int | None) -> dict[str, str]:
        options = {"": t("Always", "Всегда")}
        for j, control in enumerate(blocks, 1):
            if control.kind not in CONDITION_INPUTS or j - 1 == index:
                continue
            text_input = control.kind == "text_input"
            yes = t("filled", "заполнено") if text_input else t("on", "включено")
            no = t("empty", "пусто") if text_input else t("off", "выключено")
            options["on:" + control.uid] = f"{j} · {control.label} — {yes}"
            options["off:" + control.uid] = f"{j} · {control.label} — {no}"
        return options

    def edit(
        kind: str,
        index: int | None = None,
        at: int | None = None,
        container_uid: str = "",
    ) -> None:
        if index is not None and canvas.protected(blocks[index]):
            ui.notify(
                t(
                    "Unlock the layer in Layers first.",
                    "Сначала снимите блокировку в «Слоях».",
                ),
                type="warning",
            )
            return
        if index is None and len(blocks) >= LIMIT:
            ui.notify(f"Use up to {LIMIT} components", type="negative")
            return
        display, label, value, setting = TOOLS[kind]
        display, label, setting = t(display), t(label), t(setting)
        targets = {
            j: f"{j} · {b.label}" for j, b in enumerate(blocks, 1) if b.kind in SOURCES
        }
        if kind == "formula" and not targets:
            ui.notify(
                t(
                    "Add a slider or counter first.",
                    "Сначала добавьте ползунок или счётчик.",
                ),
                type="warning",
            )
            return
        destinations = {
            p.path: p.name for n, p in enumerate(project.screens()) if n != active
        }
        visual_targets = {
            j: f"{j} · {b.label}" for j, b in enumerate(blocks, 1) if j - 1 != index
        }
        if kind == "action" and not visual_targets and not destinations:
            ui.notify(
                t(
                    "Add a block or a second page first.",
                    "Сначала добавьте блок или вторую страницу.",
                ),
                type="warning",
            )
            return
        if index is not None:
            label, value = blocks[index].label, blocks[index].value
        with (
            dialog_host,
            ui.dialog().classes("builder-inspector") as dialog,
            ui.card().classes("ok-card w-full max-w-lg"),
        ):
            ui.label(display).classes("text-2xl")
            caption = (
                ui.input(t("Label", "Подпись"), value=label)
                .props("outlined maxlength=160")
                .classes("w-full")
            )
            text_refs = list(blocks[index].text_refs) if index is not None else []
            read_form = None
            if kind == "form":
                from .form_editor import form_editor

                initial_form = blocks[index].form_spec if index is not None else None
                read_form = form_editor(
                    initial_form
                    or FormSpec(
                        (nk.Field(t("Name", "Имя")),),
                        t("Submit", "Отправить"),
                        t("Form validated", "Проверка пройдена"),
                    ),
                    {
                        i: (f"{i} · {b.label}", fields(b.value))
                        for i, b in enumerate(blocks, 1)
                        if b.form_target
                    },
                    blocks[index].source if index is not None else 0,
                    blocks[index].form_columns if index is not None else (),
                )
            if kind == "text" and any(b.kind in TEXT_FIELDS for b in blocks):
                choices = {
                    b.uid: f"{j} · {b.label}"
                    for j, b in enumerate(blocks, 1)
                    if b.kind in TEXT_FIELDS
                }
                picker = (
                    ui.select(choices, label=t("Insert value", "Вставить значение"))
                    .props("outlined")
                    .classes("w-full")
                )
                legend = (
                    ui.label()
                    .classes("ok-muted text-sm")
                    .style("overflow-wrap:anywhere")
                )

                def describe() -> None:
                    legend.set_text(
                        "  ·  ".join(
                            f"{{{j}}} — {choices[uid]}"
                            for j, uid in enumerate(text_refs, 1)
                        )
                        or t(
                            "Pick a field to insert its current value.",
                            "Выберите поле, чтобы подставить его текущее значение.",
                        )
                    )

                def insert_value() -> None:
                    uid = picker.value
                    if uid not in choices:
                        return
                    picker.set_value(None)
                    current = caption.value
                    if index is None and current == label and not text_refs:
                        current = ""
                    slot = (
                        text_refs.index(uid) + 1
                        if uid in text_refs
                        else len(text_refs) + 1
                    )
                    new = (
                        current
                        + (" " if current and not current.endswith(" ") else "")
                        + f"{{{slot}}}"
                    )
                    if len(new) > 160:
                        ui.notify(
                            t(
                                "Use at most 160 characters.",
                                "Используйте не более 160 символов.",
                            ),
                            type="warning",
                        )
                        return
                    if uid not in text_refs:
                        text_refs.append(uid)
                    caption.set_value(new)
                    describe()
                    caption.run_method("focus")

                picker.on_value_change(insert_value)
                describe()
            field: ui.select | ui.input | None = None
            placement = None
            containers = {
                b.uid: f"{j} · {b.label}"
                for j, b in enumerate(blocks, 1)
                if b.kind == "container"
            }
            if containers and kind != "container":
                placement = (
                    ui.select(
                        {"": t("Page", "Страница"), **containers},
                        label=t("Place in", "Разместить в"),
                        value=blocks[index].container_uid
                        if index is not None
                        else container_uid,
                    )
                    .classes("w-full")
                    .props("outlined")
                )
            operation: ui.select | None = None
            destination: ui.select | None = None
            initially_hidden: ui.checkbox | None = None
            read_steps: Callable[[], tuple[tuple[Step, ...], str]] | None = None
            read_else: Callable[[], tuple[tuple[Step, ...], str]] | None = None
            guard_field: ui.select | None = None
            change_field: ui.select | None = None
            read_guard: Callable[[], tuple[str, tuple[Rule, ...]]] | None = None
            link: ui.select | None = None
            schema = schema_editor(value) if kind == "sqlite" else None
            parent_choice = None
            display_choice: ui.select | None = None
            catalog_choice = None
            price_field = None
            cost_field = None
            stock_field = None
            if schema:
                stock_field = (
                    ui.input(
                        t("Balance field (optional)", "Поле остатка (необязательно)"),
                        value=blocks[index].stock if index is not None else "",
                    )
                    .classes("w-full")
                    .props("outlined dense maxlength=32")
                )
                ui.label(
                    t(
                        "Enter an integer field name to enable receipts and sales. This opens a separate collection starting at zero.",
                        "Введите имя целочисленного поля для поступлений и продаж. Откроется отдельная коллекция с нулевыми остатками.",
                    )
                ).classes("ok-muted text-sm")
                parents = {
                    b.uid: (p, b)
                    for n, p in enumerate(project.screens())
                    if n != active
                    for b in p.blocks
                    if b.kind == "sqlite" and not b.parent_uid
                }
                choices = {
                    uid: f"{p.name} / {b.label}" for uid, (p, b) in parents.items()
                }
                if choices:
                    parent_choice = (
                        ui.select(
                            choices,
                            label=t("Parent table", "Родительская таблица"),
                            value=(blocks[index].parent_uid or None)
                            if index is not None
                            else None,
                        )
                        .props("outlined dense clearable")
                        .classes("w-full")
                    )
                    display_choice = (
                        ui.select({}, label=t("Parent display field", "Поле подписи"))
                        .props("outlined dense")
                        .classes("w-full")
                    )

                    def display_fields(uid: str | None, selected: str = "") -> None:
                        assert display_choice is not None
                        display_choice.set_visibility(bool(uid))
                        options = {
                            "": t(
                                "Automatic · first field", "Автоматически · первое поле"
                            )
                        }
                        if uid in parents:
                            target = parents[uid][1]
                            options.update(
                                {
                                    name: name
                                    for name in fields(target.value)
                                    if name != target.stock
                                }
                            )
                        display_choice.set_options(options, value=selected)

                    display_fields(
                        parent_choice.value,
                        blocks[index].parent_display if index is not None else "",
                    )
                    parent_choice.on_value_change(lambda e: display_fields(e.value))
                    ui.label(
                        t(
                            "Changing the display field keeps links by ID. Changing the parent or its schema opens a separate collection.",
                            "Смена подписи сохраняет связи по ID. При смене родителя или его схемы открывается отдельная коллекция.",
                        )
                    ).classes("ok-muted text-sm")
                catalogs = {
                    b.uid: choices[b.uid]
                    for p in project.screens()
                    for b in p.blocks
                    if b.stock and b.uid in choices
                }
                if catalogs:
                    price_field = (
                        ui.input(
                            t(
                                "Product price field (multi-item orders)",
                                "Поле цены товара (заказ с несколькими позициями)",
                            ),
                            value=blocks[index].price if index is not None else "",
                        )
                        .classes("w-full")
                        .props("outlined dense maxlength=32")
                    )
                    cost_field = (
                        ui.input(
                            t(
                                "Unit cost field (optional)",
                                "Поле себестоимости (необязательно)",
                            ),
                            value=blocks[index].cost if index is not None else "",
                        )
                        .classes("w-full")
                        .props("outlined dense maxlength=32")
                    )
                    catalog_choice = (
                        ui.select(
                            catalogs,
                            label=t("Deduct from stock", "Списывать со склада"),
                            value=(blocks[index].catalog_uid or None)
                            if index is not None
                            else None,
                        )
                        .props("outlined dense clearable")
                        .classes("w-full")
                    )
                    ui.label(
                        t(
                            "Choose customers as the parent and use one integer field for quantity. Posting creates a read-only order.",
                            "Выберите клиентов как родительскую таблицу и оставьте одно целочисленное поле количества. Оформленный заказ нельзя изменить.",
                        )
                    ).classes("ok-muted text-sm")
            api_name: ui.input | None = None
            api_path: ui.input | None = None
            if kind == "api":
                config = blocks[index].api if index is not None else ApiSource()
                api_name = (
                    ui.input(t("Source name", "Название источника"), value=config.name)
                    .props("outlined maxlength=32")
                    .classes("w-full")
                )
                ui.label(
                    "Use DEMO offline or a server source such as SALES (NESKIT_API_SALES_URL)."
                ).classes("ok-muted")
                api_path = (
                    ui.input(
                        "Array path",
                        value=config.path,
                        placeholder="Blank for a list, or data.items",
                    )
                    .props("outlined maxlength=120")
                    .classes("w-full")
                )
            if kind == "action":
                op, _, amount = value.partition(":")
                options = {k: t(v) for k, v in ACTIONS.items()} if targets else {}
                if visual_targets:
                    options.update({k: t(v) for k, v in VISIBILITY.items()})
                if destinations:
                    options["page"] = t("Open page", "Перейти на страницу")
                if index is None and not targets:
                    op = "toggle" if visual_targets else "page"
                    caption.set_value(options[op])
                guards = condition_options(index)
                existing = blocks[index] if index is not None else None
                watched = {
                    b.uid: f"{j} · {b.label}"
                    for j, b in enumerate(blocks, 1)
                    if b.kind in CHANGE_FIELDS
                }
                if watched:
                    change_field = (
                        ui.select(
                            {"": t("Click only", "Только нажатие"), **watched},
                            label=t("Also run on change", "При изменении поля"),
                            value=existing.change_uid if existing else "",
                        )
                        .props("outlined")
                        .classes("w-full")
                    )
                    ui.label(
                        t(
                            "The button also runs when this value changes, not on page load.",
                            "Кнопка сработает и при изменении значения, но не при открытии страницы.",
                        )
                    ).classes("ok-muted").bind_visibility_from(
                        change_field, "value", backward=bool
                    )
                if len(guards) > 1 or any(
                    b.kind in (*SOURCES, *STRINGS) for b in blocks
                ):
                    with ui.column().classes("w-full gap-2") as guard_panel:
                        guard_field, read_guard = rule_editor(blocks, guards, existing)
                        then_label = ui.label(t("Then", "Тогда")).classes(
                            "text-weight-medium"
                        )
                        then_label.bind_visibility_from(
                            guard_field, "value", backward=bool
                        )
                operation = (
                    ui.select(options, label=t("On click", "При нажатии"), value=op)
                    .props("outlined")
                    .classes("w-full")
                )
                initial = blocks[index].source if index is not None else None
                available = visual_targets if op in VISIBILITY else targets
                link = (
                    ui.select(
                        available,
                        label=t("Target block", "Целевой блок"),
                        value=initial
                        if initial in available
                        else next(iter(available), None),
                    )
                    .props("outlined")
                    .classes("w-full")
                )
                destination = (
                    ui.select(
                        destinations,
                        label=t("Destination page", "Страница назначения"),
                        value=amount
                        if op == "page" and amount in destinations
                        else next(iter(destinations), None),
                    )
                    .props("outlined")
                    .classes("w-full")
                )
                field = (
                    ui.input(setting, value=amount if amount.isdecimal() else "10")
                    .props("outlined inputmode=numeric maxlength=4")
                    .classes("w-full")
                )
                initially_hidden = ui.checkbox(
                    t("Start with target hidden", "Скрыть блок при открытии"),
                    value=amount == "hidden",
                )
                numeric_hint = ui.label(
                    t(
                        "Percentages stay within 0–100. Reset restores the initial value.",
                        "Проценты ограничены диапазоном 0–100. Сброс возвращает исходное значение.",
                    )
                ).classes("ok-muted")

                with ui.column().classes("w-full gap-2") as sequence_panel:
                    read_steps = _step_editor(
                        blocks,
                        options,
                        visual_targets,
                        targets,
                        blocks[index] if index is not None else None,
                        (operation, link, field),
                    )
                    if guard_field:
                        with ui.column().classes(
                            "w-full gap-2 event-else"
                        ) as fallback_panel:
                            read_else = _step_editor(
                                blocks, options, visual_targets, targets, existing, None
                            )
                        fallback_panel.bind_visibility_from(
                            guard_field, "value", backward=bool
                        )

                def configure_action() -> None:
                    assert (
                        operation
                        and link
                        and destination
                        and field
                        and initially_hidden
                    )
                    mode = operation.value
                    if change_field:
                        change_field.set_visibility(mode != "page")
                        if mode == "page":
                            change_field.set_value("")
                    if guard_field:
                        guard_panel.set_visibility(mode != "page")
                    sequence_panel.set_visibility(mode != "page")
                    current = visual_targets if mode in VISIBILITY else targets
                    if mode != "page":
                        link.set_options(
                            current,
                            value=link.value
                            if link.value in current
                            else next(iter(current), None),
                        )
                    link.set_visibility(mode != "page")
                    destination.set_visibility(mode == "page")
                    initially_hidden.set_visibility(mode in ("show", "toggle"))
                    field.set_visibility(mode in ("add", "subtract", "set"))
                    numeric_hint.set_visibility(mode in ACTIONS)
                    if index is None and caption.value in (
                        t("Add 10"),
                        *options.values(),
                    ):
                        caption.set_value(
                            t("Add 10") if mode == "add" else options[mode]
                        )

                operation.on_value_change(configure_action)
                configure_action()
            elif kind == "formula":
                numeric = {blocks[j - 1].uid: name for j, name in targets.items()}
                operands = text_refs or list(numeric)[:2]
                left_field = (
                    ui.select(
                        numeric,
                        value=operands[0],
                        label=t("First field", "Первое поле"),
                    )
                    .props("outlined")
                    .classes("w-full")
                )
                field = (
                    ui.select(
                        {
                            "+": t("+ Add", "+ Сложить"),
                            "-": t("− Subtract", "− Вычесть"),
                            "*": t("× Multiply", "× Умножить"),
                            "/": t("÷ Divide", "÷ Разделить"),
                        },
                        value=value,
                        label=setting,
                    )
                    .props("outlined")
                    .classes("w-full")
                )
                right_field = (
                    ui.select(
                        numeric,
                        value=operands[-1],
                        label=t("Second field", "Второе поле"),
                    )
                    .props("outlined")
                    .classes("w-full")
                )
                ui.label(
                    t(
                        "Division by zero displays —.",
                        "При делении на ноль появится прочерк.",
                    )
                ).classes("ok-muted")
            elif kind == "container":
                field = (
                    ui.select(["1", "2", "3"], value=value, label=setting)
                    .classes("w-full")
                    .props("outlined")
                )
                ui.label(
                    t(
                        "Drag components into this card or choose it under Place in. Removing the card keeps its contents on the page.",
                        "Перетащите блоки в карточку или выберите её в поле «Разместить в». При удалении карточки блоки останутся на странице.",
                    )
                ).classes("ok-muted")
            elif kind in ("checkbox", "switch"):
                field = (
                    ui.select(
                        {"On": t("On", "Вкл."), "Off": t("Off", "Выкл.")},
                        label=setting,
                        value=value,
                    )
                    .props("outlined")
                    .classes("w-full")
                )
            elif setting and not schema:
                field = (
                    ui.input(setting, value=value)
                    .props("outlined maxlength=160")
                    .classes("w-full")
                )
            report_enabled: ui.checkbox | None = None
            report_fields: list[ui.select] = []
            sample: ui.checkbox | None = None
            if kind == "table" and isinstance(field, ui.input):
                current_report = blocks[index].report if index is not None else None
                report_enabled = ui.checkbox(
                    t("Shared filters & KPIs", "Общие фильтры и показатели"),
                    value=current_report is not None,
                )
                with (
                    ui.column()
                    .classes("w-full gap-3")
                    .bind_visibility_from(report_enabled, "value")
                ):
                    ui.label(
                        "Search and row count are always included. Choose optional columns below."
                    ).classes("ok-muted text-sm")
                    names = list(
                        dict.fromkeys(
                            s.strip() for s in field.value.split(",") if s.strip()
                        )
                    )
                    for attr, title, defaults in [
                        ("category", "Category filter", ["Category", "Region"]),
                        ("day", "Date filter", ["Date"]),
                        ("amount", "Sum column", ["USD", "Units", "Amount"]),
                        ("flow", "USD flow column", ["Flow"]),
                    ]:
                        default = next((k for k in defaults if k in names), None)
                        chosen = (
                            (getattr(current_report, attr) or None)
                            if current_report
                            else default
                        )
                        report_fields.append(
                            ui.select(names, label=title, value=chosen)
                            .props("outlined dense clearable")
                            .classes("w-full")
                        )
                    ui.label(
                        "Flow must contain Income or Expense. Leave it empty for a regular sum."
                    ).classes("ok-muted text-sm")
                    sample = ui.checkbox(
                        "Start with the sample USD ledger",
                        value=bool(current_report and current_report.sample),
                    )

                def columns_changed(event: events.ValueChangeEventArguments) -> None:
                    options = list(
                        dict.fromkeys(
                            s.strip() for s in event.value.split(",") if s.strip()
                        )
                    )
                    for control in report_fields:
                        control.set_options(
                            options,
                            value=control.value if control.value in options else None,
                        )

                field.on_value_change(columns_changed)
            table_source: ui.select | None = None
            group: ui.select | None = None
            measure: ui.select | None = None
            top: ui.checkbox | None = None
            remote: dict[int, tuple[Page, Block]] = {}
            if kind == "chart":
                existing = blocks[index] if index is not None else None
                binding = existing.binding if existing else None
                tables = {
                    j: f"{j} · {b.label}"
                    for j, b in enumerate(blocks, 1)
                    if b.kind in TABLES and len(b.options()) >= 2
                }
                selected = existing.source if existing and binding else 0
                for page_index, page in enumerate(project.screens()):
                    if page_index == active:
                        continue
                    for position, table in enumerate(page.blocks, 1):
                        if table.kind != "sqlite" or len(table.options()) < 2:
                            continue
                        key = LIMIT + len(remote) + 1
                        remote[key] = (page, table)
                        tables[key] = f"{page.name} / {position} · {table.label}"
                        if existing and existing.linked_uid == table.uid:
                            selected = key
                if tables:
                    table_source = (
                        ui.select(
                            {0: t("Manual points", "Ввести вручную"), **tables},
                            label=t("Data source", "Источник данных"),
                            value=selected,
                        )
                        .props("outlined")
                        .classes("w-full")
                    )
                    with ui.column().classes("w-full gap-2") as binding_fields:
                        linked_hint = ui.label(
                            "Linked page · Reads the latest 500 records when opened or refreshed."
                        ).classes("ok-muted")
                        group = (
                            ui.select([], label=t("Group by", "Группировать по"))
                            .props("outlined")
                            .classes("w-full")
                        )
                        measure = (
                            ui.select([], label=t("Sum column", "Столбец для суммы"))
                            .props("outlined")
                            .classes("w-full")
                        )
                        top = ui.checkbox(
                            t(
                                "Show Top 100 if needed",
                                "Показать 100 крупнейших категорий",
                            ),
                            value=binding.top if binding else False,
                        )
                sources = {0: t("Fixed values", "Фиксированные значения"), **targets}
                link = (
                    ui.select(
                        sources,
                        value=existing.source if existing and not binding else 0,
                        label=t("Scale by (%)", "Масштаб (%)"),
                    )
                    .props("outlined")
                    .classes("w-full")
                )
                hint = ui.label(
                    t(
                        "Use a slider, progress control or counter as a percentage of every bar.",
                        "Используйте ползунок, индикатор прогресса или счётчик для изменения масштаба диаграммы.",
                    )
                ).classes("ok-muted")
                if table_source:

                    def choose_source() -> None:
                        assert (
                            table_source
                            and group
                            and measure
                            and field
                            and link
                            and top
                        )
                        num = table_source.value
                        linked_hint.set_visibility(num in remote)
                        binding_fields.set_visibility(bool(num))
                        for control in (field, link, hint):
                            control.set_visibility(not num)
                        if num:
                            source_block = (
                                remote[num][1] if num in remote else blocks[num - 1]
                            )
                            names = source_block.options()
                            measures = names
                            top.set_enabled(source_block.kind != "sqlite")
                            if source_block.kind == "sqlite":
                                types = fields(source_block.value)
                                names = [k for k, v in types.items() if v != "boolean"]
                                measures = [
                                    k
                                    for k, v in types.items()
                                    if v in ("integer", "decimal")
                                ]
                                top.set_value(True)
                            saved = binding if selected == num else None
                            default = next(
                                (k for k in names if k not in measures),
                                next(iter(names), None),
                            )
                            group.set_options(
                                names, value=saved.group if saved else default
                            )
                            measure.set_options(
                                measures,
                                value=saved.value
                                if saved
                                else next((k for k in measures if k != default), None),
                            )

                    table_source.on_value_change(choose_source)
                    choose_source()
                else:
                    ui.label(
                        "Add a Data table, API table or SQLite table with at least two columns."
                    ).classes("ok-muted")
            conditions = condition_options(index)
            condition = None
            if len(conditions) > 1:
                condition = (
                    ui.select(
                        conditions,
                        label=t("Show when", "Показывать, когда"),
                        value=blocks[index].when if index is not None else "",
                    )
                    .props("outlined")
                    .classes("w-full")
                )
            error = ui.label().classes("text-negative")

            def apply() -> None:
                try:
                    source = table_source.value if table_source else 0
                    linked_uid = ""
                    spec = None
                    if source and group and measure and top:
                        if not group.value or not measure.value:
                            raise ValueError("Choose a category and a numeric field")
                        if group.value == measure.value:
                            raise ValueError(
                                "Choose different columns for category and sum"
                            )
                        spec = Sum(group.value, measure.value, top.value)
                        if source in remote:
                            owner, table = remote[source]
                            linked_uid = table.uid
                            current = page_data.get(owner.path, {}).get(linked_uid)
                        else:
                            current = datasets.get(blocks[source - 1].uid)
                        if current and current.rows.get():
                            aggregate(current.rows.get(), spec)
                    report = None
                    if report_enabled and report_enabled.value and sample:
                        category, day, amount, flow = [
                            choice.value or "" for choice in report_fields
                        ]
                        report = Report(
                            category, day, amount, flow, sample=sample.value
                        )
                    setting_value = schema() if schema else field.value if field else ""
                    if operation:
                        mode = operation.value
                        if mode == "page":
                            if not destination or destination.value not in destinations:
                                raise ValueError("Choose a project page.")
                            setting_value = f"page:{destination.value}"
                        elif mode in VISIBILITY:
                            setting_value = mode + (
                                ":hidden"
                                if mode != "hide"
                                and initially_hidden
                                and initially_hidden.value
                                else ""
                            )
                        else:
                            setting_value = (
                                "reset"
                                if mode == "reset"
                                else f"{mode}:{setting_value.strip()}"
                            )
                    if kind == "formula":
                        text = caption.value.strip()
                        refs: tuple[str, ...] = (left_field.value, right_field.value)
                    else:
                        text, refs = _compact_slots(caption.value.strip(), text_refs)
                    steps, notice = (
                        read_steps()
                        if read_steps and operation and operation.value != "page"
                        else ((), "")
                    )
                    guard, rules = (
                        read_guard()
                        if read_guard and operation and operation.value != "page"
                        else ("", ())
                    )
                    fallback_steps, fallback_message = (
                        read_else() if guard and read_else else ((), "")
                    )
                    form_spec = None
                    form_columns: tuple[str, ...] = ()
                    if read_form:
                        form_spec, source, form_columns = read_form()
                    item = Block(
                        kind,
                        text,
                        setting_value,
                        0
                        if linked_uid or (operation and operation.value == "page")
                        else source or (link.value if link else 0),
                        spec,
                        blocks[index].uid if index is not None else uuid4().hex,
                        report,
                        blocks[index].style if index is not None else BlockStyle(),
                        ApiSource(
                            api_name.value.strip().upper(), api_path.value.strip()
                        )
                        if api_name and api_path
                        else ApiSource(),
                        linked_uid,
                        (parent_choice.value or "") if parent_choice else "",
                        stock_field.value.strip() if stock_field else "",
                        (catalog_choice.value or "") if catalog_choice else "",
                        price_field.value.strip() if price_field else "",
                        cost_field.value.strip() if cost_field else "",
                        placement.value if placement else "",
                        condition.value if condition else "",
                        refs,
                        steps,
                        notice,
                        guard,
                        fallback_steps,
                        fallback_message,
                        rules,
                        change_field.value
                        if change_field and operation and operation.value != "page"
                        else "",
                        parent_display=(display_choice.value or "")
                        if display_choice and parent_choice and parent_choice.value
                        else "",
                        form_spec=form_spec,
                        form_columns=form_columns,
                    )
                    i = len(blocks) if index is None else index
                    new = replace(draft, blocks=(*blocks[:i], item, *blocks[i + 1 :]))
                    if at is not None:
                        new = new.reorder(i, at)
                    project.with_screen(active, new).links()
                    if item.kind == "table" and report:
                        check = Dataset(item.options(), new.sums(i + 1), report=report)
                        old = datasets.get(item.uid)
                        if old and old.rows.get():
                            check.load(old.rows.get())
                except ValueError as exc:
                    error.set_text(t(str(exc)))
                    return
                if try_update(new):
                    dialog.close()

            with ui.row():
                ui.button(
                    t("Add block", "Добавить блок")
                    if index is None
                    else t("Apply", "Применить"),
                    on_click=apply,
                ).props("no-caps")
                ui.button(t("Cancel"), on_click=dialog.close).props("flat no-caps")
        dialog.on("hide", dialog.delete)
        dialog.open()

    def line(i: int, item: Block) -> None:
        def drop(event: events.GenericEventArguments) -> None:
            start = event.args
            if (
                i < len(blocks)
                and blocks[i].uid == item.uid
                and type(start) is int
                and 0 <= start < len(blocks)
            ):
                moving = blocks[start]
                if moving.uid in canvas.group:
                    canvas.move_group(i + int(start < i), item.container_uid, item.uid)
                    return
                if moving.kind == "container" and item.container_uid:
                    return
                try:
                    if item.kind == "container" and moving.kind != "container":
                        update(
                            draft.place(start, item.uid).reorder(start, len(blocks) - 1)
                        )
                    else:
                        update(draft.place(start, item.container_uid).reorder(start, i))
                except ValueError as exc:
                    ui.notify(t(str(exc)), type="warning")

        with ui.element("div").classes("builder-line") as target:
            target.props(f'data-block="{item.uid}"')
            if item.container_uid:
                target.classes("nested-line")
            target.on(
                "dragover",
                js_handler="e => {e.preventDefault(); e.currentTarget.classList.add('drop-target')}",
            )
            target.on(
                "dragleave",
                js_handler="e => {if(!e.currentTarget.contains(e.relatedTarget)) e.currentTarget.classList.remove('drop-target')}",
            )
            target.on(
                "drop",
                drop,
                js_handler="""e => {
                e.preventDefault(); e.currentTarget.classList.remove('drop-target');
                const index = e.dataTransfer.getData('application/x-neskit-block');
                if (index !== '') emit(Number(index));
            }""",
            )
            ui.icon("drag_indicator", size="21px").classes("handle").props(
                'draggable="true"'
            ).on(
                "dragstart",
                js_handler=f"""e => {{
                    e.dataTransfer.effectAllowed = 'move';
                    e.dataTransfer.setData('application/x-neskit-block','{i}');
                    e.dataTransfer.setData('application/x-neskit-canvas','move:{item.uid}');
                }}""",
            )
            canvas.selection_button(item.uid, i + 1)
            edit_button = (
                ui.button(
                    canvas.aliases.get(item.uid) or item.label,
                    on_click=lambda: edit(item.kind, i),
                )
                .classes("edit-block")
                .props("flat no-caps")
                .tooltip(f"{t('Edit')} {t(TOOLS[item.kind][0])}")
            )
            with layers:
                canvas.layer_row(item, i + 1, edit_button)
            if item.kind == "formula":
                names = {b.uid: b.label for b in blocks}
                ui.icon("calculate").tooltip(
                    f" {item.value} ".join(names[uid] for uid in item.text_refs)
                )
            elif item.text_refs:
                names = {b.uid: b.label for b in blocks}
                ui.icon("data_object").tooltip(
                    t("Live text", "Живой текст")
                    + ": "
                    + ", ".join(names[uid] for uid in item.text_refs)
                )
            if item.when:
                ui.icon("visibility").tooltip(
                    t("Show when", "Показывать, когда")
                    + ": "
                    + condition_options(i)[item.when]
                )
            if item.change_uid:
                watched_label = next(
                    b.label for b in blocks if b.uid == item.change_uid
                )
                ui.icon("bolt").tooltip(
                    t("Also run on change", "При изменении поля") + ": " + watched_label
                )
            if item.guard:
                names = {b.uid: b.label for b in blocks}
                choices = condition_options(i)
                join = t(" OR ", " ИЛИ ") if item.guard == "any" else t(" AND ", " И ")
                ui.icon("call_split").tooltip(
                    t("If", "Если")
                    + ": "
                    + join.join(r.describe(names, choices) for r in item.checks)
                )
            if item.steps or item.message:
                ui.icon("playlist_play").tooltip(
                    t("Actions", "Действия") + f": {1 + len(item.steps)}"
                )
            if item.destination:
                ui.icon("link").tooltip(
                    t("Open page", "Перейти на страницу") + ": " + item.destination
                )
            elif item.source:
                relation = (
                    t("Target", "Назначение")
                    if item.kind in ("action", "form")
                    else t("Source", "Источник")
                )
                ui.icon("link").tooltip(f"{relation}: {blocks[item.source - 1].label}")
            elif item.linked_uid:
                owner, table = project.links()[item.linked_uid]
                ui.icon("link").tooltip(f"Source: {owner.name} / {table.label}")
            siblings = draft.children(item.container_uid)
            pos = siblings.index(i)
            ui.button(
                t("Up"), on_click=lambda: update(draft.reorder(i, siblings[pos - 1]))
            ).props(
                t(
                    'flat dense no-caps aria-label="Move up"',
                    'flat dense no-caps aria-label="Переместить вверх"',
                )
            ).classes("move-block").set_enabled(pos > 0)
            ui.button(
                t("Down"), on_click=lambda: update(draft.reorder(i, siblings[pos + 1]))
            ).props(
                t(
                    'flat dense no-caps aria-label="Move down"',
                    'flat dense no-caps aria-label="Переместить вниз"',
                )
            ).classes("move-block").set_enabled(pos + 1 < len(siblings))
            ui.button(
                icon="delete_outline",
                on_click=lambda: canvas.remove(i),
            ).props(
                t('flat dense aria-label="Remove"', 'flat dense aria-label="Удалить"')
            )

    with ui.dialog() as loader, ui.card().classes("ok-card w-full max-w-lg"):
        ui.label(t("Load draft")).classes("text-2xl")
        ui.context.client.request.state.ok_upload_client = ui.context.client.id
        pasted: ui.textarea
        message: ui.label
        upload: ui.upload

        async def upload_draft(event: events.UploadEventArguments) -> None:
            try:
                if event.file.size() > 32768:
                    raise ValueError("Draft exceeds 32 KiB")
                raw = (await event.file.read()).decode("utf-8-sig")
                restore(raw)
                pasted.set_value(raw)
                message.set_text("")
            except ValueError:
                pasted.set_value("")
                message.set_text("Invalid Neskit draft")
            finally:
                upload.reset()

        upload = (
            ui.upload(
                label=t("Upload draft.json", "Загрузить draft.json"),
                auto_upload=True,
                max_file_size=32768,
                on_upload=upload_draft,
                on_rejected=lambda: message.set_text("Choose a JSON file up to 32 KiB"),
            )
            .props('accept=".json" flat bordered')
            .classes("w-full")
        )
        pasted = (
            ui.textarea(t("Paste draft JSON", "Вставьте JSON макета"))
            .props("outlined maxlength=32768")
            .classes("w-full")
        )
        message = ui.label().classes("text-negative")

        def load() -> None:
            try:
                loaded = restore(pasted.value)
                load_project(loaded)
            except ValueError as exc:
                message.set_text(str(exc))
                return
            loader.close()
            message.set_text("")
            pasted.set_value("")

        ui.button(t("Restore draft", "Открыть макет"), on_click=load).props("no-caps")

    def assistant() -> None:
        from .assistant import open_assistant

        original, index = project, active

        def apply(content: Draft) -> bool:
            if project is not original or active != index:
                raise ValueError("The page changed. Reopen the assistant.")
            return change(project.with_screen(index, content), index)

        with dialog_host:
            open_assistant(draft, apply)

    with ui.row().classes("builder-nav w-full items-center"):
        ui.button(t("Skip to preview", "Перейти к предпросмотру")).classes(
            "builder-skip"
        ).props("no-caps").on(
            "click",
            js_handler="() => document.querySelector('.builder-preview').focus()",
        )
        ui.label("neskit").classes("builder-wordmark")
        ui.label("/").classes("ok-muted")
        ui.link(t("Workspace") if save else "Theme studio", "/")
        ui.space()
        ui.button(t("AI assistant", "ИИ-помощник"), on_click=assistant).props(
            "flat no-caps"
        ).classes("builder-ai")
        ui.button(t("Load draft"), on_click=loader.open).props("flat no-caps")
        ui.button(
            t("Save draft", "Сохранить макет"),
            on_click=lambda: ui.download.content(
                serialize(project).encode(), "draft.json", media_type="application/json"
            ),
        ).props("flat no-caps")
        ui.button(
            t("Download app.py", "Скачать app.py"),
            on_click=lambda: ui.download.content(
                python_source(project).encode(), "app.py", media_type="text/x-python"
            ),
        ).props("outline no-caps").classes("builder-download")
        if save is not None:
            with ui.dialog() as creator, ui.card().classes("ok-card w-full max-w-lg"):
                project_input = (
                    ui.input(t("Project name"))
                    .props("outlined maxlength=48 autofocus")
                    .classes("w-full")
                )
                ui.label(
                    t(
                        "Use 1–48 letters A–Z, digits, hyphens or underscores. Start with a letter or digit."
                    )
                ).classes("ok-muted")
                save_error = ui.label().classes("text-negative").props('role="alert"')
                project_input.on_value_change(lambda: save_error.set_text(""))

                def create() -> None:
                    assert save is not None
                    key = project_input.value.strip()
                    try:
                        created = save(key, project)
                        if created:
                            created.save_layers({}, collect_layers())
                    except (ValueError, OSError) as exc:
                        save_error.set_text(t(str(exc)))
                        project_input.run_method("focus")
                        return
                    creator.close()
                    ui.navigate.to(f"/#projects/{key}" if created else "/#projects")

                ui.button(t("Save project", "Сохранить проект"), on_click=create).props(
                    "no-caps"
                )
            ui.button(
                t("Save a copy" if revision else "Create project"),
                on_click=creator.open,
            ).props("no-caps")
    if project_history and revision:
        from .revisions import bundle

        project_name = project_history.directory.name
        with ui.row().classes("w-full items-center ok-soft p-3"):
            ui.label(project_name).classes("text-lg font-medium").style(
                "overflow-wrap:anywhere"
            )
            status = ui.label().classes("ok-muted").props('role="status"')
            ui.space()
            autosave = ui.switch(t("Autosave", "Автосохранение")).tooltip(
                t(
                    "Save each applied layout change as a revision",
                    "Сохранять каждое изменение макета как новую версию",
                )
            )
            ui.button(t("History", "История"), on_click=lambda: compare()).props(
                "flat no-caps"
            )
            ui.button(
                t("Export ZIP", "Экспорт ZIP"),
                on_click=lambda: ui.download.content(
                    bundle(project), f"{project_name}.zip", media_type="application/zip"
                ),
            ).props("flat no-caps").tooltip(
                t("Generated app and design only", "Только код и макет приложения")
            )
            ui.button(t("Save changes", "Сохранить изменения"), on_click=persist).props(
                "no-caps"
            ).tooltip(
                t(
                    "Restart a running app to load the new version",
                    "Перезапустите приложение, чтобы увидеть изменения",
                )
            )
    with ui.row().classes("builder-heading w-full items-center justify-between"):
        nk.title(t("App builder", "Конструктор приложений"))
        compact_examples = bool(revision) or example == "blank"
        if compact_examples:

            def toggle_examples() -> None:
                examples.set_visibility(not examples.visible)
                toggle.props(f'aria-expanded="{str(examples.visible).lower()}"')

            toggle = ui.button(
                t("Examples", "Примеры"), on_click=toggle_examples
            ).props("outline no-caps aria-expanded=false")
        with ui.row().classes("gap-2") as examples:
            if compact_examples:
                examples.set_visibility(False)
            ui.button(
                t("Studio pulse"),
                icon="grain",
                on_click=lambda: update(local_example(motion_draft())),
            ).props("outline no-caps")
            ui.button(
                t("API sales"),
                icon="cloud_download",
                on_click=lambda: update(local_example(api_draft())),
            ).props("outline no-caps").tooltip(
                "Try two offline JSON snapshots. Undo returns to your layout."
            )
            ui.button(
                t("Sales actions"),
                icon="touch_app",
                on_click=lambda: update(local_example(actions_draft())),
            ).props("outline no-caps").tooltip(
                "Try four buttons connected to a slider and chart. Undo returns to your layout."
            )
            ui.button(
                t("Order book"),
                icon="storage",
                on_click=lambda: update(local_example(orders_draft())),
            ).props("outline no-caps").tooltip(
                "Try an editable SQLite table and chart. Undo returns to your layout."
            )
            ui.button(
                t("Finance dashboard"),
                icon="insights",
                on_click=lambda: update(local_example(finance_draft())),
            ).props("outline no-caps").tooltip(
                "Load an editable example. Undo returns to your layout."
            )

    from .canvas import Canvas

    canvas = Canvas(
        draft, update, edit, lambda: history(undo, redo), lambda: history(redo, undo)
    )
    canvas.load_layers(page_layers.get("/", {}))
    canvas.layer_changed = layer_status
    icons = {
        "pixel_banner": "grain",
        "animated_metric": "numbers",
        "title": "title",
        "container": "dashboard_customize",
        "text": "notes",
        "badge": "local_offer",
        "text_input": "short_text",
        "form": "dynamic_form",
        "date_input": "calendar_today",
        "select": "list",
        "checkbox": "check_box",
        "switch": "toggle_on",
        "slider": "tune",
        "formula": "calculate",
        "progress": "linear_scale",
        "counter": "add_box",
        "action": "touch_app",
        "api": "cloud_download",
        "table": "table_chart",
        "sqlite": "storage",
        "chart": "bar_chart",
    }

    def page_dialog(mode: str) -> None:
        current = project.screens()[active]
        creating = mode != "Edit page"
        with (
            dialog_host,
            ui.dialog() as dialog,
            ui.card().classes("ok-card w-full max-w-md"),
        ):
            ui.label(t(mode)).classes("text-2xl")
            name = (
                ui.input(
                    t("Page name", "Название страницы"),
                    value="" if creating else current.name,
                )
                .props("outlined maxlength=40")
                .classes("w-full")
            )
            path = (
                ui.input(
                    t("Page path", "Адрес страницы"),
                    value="/" if creating else current.path,
                    placeholder="/sales",
                )
                .props("outlined maxlength=41")
                .classes("w-full")
            )
            if not creating and not active:
                path.disable()
            ui.label(
                t(
                    "Use a unique address like /plan. All pages share the theme.",
                    "Укажите уникальный адрес, например /plan. Тема общая для всех страниц.",
                )
            ).classes("ok-muted text-sm")
            error = ui.label().classes("text-negative").props('role="alert"')

            def submit() -> None:
                label = name.value.strip()
                route = path.value.strip()
                pages = list(project.pages)
                index = active
                try:
                    if creating:
                        if mode == "New page":
                            pages.append(Page(label, route, (Block("title", label),)))
                        else:
                            copies = draft.copies(list(range(len(current.blocks))))
                            pages.append(
                                replace(current, name=label, path=route, blocks=copies)
                            )
                        index = len(pages)
                        new = replace(project, pages=tuple(pages))
                    elif active:
                        pages[active - 1] = replace(current, name=label, path=route)
                        new = replace(project, pages=tuple(pages)).reroute(
                            current.path, route
                        )
                    else:
                        new = replace(project, home=label)
                except ValueError as exc:
                    error.set_text(str(exc))
                    return
                if change(new, index):
                    dialog.close()

            with ui.row():
                ui.button(
                    t("Create page", "Создать страницу")
                    if creating
                    else t("Apply page", "Сохранить страницу"),
                    on_click=submit,
                ).props("no-caps")
                ui.button(t("Cancel"), on_click=dialog.close).props("flat no-caps")
        dialog.on("hide", dialog.delete)
        dialog.open()

    def delete_page() -> None:
        if not active:
            return
        with dialog_host, ui.dialog() as dialog, ui.card().classes("ok-card"):
            ui.label(
                t(
                    f"Delete {project.screens()[active].name} and its blocks?",
                    f"Удалить страницу «{project.screens()[active].name}» со всеми блоками?",
                )
            )

            def remove() -> None:
                change(
                    replace(
                        project,
                        pages=project.pages[: active - 1] + project.pages[active:],
                    ),
                    active - 1,
                )
                dialog.close()

            with ui.row():
                ui.button(t("Delete page", "Удалить страницу"), on_click=remove).props(
                    "no-caps"
                )
                ui.button(t("Cancel"), on_click=dialog.close).props("flat no-caps")
        dialog.on("hide", dialog.delete)
        dialog.open()

    def visit(index: int, *, link: bool = False) -> None:
        if index != active:
            show(project, index)
            container = ".builder-preview" if link else ".builder-pages"
            preview.client.run_javascript(
                f"""requestAnimationFrame(() => {{
                    if (document.activeElement === document.body)
                        document.querySelector('{container} [aria-current="page"]')?.focus();
                }})"""
            )

    def page_entry(index: int, page: Page, *, link: bool = False) -> None:
        if link:
            anchor = ui.link(page.name).on(
                "click.prevent", lambda: visit(index, link=True)
            )
            if index == active:
                anchor.props('aria-current="page"')
        else:
            button = (
                ui.button(page.name, on_click=lambda: visit(index))
                .props("flat no-caps align=left")
                .classes("w-full")
                .tooltip(page.path)
            )
            if index == active:
                button.classes("current-page").props('aria-current="page"')

    def move_page(step: int) -> None:
        pages = list(project.pages)
        i = active - 1
        if i >= 0 and 0 <= i + step < len(pages):
            pages.insert(i + step, pages.pop(i))
            change(replace(project, pages=tuple(pages)), active + step)

    def render_pages() -> None:
        page_list.clear()
        with page_list:
            with ui.row().classes("w-full items-center justify-between"):
                ui.label(t("Pages", "Страницы")).classes("builder-caption")
                ui.button(icon="add", on_click=lambda: page_dialog("New page")).props(
                    f'flat dense aria-label="{t("New page")}"'
                ).tooltip(t("New page")).set_enabled(
                    len(project.screens()) < PAGE_LIMIT
                )
            for i, page in enumerate(project.screens()):
                page_entry(i, page)
            with ui.row().classes("page-actions gap-0"):
                ui.button(icon="edit", on_click=lambda: page_dialog("Edit page")).props(
                    f'flat dense aria-label="{t("Edit page")}"'
                ).tooltip(t("Edit page"))
                ui.button(
                    icon="content_copy", on_click=lambda: page_dialog("Duplicate page")
                ).props(f'flat dense aria-label="{t("Duplicate page")}"').tooltip(
                    t("Duplicate page")
                ).set_enabled(len(project.screens()) < PAGE_LIMIT)
                if active:
                    ui.button(t("Up"), on_click=lambda: move_page(-1)).props(
                        f'flat dense no-caps aria-label="{t("Move page up")}"'
                    ).tooltip(t("Move page up")).set_enabled(active > 1)
                    ui.button(t("Down"), on_click=lambda: move_page(1)).props(
                        f'flat dense no-caps aria-label="{t("Move page down")}"'
                    ).tooltip(t("Move page down")).set_enabled(
                        active < len(project.pages)
                    )
                    ui.button(icon="delete_outline", on_click=delete_page).props(
                        f'flat dense aria-label="{t("Remove page")}"'
                    ).tooltip(t("Remove page"))

    def tool(key: str) -> ui.button:
        label = t(TOOLS[key][0])
        return (
            ui.button(label, icon=icons[key], on_click=lambda: edit(key))
            .props(f'flat no-caps draggable="true" aria-label="{label}"')
            .on(
                "dragstart",
                js_handler=f"""e=>{{
            e.dataTransfer.effectAllowed='copy';
            e.dataTransfer.setData('application/x-neskit-canvas','tool:{key}');
        }}""",
            )
        )

    with ui.element("div").classes("builder-grid") as layout:
        if guided:
            layout.classes("first-app")
            examples.set_visibility(False)

            def open_editor() -> None:
                nonlocal guided
                guided = False
                guide.set_visibility(False)
                guide_return.set_visibility(False)
                layout.classes(remove="first-app")
                examples.set_visibility(True)
                source_panel.set_value(False)
                preview.client.run_javascript(
                    "document.querySelector('.builder-library input')?.focus()"
                )

            def rename() -> None:
                for i, block in enumerate(blocks):
                    if block.uid == "heading" and block.kind == "title":
                        edit("title", i)
                        return
                open_editor()

            def show_source() -> None:
                source_panel.set_value(True)
                source_panel.client.run_javascript(
                    "const header = document.querySelector('.first-source .q-item');"
                    "header.focus({preventScroll:true});header.scrollIntoView({block:'start'})"
                )

            with ui.column().classes("first-guide") as guide:
                ui.label(t("1. Make it yours", "1. Дайте приложению имя")).classes(
                    "guide-step"
                )
                ui.button(
                    t("Change heading", "Изменить заголовок"), on_click=rename
                ).props("outline no-caps").classes("guide-heading")
                ui.label(t("2. Try the counter", "2. Проверьте счётчик")).classes(
                    "guide-step"
                )
                ui.label(
                    t(
                        "Click Increment in the preview. The counter starts at zero each time the app opens.",
                        "Нажмите «Увеличить» в предпросмотре. При новом открытии приложения счётчик начнёт с нуля.",
                    )
                )
                ui.button(t("Go to counter", "К счётчику")).props("outline no-caps").on(
                    "click",
                    js_handler="""() => {
                        const canvas = document.querySelector('.builder-preview');
                        const target = canvas.querySelector('[data-uid="reading"] button') || canvas;
                        target.focus({preventScroll:true});
                        target.scrollIntoView({block:'center'});
                    }""",
                )
                ui.label(t("3. Take it with you", "3. Сохраните результат")).classes(
                    "guide-step"
                )
                ui.label(
                    t(
                        "Download app.py to keep the Python code.",
                        "Кнопка «Скачать app.py» сохранит код Python.",
                    )
                )
                ui.button(
                    t("View Python", "Посмотреть код"), on_click=show_source
                ).props("outline no-caps")
                if save is not None:
                    ui.label(
                        t(
                            "To run it locally, save the project, then select Start and Open app.",
                            "Для запуска сохраните проект, нажмите «Запустить», затем «Открыть приложение».",
                        )
                    )
                    ui.button(
                        t("Save to Workspace", "Сохранить в рабочей области"),
                        on_click=creator.open,
                    ).props("no-caps")
                ui.button(
                    t("Open full editor", "Открыть полный редактор"),
                    on_click=open_editor,
                ).props("flat no-caps")
        with ui.column().classes("builder-library w-full gap-3"):
            page_list = ui.column().classes("builder-pages w-full gap-1")

            def manage_data() -> None:
                from .data_manager import data_manager

                def configure(page: int, index: int | None) -> None:
                    visit(page)
                    edit("sqlite", index)

                with dialog_host:
                    data_manager(project, active, configure, project_history, revision)

            ui.button(
                t("Data manager", "Менеджер данных"),
                icon="storage",
                on_click=manage_data,
            ).props("outline no-caps").classes("w-full")
            ui.label(t("Add components", "Компоненты")).classes("builder-caption")
            if library is not None:
                from .components import library_dialog

                ui.button(
                    t("My components", "Мои компоненты"),
                    icon="widgets",
                    on_click=lambda: library_dialog(library, canvas),
                ).props("outline no-caps").classes("w-full")
            search = (
                ui.input(t("Find a component", "Найти компонент"))
                .props("outlined dense clearable")
                .classes("w-full")
            )
            with ui.element("div").classes("builder-tools"):
                tools = {f"{TOOLS[k][0]} {t(TOOLS[k][0])}": tool(k) for k in TOOLS}
            empty = ui.label(
                t("No matching components", "Компоненты не найдены")
            ).classes("ok-muted")
            empty.set_visibility(False)

            def filter_tools() -> None:
                term = (search.value or "").strip().casefold()
                for label, button in tools.items():
                    button.set_visibility(term in label.casefold())
                empty.set_visibility(
                    not any(term in label.casefold() for label in tools)
                )

            search.on_value_change(filter_tools)
        with ui.column().classes("builder-editor w-full"):
            ui.label(t("Page settings", "Настройки страницы")).classes(
                "builder-caption"
            )
            with ui.element("div").classes("builder-settings"):
                columns = ui.select(
                    [1, 2, 3], label=t("Columns", "Колонки"), value=draft.columns
                ).props("dense outlined")
                theme = ui.select(
                    list(PRESETS), label=t("Theme", "Тема"), value=draft.theme
                ).props("dense outlined")

                def settings() -> None:
                    if not changing:
                        update(
                            replace(
                                draft,
                                columns=columns.value,
                                theme=theme.value,
                                custom_theme=draft.custom_theme
                                if theme.value == draft.theme
                                else None,
                            )
                        )

                columns.on_value_change(settings)
                theme.on_value_change(settings)

            def apply_theme(value: nk.Theme | None) -> bool:
                return change(replace(project, custom_theme=value), active)

            def edit_theme() -> None:
                with dialog_host:
                    theme_dialog(
                        project.base_theme(),
                        project.custom_theme,
                        paint_theme,
                        apply_theme,
                    )

            with ui.row().classes("theme-buttons w-full gap-2"):
                designer = (
                    ui.button(
                        t("Design theme", "Настроить тему"),
                        icon="palette",
                        on_click=edit_theme,
                    )
                    .props("outline no-caps")
                    .classes("grow")
                )
                if themes is not None:
                    from .theme_library import theme_gallery

                    def open_themes() -> None:
                        with dialog_host:
                            theme_gallery(
                                themes,
                                project.custom_theme or project.base_theme(),
                                apply_theme,
                            )

                    ui.button(t("My themes", "Мои темы"), on_click=open_themes).props(
                        "outline no-caps"
                    ).classes("grow")

            def change_language() -> None:
                if not changing and language.value != project.language:
                    change(replace(project, language=language.value), active)

            language = (
                ui.select(
                    {"en": "English", "ru": "Русский"},
                    value=project.language,
                    label=t("App language", "Язык приложения"),
                )
                .props("dense outlined")
                .classes("w-full")
            )
            language.on_value_change(change_language)
            with ui.expansion(t("Layers", "Слои"), icon="layers").classes("w-full"):
                ui.label(
                    t(
                        "Editor only · saved with the project",
                        "Только в редакторе · сохраняется с проектом",
                    )
                ).classes("ok-muted text-sm")
                layer_search = (
                    ui.input(
                        t("Find a layer", "Найти слой"),
                        on_change=lambda e: canvas.filter_layers(e.value or ""),
                    )
                    .props("outlined dense clearable maxlength=80")
                    .classes("w-full")
                )
                layers = ui.column().classes("w-full gap-2")
                canvas.layer_empty = (
                    ui.label(t("No matching layers", "Слои не найдены"))
                    .classes("ok-muted text-sm")
                    .props('role="status"')
                )
            inspector = ui.column().classes("builder-inspect w-full gap-3")
            with ui.row().classes("w-full items-center gap-1"):
                count = ui.label().classes("builder-caption mr-auto")
                back = ui.button(
                    t("Undo", "Отменить"), on_click=lambda: history(undo, redo)
                ).props("flat no-caps")
                forward = ui.button(
                    t("Redo", "Повторить"), on_click=lambda: history(redo, undo)
                ).props("flat no-caps")
            outline = ui.column().classes("builder-list w-full gap-0")
            ui.label(
                t(
                    "Shift-click blocks or use the selection buttons here. Drag a handle to move the selection.",
                    "Выделите блоки через Shift + клик или кнопками в списке. Перетащите выделение за маркер.",
                )
            ).classes("ok-muted text-sm")
            with ui.expansion(
                t("Canvas shortcuts", "Горячие клавиши"), icon="keyboard"
            ).classes("w-full"):
                ui.label(
                    t(
                        "⌘ / Ctrl + D · Duplicate\n⌘ / Ctrl + Z · Undo\n⌘ / Ctrl + Shift + Z · Redo\nEnter · Edit\nDelete · Remove\nEsc · Deselect",
                        "⌘ / Ctrl + D · Дублировать\n⌘ / Ctrl + Z · Отменить\n⌘ / Ctrl + Shift + Z · Повторить\nEnter · Изменить\nDelete · Удалить\nEsc · Снять выделение",
                    )
                ).style("white-space:pre-line;line-height:1.9")
            ui.button(
                t("Clear all", "Очистить всё"),
                on_click=lambda: update(replace(draft, blocks=())),
            ).props("flat no-caps")
        with ui.column().classes("builder-stage") as stage:

            def toggle_width() -> None:
                wide = "wide-preview" not in layout.classes
                layout.classes(
                    add="wide-preview" if wide else None,
                    remove=None if wide else "wide-preview",
                )
                resize.set_text(t("Show editor" if wide else "Full width"))
                resize.props(f'aria-pressed="{str(wide).lower()}"')

            with ui.row().classes(
                "builder-toolbar w-full items-center justify-between"
            ):
                ui.label(t("Live preview")).classes("builder-caption")

                def restore_visibility() -> None:
                    for target, shown in draft.visibility_targets().items():
                        canvas.frames[blocks[target - 1].uid].set_visibility(shown)

                reset_visibility = ui.button(
                    t("Reset visibility", "Сбросить видимость"),
                    on_click=restore_visibility,
                ).props("flat no-caps")

                def device(mode: str) -> None:
                    canvas.set_device(mode)
                    stage.classes(remove="phone tablet desktop", add=mode)
                    for key, control in devices.items():
                        control.props(f'aria-pressed="{str(key == mode).lower()}"')

                def screen(key: str, icon: str) -> ui.button:
                    name = {
                        "desktop": t("Desktop preview", "Предпросмотр на компьютере"),
                        "tablet": t("Tablet preview", "Предпросмотр на планшете"),
                        "phone": t("Phone preview", "Предпросмотр на телефоне"),
                    }[key]
                    return (
                        ui.button(icon=icon, on_click=lambda: device(key))
                        .props(f'flat aria-label="{name}"')
                        .tooltip(name)
                    )

                with ui.button_group().props("flat"):
                    devices = {
                        key: screen(key, icon)
                        for key, icon in [
                            ("desktop", "desktop_windows"),
                            ("tablet", "tablet_mac"),
                            ("phone", "smartphone"),
                        ]
                    }
                device("desktop")
                ui.switch(
                    t("Snap", "Привязка"),
                    on_change=lambda e: stage.classes(
                        add="snap-grid" if e.value else None,
                        remove=None if e.value else "snap-grid",
                    ),
                ).tooltip(
                    t(
                        "Width 5% · height 8 px · hold Alt for free sizing",
                        "Ширина 5% · высота 8 px · удерживайте Alt для свободного размера",
                    )
                )
                resize = ui.button(t("Full width"), on_click=toggle_width).props(
                    "flat no-caps"
                )
            ui.button(t("Back to project actions", "К действиям проекта")).classes(
                "builder-skip"
            ).props("no-caps").on(
                "click",
                js_handler="() => document.querySelector('.builder-nav a').focus()",
            )
            preview = ui.column().classes("builder-preview nk-preview")
            canvas.attach(layout, preview, outline, inspector)
            if guided:
                guide_return = (
                    ui.button(t("Back to steps", "Вернуться к шагам"))
                    .props("flat no-caps")
                    .on(
                        "click",
                        js_handler="() => document.querySelector('.guide-heading').focus()",
                    )
                )
            with ui.expansion(
                t("Python source", "Код Python"), icon="code", value=guided
            ).classes("w-full bg-white") as source_panel:
                if guided:
                    source_panel.classes("first-source")
                code = ui.code(language="python").classes("w-full")

    def paint_theme(value: nk.Theme | None) -> None:
        preset = value or project.base_theme()
        preview.classes(
            remove="nk-light nk-dark nk-system custom-theme",
            add=f"nk-{preset.mode}" + (" custom-theme" if value else ""),
        )
        preview.style(replace=preset._tokens() + preset._overrides())
        for element in preview.descendants():
            if isinstance(
                element,
                (
                    ui.input,
                    ui.select,
                    ui.checkbox,
                    ui.switch,
                    ui.slider,
                    ui.table,
                    ui.upload,
                    ui.linear_progress,
                ),
            ):
                if preset.mode == "dark":
                    element.props("dark")
                else:
                    element.props(remove="dark")

    def refresh() -> None:
        nonlocal changing, datasets
        if guided and not any(b.uid == "heading" and b.kind == "title" for b in blocks):
            open_editor()
        render_pages()
        changing = True
        try:
            language.set_value(project.language)
            columns.set_value(draft.columns)
            theme.set_value(draft.theme)
        finally:
            changing = False
        designer.set_text(
            t("Edit custom theme", "Изменить свою тему")
            if project.custom_theme
            else t("Design theme", "Настроить тему")
        )
        back.set_enabled(bool(undo))
        forward.set_enabled(bool(redo))
        count.set_text(f"{t('Layout', 'Макет')} · {len(blocks)}/{LIMIT}")
        style_only = canvas.reset(draft)
        reset_visibility.set_visibility(bool(draft.visibility_targets()))
        if not style_only:
            outline.clear()
            layers.clear()
            preview.clear()
            with outline:
                for i in draft.children():
                    line(i, blocks[i])
                    for child in draft.children(blocks[i].uid):
                        line(child, blocks[child])
            with preview:
                if project.pages:
                    with (
                        ui.row()
                        .classes("page-links w-full")
                        .props('role="navigation" aria-label="Pages"')
                    ):
                        for i, page in enumerate(project.screens()):
                            page_entry(i, page, link=True)
                if not blocks:
                    ui.label(
                        t(
                            "Add a component to get started.",
                            "Добавьте первый компонент.",
                        )
                    ).classes("ok-muted")
                datasets = draft.render(
                    datasets,
                    canvas.decorate,
                    links=project.links(),
                    page_data=page_data,
                    navigate=lambda path: visit(
                        next(
                            j for j, p in enumerate(project.screens()) if p.path == path
                        ),
                        link=True,
                    ),
                )
        canvas.sync_layers()
        canvas.filter_layers(layer_search.value or "")
        canvas.select(canvas.selected)
        paint_theme(project.custom_theme)
        code.set_content(python_source(project))
        if revision:
            layer_status()
            if autosave and autosave.value and project != saved:
                persist()

    refresh()
    if not revision and ui.context.client.request.query_params.get("assistant") == "1":
        assistant()
