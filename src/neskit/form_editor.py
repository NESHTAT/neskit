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
    column: ui.select
    values: Callable[[], tuple[str, ...]]
    rules: tuple[ui.select, ui.select]
    required: ui.checkbox

    def depends_on(self, other: "_Row") -> bool:
        return any(
            rule.value and rule.value.startswith(f"{other.panel.id}:")
            for rule in self.rules
        )


def form_editor(
    initial: FormSpec,
    targets: dict[int, tuple[str, dict[str, str]]],
    source: int,
    columns: tuple[str, ...],
) -> Callable[[], tuple[FormSpec, int, tuple[str, ...]]]:
    rows: list[_Row] = []
    field_title = t("Field", "Поле")
    kinds = {
        "text": t("Text", "Текст"),
        "email": t("Email", "Электронная почта"),
        "number": t("Number", "Число"),
        "select": t("Select", "Список"),
        "date": t("Date", "Дата"),
        "checkbox": t("Checkbox", "Флажок"),
        "switch": t("Switch", "Переключатель"),
        "textarea": t("Multiline text", "Многострочный текст"),
    }

    def text(label: str, value: str, limit: int) -> ui.input:
        return (
            ui.input(label, value=value)
            .props(f"outlined dense maxlength={2 * limit}")
            .classes("w-full")
        )

    def map_columns(reset: bool = False) -> None:
        schema = targets[table.value][1] if table.value else {}
        options = {name: f"{name} · {kind}" for name, kind in schema.items()}
        available = list(schema)
        mapped = {}
        for row in rows:
            if not reset and row.column.value in schema:
                mapped[row] = row.column.value
                if row.column.value in available:
                    available.remove(row.column.value)
        for row in rows:
            if row not in mapped:
                key = row.label.value.strip().casefold()
                for name in available:
                    if name.casefold() == key:
                        mapped[row] = name
                        available.remove(name)
                        break
        remaining = iter(available)
        for row in rows:
            value = mapped[row] if row in mapped else next(remaining, None)
            row.column.set_options(options, value=value)
            row.column.set_visibility(bool(table.value))
        info.set_visibility(bool(table.value))
        refresh()

    def refresh() -> None:
        choices: dict[str, str] = {}
        for i, row in enumerate(rows):
            title = f"{field_title} {i + 1}"
            row.title.set_text(title)
            row.panel.props(f'aria-label="{title}"')
            row.up.set_enabled(i > 0 and not row.depends_on(rows[i - 1]))
            row.down.set_enabled(i + 1 < len(rows) and not rows[i + 1].depends_on(row))
            row.remove.set_enabled(
                len(rows) > 1 and not any(r.depends_on(row) for r in rows)
            )
            row.required.set_enabled(not row.rules[1].value)
            for rule in row.rules:
                options = choices.copy()
                if rule.value and rule.value not in options:
                    options[rule.value] = t("Invalid condition", "Неверное условие")
                rule.set_options(options, value=rule.value)
                rule.set_visibility(
                    bool(rule.value) or (not table.value and bool(options))
                )
            for value in row.values():
                choices[f"{row.panel.id}:{value}"] = (
                    f"{i + 1} · {row.label.value} = {value}"
                )
        add.set_enabled(len(rows) < 8)

    def control(icon: str, name: str, action: Callable[[], None]) -> ui.button:
        return (
            ui.button(icon=icon, on_click=action)
            .props(f'flat aria-label="{name}"')
            .tooltip(name)
        )

    def append(field: Field, saved: str = "") -> None:
        def move(delta: int) -> None:
            if row not in rows or not (up if delta < 0 else down).enabled:
                return
            target = rows.index(row) + delta
            if 0 <= target < len(rows):
                rows.remove(row)
                rows.insert(target, row)
                panel.move(container, target)
                refresh()
                label.run_method("focus")

        def remove() -> None:
            if delete.enabled and len(rows) > 1 and row in rows:
                i = rows.index(row)
                rows.pop(i)
                map_columns()
                with container:
                    panel.delete()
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
            column = (
                ui.select(
                    [saved] if saved else [],
                    value=saved or None,
                    label=t("Table column", "Столбец таблицы"),
                )
                .props("outlined dense")
                .classes("w-full")
            )
            kind = (
                ui.select(kinds, label=t("Field type", "Тип поля"), value=field.kind)
                .props("outlined dense")
                .classes("w-full")
            )
            required = ui.checkbox(t("Required", "Обязательное"), value=field.required)

            def condition(name: str, saved_rule: tuple[int, str] | None) -> ui.select:
                key = None
                if saved_rule:
                    position, expected = saved_rule
                    key = f"{rows[position - 1].panel.id}:{expected}"
                return (
                    ui.select({key: key} if key else {}, label=name, value=key)
                    .props("outlined dense clearable")
                    .classes("w-full min-w-0")
                )

            show = condition(t("Show if", "Показать, если"), field.visible_when)
            require = condition(
                t("Require if", "Обязательно, если"), field.required_when
            )
            hint = text(t("Hint", "Подсказка"), field.hint, 120)
            settings = ui.column().classes("w-full gap-2")
            with ui.row().classes("form-lengths w-full gap-2") as lengths:
                minimum = ui.input(
                    t("Min length", "Мин. длина"), value=str(field.min_length)
                ).props("outlined dense inputmode=numeric")
                maximum = ui.input(
                    t("Max length", "Макс. длина"), value=str(field.max_length)
                ).props("outlined dense inputmode=numeric")

        default: ui.input | ui.textarea | ui.select | ui.checkbox
        variants: ui.textarea | None = None

        def options() -> tuple[str, ...]:
            return (
                tuple(s.strip() for s in variants.value.splitlines())
                if variants
                else ()
            )

        def update_choices() -> None:
            if not isinstance(default, ui.select):
                return
            items = list(dict.fromkeys(filter(bool, options())))[:24]
            value = default.value if default.value in items else None
            default.set_options(items, value=value)
            refresh()

        def configure(initial: bool = False) -> None:
            nonlocal default, variants
            value = field.default if initial else ""
            lengths.set_visibility(
                kind.value in ("text", "textarea", "email", "number")
            )
            if not lengths.visible and not initial:
                minimum.set_value("0")
                maximum.set_value("256")
            settings.clear()
            variants = None
            name = t("Default value", "По умолчанию")
            with settings:
                if kind.value == "select":
                    items = list(field.options) if initial else []
                    variants = (
                        ui.textarea(
                            t(
                                "Options (one per line)",
                                "Варианты (по одному на строку)",
                            ),
                            value="\n".join(items),
                        )
                        .props("outlined dense rows=3 maxlength=3900")
                        .classes("w-full")
                    )
                    default = ui.select(items, label=name, value=value or None)
                    default.props("clearable")
                    variants.on_value_change(update_choices)
                elif kind.value in ("checkbox", "switch"):
                    default = ui.checkbox(name, value=value == "true")
                    return
                elif kind.value == "textarea":
                    default = ui.textarea(name, value=value).props(
                        "rows=3 maxlength=320"
                    )
                elif kind.value == "date":
                    default = ui.input(name, value=value).props("type=date stack-label")
                else:
                    default = text(name, value, 160)
                    return
                default.props("outlined dense").classes("w-full")

        configure(True)
        kind.on_value_change(lambda: configure())
        kind.on_value_change(refresh)
        label.on_value_change(refresh)
        show.on_value_change(refresh)
        require.on_value_change(refresh)

        def values() -> tuple[str, ...]:
            if kind.value in ("checkbox", "switch"):
                return ("true", "false")
            return tuple(dict.fromkeys(filter(bool, options())))[:24]

        def read_rule(rule: ui.select) -> tuple[int, str] | None:
            if not rule.value:
                return None
            uid, _, value = rule.value.partition(":")
            for position, prior in enumerate(rows[: rows.index(row)], 1):
                if str(prior.panel.id) == uid and value in prior.values():
                    return position, value
            raise ValueError(t("Invalid condition", "Неверное условие"))

        def read_field() -> Field:
            items = options() if kind.value == "select" else ()
            value = default.value or ""
            if kind.value in ("checkbox", "switch"):
                value = "true" if default.value else "false"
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
                default=value,
                options=items,
                min_length=int(minimum.value),
                kind=kind.value,
                visible_when=read_rule(show),
                required_when=read_rule(require),
            )

        row = _Row(
            panel,
            title,
            label,
            up,
            down,
            delete,
            read_field,
            column,
            values,
            (show, require),
            required,
        )
        rows.append(row)

    def add_field() -> None:
        if len(rows) < 8:
            used = {r.label.value.strip().casefold() for r in rows}
            number = len(rows) + 1
            while (name := f"{t('Field', 'Поле')} {number}").casefold() in used:
                number += 1
            append(Field(name))
            map_columns()
            rows[-1].label.run_method("focus")

    choices = {0: t("Do not save", "Не сохранять")}
    choices.update({i: title for i, (title, _) in targets.items()})
    table = (
        ui.select(
            choices,
            value=source,
            label=t("Save to table", "Сохранять в таблицу"),
            on_change=lambda: map_columns(reset=True),
        )
        .props("outlined dense")
        .classes("w-full")
    )
    if not targets:
        ui.label(
            t(
                "Add an independent SQLite table on this page to save responses.",
                "Чтобы сохранять ответы, добавьте на страницу независимую таблицу SQLite.",
            )
        ).classes("ok-muted text-sm")
    info = ui.label(
        t(
            "Map one required field per column. The canvas uses test records; the app saves to SQLite. Success restores defaults.",
            "Для каждого столбца выберите одно обязательное поле. На холсте записи тестовые, в приложении сохраняются в SQLite. После записи поля вернутся к начальным значениям.",
        )
    ).classes("ok-muted text-sm")
    container = ui.column().classes("w-full gap-2")
    add = ui.button(t("Add field", "Добавить поле"), on_click=add_field).props(
        "no-caps"
    )
    button = text(t("Button text", "Текст кнопки"), initial.button, 48)
    success = text(t("Success message", "Сообщение об успехе"), initial.success, 160)
    for i, field in enumerate(initial.fields):
        append(field, columns[i] if i < len(columns) else "")
    map_columns()

    def read() -> tuple[FormSpec, int, tuple[str, ...]]:
        spec = FormSpec(tuple(row.read() for row in rows), button.value, success.value)
        names = tuple(row.column.value or "" for row in rows) if table.value else ()
        return spec, table.value, names

    return read
