"""Editable form controls for the block inspector."""

from collections.abc import Callable
from dataclasses import dataclass

from nicegui import ui

from .forms import Field, FormSpec
from .i18n import t


@dataclass(eq=False)
class _Row:
    panel: ui.column
    title: ui.label
    label: ui.input
    up: ui.button
    down: ui.button
    remove: ui.button
    read: Callable[[], Field]


def form_editor(initial: FormSpec) -> Callable[[], FormSpec]:
    rows: list[_Row] = []
    field_title = t("Field", "Поле")
    kinds = {
        "text": t("Text", "Текст"),
        "email": t("Email", "Электронная почта"),
        "number": t("Number", "Число"),
    }

    def text(label: str, value: str, limit: int) -> ui.input:
        return (
            ui.input(label, value=value)
            .props(f"outlined dense maxlength={2 * limit}")
            .classes("w-full")
        )

    def refresh() -> None:
        for i, row in enumerate(rows):
            title = f"{field_title} {i + 1}"
            row.title.set_text(title)
            row.panel.props(f'aria-label="{title}"')
            row.up.set_enabled(i > 0)
            row.down.set_enabled(i + 1 < len(rows))
            row.remove.set_enabled(len(rows) > 1)
        add.set_enabled(len(rows) < 8)

    def control(icon: str, name: str, action: Callable[[], None]) -> ui.button:
        return (
            ui.button(icon=icon, on_click=action)
            .props(f'flat aria-label="{name}"')
            .tooltip(name)
        )

    def append(field: Field) -> None:
        def move(delta: int) -> None:
            if row not in rows:
                return
            target = rows.index(row) + delta
            if 0 <= target < len(rows):
                rows.remove(row)
                rows.insert(target, row)
                panel.move(container, target)
                refresh()
                label.run_method("focus")

        def remove() -> None:
            if len(rows) > 1 and row in rows:
                i = rows.index(row)
                rows.pop(i)
                with container:
                    panel.delete()
                    refresh()
                    rows[min(i, len(rows) - 1)].label.run_method("focus")

        with (
            container,
            ui.column().classes(
                "form-field w-full gap-2 border rounded-lg p-3"
            ) as panel,
        ):
            panel.props('role="group"')
            with ui.row().classes("w-full items-center gap-1"):
                title = ui.label().classes("grow text-weight-medium")
                up = control(
                    "keyboard_arrow_up",
                    t("Move field up", "Поле выше"),
                    lambda: move(-1),
                )
                down = control(
                    "keyboard_arrow_down",
                    t("Move field down", "Поле ниже"),
                    lambda: move(1),
                )
                delete = control("delete", t("Remove field", "Удалить поле"), remove)
            label = text(t("Field label", "Название поля"), field.label, 64)
            kind = (
                ui.select(kinds, label=t("Field type", "Тип поля"), value=field.kind)
                .props("outlined dense")
                .classes("w-full")
            )
            required = ui.checkbox(t("Required", "Обязательное"), value=field.required)
            hint = text(t("Hint", "Подсказка"), field.hint, 120)
            default = text(t("Default value", "По умолчанию"), field.default, 160)
            with ui.row().classes("form-lengths w-full gap-2"):
                minimum = ui.input(
                    t("Min length", "Мин. длина"), value=str(field.min_length)
                ).props("outlined dense inputmode=numeric")
                maximum = ui.input(
                    t("Max length", "Макс. длина"), value=str(field.max_length)
                ).props("outlined dense inputmode=numeric")

        def read_field() -> Field:
            if not all(
                c.value.isdecimal() and len(c.value) <= 4 for c in (minimum, maximum)
            ):
                raise ValueError(
                    t("Enter whole numbers for lengths.", "Введите длину целым числом.")
                )
            return Field(
                label.value,
                required=required.value,
                max_length=int(maximum.value),
                hint=hint.value,
                default=default.value,
                min_length=int(minimum.value),
                kind=kind.value,
            )

        row = _Row(panel, title, label, up, down, delete, read_field)
        rows.append(row)

    def add_field() -> None:
        if len(rows) < 8:
            used = {r.label.value.strip().casefold() for r in rows}
            number = len(rows) + 1
            while (name := f"{t('Field', 'Поле')} {number}").casefold() in used:
                number += 1
            append(Field(name))
            refresh()
            rows[-1].label.run_method("focus")

    container = ui.column().classes("w-full gap-2")
    add = ui.button(t("Add field", "Добавить поле"), on_click=add_field).props(
        "no-caps"
    )
    button = text(t("Button text", "Текст кнопки"), initial.button, 48)
    success = text(t("Success message", "Сообщение об успехе"), initial.success, 160)
    for field in initial.fields:
        append(field)
    refresh()

    def read() -> FormSpec:
        return FormSpec(tuple(row.read() for row in rows), button.value, success.value)

    return read
