"""Declarative button checks shared by the canvas and Python exporter."""

import operator
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from nicegui import ui

from .i18n import t

if TYPE_CHECKING:
    from .builder import Block

COUNTERS = ("counter", "animated_metric")
SOURCES = ("slider", "progress", *COUNTERS)
CONDITION_INPUTS = ("switch", "checkbox", "text_input")
STRINGS = ("text_input", "select")
COMPARISONS = {
    "==": operator.eq,
    "!=": operator.ne,
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
}
LIMIT = 4


@dataclass(frozen=True)
class Rule:
    field: str
    op: str
    value: str | int = ""
    other: str = ""

    def __post_init__(self) -> None:
        if (
            not all(isinstance(s, str) for s in (self.field, self.op, self.other))
            or not self.field
            or self.op not in ("on", "off", *COMPARISONS)
            or not (
                type(self.value) is int
                and 0 <= self.value <= 999999999
                or isinstance(self.value, str)
                and len(self.value) <= 160
                and self.value.isprintable()
            )
            or (self.other and (self.other == self.field or self.value != ""))
            or (self.op in ("on", "off") and (self.other or self.value != ""))
        ):
            raise ValueError("Invalid button condition.")

    def validate(self, fields: dict[str, "Block"]) -> None:
        left = fields.get(self.field)
        right = fields.get(self.other)
        if not left or (self.other and not right):
            raise ValueError("Choose compatible fields on this page.")
        if self.op in ("on", "off"):
            valid = left.kind in CONDITION_INPUTS
        elif left.kind in SOURCES:
            valid = right.kind in SOURCES if right else type(self.value) is int
        elif left.kind in STRINGS and self.op in ("==", "!="):
            valid = right.kind in STRINGS if right else isinstance(self.value, str)
        else:
            valid = False
        if not valid:
            raise ValueError("Choose compatible fields on this page.")

    def matches(self, get: Callable[[str], str | int]) -> bool:
        left = get(self.field)
        if self.op in ("on", "off"):
            return bool(left.strip() if isinstance(left, str) else left) == (
                self.op == "on"
            )
        return COMPARISONS[self.op](left, get(self.other) if self.other else self.value)

    def describe(self, names: dict[str, str], options: dict[str, str]) -> str:
        if self.op in ("on", "off"):
            return options[f"{self.op}:{self.field}"]
        right = names[self.other] if self.other else repr(self.value)
        return f"{names[self.field]} {self.op} {right}"

    def source(self, variables: dict[str, str], text_fields: set[str]) -> str:
        left = f"{variables[self.field]}.get()"
        if self.op in ("on", "off"):
            if self.field in text_fields:
                left += ".strip()"
            return ("not " if self.op == "off" else "") + left
        right = f"{variables[self.other]}.get()" if self.other else repr(self.value)
        return f"{left} {self.op} {right}"


def rule_editor(
    blocks: tuple["Block", ...],
    options: dict[str, str],
    existing: "Block | None",
) -> tuple[ui.select, Callable[[], tuple[str, tuple[Rule, ...]]]]:
    fields = {b.uid: b for b in blocks}
    names = {b.uid: f"{i} · {b.label}" for i, b in enumerate(blocks, 1)}
    for uid, block in fields.items():
        if block.kind in (*SOURCES, *STRINGS):
            options["compare:" + uid] = names[uid] + " — " + t("compare", "сравнить")
    saved = existing.checks if existing else ()
    extra: list[Callable[[], Rule]] = []

    def row(rule: Rule | None, first: bool) -> tuple[ui.select, Callable[[], Rule]]:
        initial = ""
        if rule:
            mode = rule.op if rule.op in ("on", "off") else "compare"
            initial = f"{mode}:{rule.field}"
        elif not first:
            initial = next(key for key in options if key)
        with ui.column().classes("w-full gap-2 condition-row") as card:
            with ui.row().classes("w-full items-center no-wrap gap-1"):
                field = (
                    ui.select(
                        options if first else {k: v for k, v in options.items() if k},
                        label=t("If", "Если") if first else t("Condition", "Условие"),
                        value=initial,
                    )
                    .props("outlined")
                    .classes("grow min-w-0")
                )
                if not first:

                    def remove() -> None:
                        extra.remove(read)
                        card.delete()
                        refresh()

                    ui.button(icon="delete_outline", on_click=remove).props(
                        f'flat round aria-label="{t("Remove condition", "Удалить условие")}"'
                    )
            with ui.column().classes("w-full gap-2") as comparison:
                op = (
                    ui.select(
                        list(COMPARISONS),
                        label=t("Comparison", "Сравнение"),
                        value=rule.op if rule and rule.op in COMPARISONS else "==",
                    )
                    .props("outlined dense")
                    .classes("w-full")
                )
                other = (
                    ui.select(
                        {"": t("Constant", "Значение"), **names},
                        label=t("Compare with", "Сравнить с"),
                        value=rule.other if rule else "",
                    )
                    .props("outlined dense")
                    .classes("w-full")
                )
                literal = (
                    ui.input(
                        t("Comparison value", "Значение для сравнения"),
                        value=str(rule.value) if rule else "",
                    )
                    .props("outlined dense maxlength=160")
                    .classes("w-full")
                )
                literal.bind_visibility_from(other, "value", backward=lambda v: not v)

            def configure() -> None:
                mode, _, uid = field.value.partition(":")
                comparison.set_visibility(mode == "compare")
                if mode != "compare":
                    return
                numeric = fields[uid].kind in SOURCES
                kinds = SOURCES if numeric else STRINGS
                choices = list(COMPARISONS) if numeric else ["==", "!="]
                op.set_options(choices, value=op.value if op.value in choices else "==")
                peers = {
                    "": t("Constant", "Значение"),
                    **{
                        k: v
                        for k, v in names.items()
                        if k != uid and fields[k].kind in kinds
                    },
                }
                other.set_options(
                    peers, value=other.value if other.value in peers else ""
                )
                other.set_visibility(len(peers) > 1)

            def read() -> Rule:
                mode, _, uid = field.value.partition(":")
                if mode != "compare":
                    return Rule(uid, mode)
                if other.value:
                    return Rule(uid, op.value, other=other.value)
                if fields[uid].kind in SOURCES:
                    if not re.fullmatch(r"[0-9]{1,9}", literal.value.strip()):
                        raise ValueError("Enter a whole number from 0 to 999999999.")
                    return Rule(uid, op.value, int(literal.value))
                return Rule(uid, op.value, literal.value)

            field.on_value_change(configure)
            configure()
            return field, read

    primary, read_first = row(saved[0] if saved else None, True)
    with ui.column().classes("w-full gap-2") as panel:
        join = (
            ui.select(
                {"all": t("AND", "И"), "any": t("OR", "ИЛИ")},
                label=t("Combine conditions", "Объединить условия"),
                value="any" if existing and existing.guard == "any" else "all",
            )
            .props("outlined dense")
            .classes("w-full")
        )
        rows = ui.column().classes("w-full gap-2")

        def refresh() -> None:
            join.set_visibility(bool(extra))
            add.set_enabled(len(extra) < LIMIT - 1)

        def append(rule: Rule | None = None) -> None:
            if len(extra) < LIMIT - 1:
                with rows:
                    extra.append(row(rule, False)[1])
                refresh()

        add = ui.button(
            t("Add condition", "Добавить условие"),
            icon="add",
            on_click=lambda: append(),
        ).props("flat no-caps")
        for rule in saved[1:]:
            append(rule)
        refresh()
    panel.bind_visibility_from(primary, "value", backward=bool)

    def result() -> tuple[str, tuple[Rule, ...]]:
        if not primary.value:
            return "", ()
        if not extra and not primary.value.startswith("compare:"):
            return primary.value, ()
        return join.value if extra else "all", (
            read_first(),
            *(read() for read in extra),
        )

    return primary, result
