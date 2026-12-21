"""Map a bounded CSV or XLSX file to a saved standalone SQLite table."""

import asyncio
import sqlite3
from collections.abc import Callable
from decimal import Decimal

from nicegui import events, ui

from .data import read_csv
from .formats import MAX_INPUT, Cell, Records, read_xlsx, records
from .i18n import t
from .records_table import TYPES, RecordsTable, parse
from .storage import Conflict, ImportIssue, ImportPlan


def read_file(filename: str, data: bytes) -> Records:
    ext = filename.rpartition(".")[2].lower()
    if ext == "csv":
        rows = records(read_csv(data))
    elif ext == "xlsx":
        rows = read_xlsx(data)
    else:
        raise ValueError
    if not 1 <= len(rows) <= 500:
        raise ValueError
    return rows


def convert(kind: str, value: Cell) -> Cell:
    if value is None:
        raise ValueError
    text = str(value).strip()
    if kind == "boolean":
        if text.casefold() in ("true", "1", "yes", "да"):
            return True
        if text.casefold() in ("false", "0", "no", "нет"):
            return False
        raise ValueError
    if kind == "date" and text.endswith("T00:00:00"):
        text = text.removesuffix("T00:00:00")
    if isinstance(value, float):
        if kind == "decimal":
            text = format(Decimal(text), "f")
        elif kind == "integer" and value.is_integer():
            text = str(int(value))
    return parse(kind, text)


def prepare(
    rows: Records, schema: dict[str, str], mapping: dict[str, str]
) -> tuple[Records, list[tuple[int, str]]]:
    if (
        not 1 <= len(rows) <= 500
        or mapping.keys() != schema.keys()
        or len(set(mapping.values())) != len(schema)
        or not set(mapping.values()) <= rows[0].keys()
    ):
        raise ValueError
    errors: list[tuple[int, str]] = []
    result: Records = []
    for number, row in enumerate(rows, 2):
        entry = {}
        for field, kind in schema.items():
            try:
                entry[field] = convert(kind, row.get(mapping[field]))
            except ValueError:
                errors.append((number, field))
        result.append(entry)
    return ([] if errors else result), errors


def import_dialog(
    table: RecordsTable, check: Callable[[], None], refresh: Callable[[], None]
) -> None:
    store = table.store
    if not store or table.parent or table.stock or table.catalog:
        raise ValueError("Expected a standalone saved table")
    choices: dict[str, ui.select] = {}
    source: Records = []
    pending: Records = []
    plan: ImportPlan | None = None
    version = 0
    reviewed: tuple | None = None
    busy = False

    def settings() -> tuple:
        return mode.value, key.value, tuple((k, v.value) for k, v in choices.items())

    def display(cell: Cell) -> str:
        if isinstance(cell, bool):
            return t("Yes", "Да") if cell else t("No", "Нет")
        return str(cell)

    async def validate() -> None:
        nonlocal pending, plan, version, reviewed
        if busy or dialog.is_deleted or not dialog.value:
            return
        version += 1
        token = version
        preview.clear()
        commit.disable()
        pending = []
        plan = None
        reviewed = None
        selected, field, columns = settings()
        key.set_visibility(selected != "append")
        commit.set_text(
            t("Append records", "Добавить записи")
            if selected == "append"
            else t("Apply changes", "Применить изменения")
        )
        try:
            rows, errors = prepare(source, table.schema, dict(columns))
        except ValueError:
            status.set_text(
                t(
                    "Choose a different source column for each field.",
                    "Выберите отдельный столбец для каждого поля.",
                )
            )
            return
        if errors:
            status.set_text(f"{t('Errors', 'Ошибок')}: {len(errors)}")
            with preview:
                for number, name in errors[:5]:
                    ui.label(
                        f"{t('Row', 'Строка')} {number} · {name}: {t(TYPES[table.schema[name]])}"
                    ).classes("text-negative")
            return
        labels = {
            "insert": t("Insert", "Добавить"),
            "skip": t("Skip", "Пропустить"),
            "update": t("Update", "Обновить"),
            "unchanged": t("Unchanged", "Без изменений"),
        }
        if selected == "append":
            status.set_text(
                f"{t('Rows to append', 'Будет добавлено записей')}: {len(rows)}"
            )
        else:
            if field not in table.schema:
                status.set_text(t("Choose a key field.", "Выберите ключевое поле."))
                return

            def current() -> bool:
                return (
                    token == version
                    and not dialog.is_deleted
                    and dialog.value
                    and settings() == (selected, field, columns)
                )

            status.set_text(t("Checking matches…", "Проверка совпадений…"))
            try:
                check()
                result = await store._plan_import(
                    rows, selected, field, table.schema[field]
                )
            except ImportIssue as exc:
                if current():
                    reason = (
                        t("Duplicate key in the file.", "Повтор ключа в файле.")
                        if exc.code == "duplicate"
                        else t(
                            "Multiple records match this key. Choose another key or skip matches.",
                            "Ключу соответствуют несколько записей. Смените ключ или пропустите совпадения.",
                        )
                    )
                    status.set_text(
                        f"{t('Row', 'Строка')} {exc.row} · {field}: {reason}"
                    )
                return
            except (Conflict, OSError, ValueError, sqlite3.Error):
                if current():
                    status.set_text(
                        t(
                            "Could not check matches. Reopen the table.",
                            "Не удалось проверить совпадения. Откройте таблицу заново.",
                        )
                    )
                return
            if not current():
                return
            plan = result
            status.set_text(
                " · ".join(
                    f"{label}: {result.actions.count(action)}"
                    for action, label in labels.items()
                )
            )
        pending = rows
        reviewed = (selected, field, columns)
        with preview:
            ui.label(t("Preview · first 5 rows", "Предпросмотр · первые 5 строк"))
            with (
                ui.element("div").classes("import-scroll").props("tabindex=0"),
                ui.element("table").classes("import-sample"),
            ):
                with ui.element("tr"):
                    if plan is not None:
                        with ui.element("th"):
                            ui.label(t("Action", "Действие"))
                    for column in table.schema:
                        with ui.element("th"):
                            ui.label(column)
                for index, row in enumerate(pending[:5]):
                    with ui.element("tr"):
                        before = None
                        if plan is not None:
                            action = plan.actions[index]
                            with ui.element("td"):
                                ui.label(labels[action])
                            if action == "update":
                                before = plan.before[index]
                        for name, cell in row.items():
                            with ui.element("td"):
                                if before is not None and before.data[name] != cell:
                                    ui.label(
                                        f"{t('Before', 'Было')}: {display(before.data[name])}"
                                    )
                                    ui.label(
                                        f"{t('After', 'Стало')}: {display(cell)}"
                                    ).classes("import-after")
                                else:
                                    ui.label(display(cell))
        commit.set_enabled(
            plan is None or any(a in ("insert", "update") for a in plan.actions)
        )

    def reject() -> None:
        status.set_text(
            t(
                "Invalid CSV or XLSX. Check the header, size and row count.",
                "Проверьте заголовки, размер и число строк CSV или XLSX.",
            )
        )

    async def receive(event: events.UploadEventArguments) -> None:
        nonlocal source, busy
        if busy or source:
            return
        busy = True
        try:
            if event.file.size() > MAX_INPUT:
                raise ValueError
            source = await asyncio.to_thread(
                read_file, event.file.name, await event.file.read()
            )
        except ImportError:
            status.set_text(
                t(
                    "Install neskit[xlsx] to read Excel files.",
                    "Для Excel установите neskit[xlsx].",
                )
            )
            return
        except (ValueError, OSError, OverflowError):
            reject()
            return
        finally:
            busy = False
            if not dialog.is_deleted:
                uploader.reset()
        if dialog.is_deleted or not dialog.value:
            return
        uploader.set_visibility(False)
        columns = list(source[0])
        with mapping:
            ui.label(event.file.name).classes("text-weight-medium")
            for name, kind in table.schema.items():
                matches = [
                    c for c in columns if c.strip().casefold() == name.casefold()
                ]
                choices[name] = (
                    ui.select(
                        columns,
                        value=matches[0] if len(matches) == 1 else None,
                        label=f"{name} · {t(TYPES[kind])}",
                    )
                    .props("outlined dense")
                    .classes("w-full")
                )
        options.set_visibility(True)
        for choice in (*choices.values(), mode, key):
            choice.on_value_change(validate)
        await validate()

    async def save() -> None:
        nonlocal busy, pending, plan
        if busy or not pending or reviewed != settings() or not dialog.value:
            return
        busy = True
        commit.disable()
        cancel.disable()
        dialog.props("persistent")
        for choice in (*choices.values(), mode, key):
            choice.disable()
        try:
            check()
            if plan is None:
                await store._append_batch(pending, guard=check)
                count = len(pending)
            else:
                await store._apply_import(plan, guard=check)
                count = plan.actions.count("insert") + plan.actions.count("update")
        except Conflict:
            pending = []
            plan = None
            busy = False
            cancel.enable()
            dialog.props(remove="persistent")
            for choice in (*choices.values(), mode, key):
                choice.enable()
            preview.clear()
            status.set_text(
                t(
                    "Records changed. Review the new preview before applying.",
                    "Записи изменились. Обновите предпросмотр перед применением.",
                )
            )
            with preview:
                ui.button(
                    t("Refresh preview", "Обновить предпросмотр"), on_click=validate
                ).props("outline no-caps")
            return
        except (OSError, ValueError, sqlite3.Error):
            status.set_text(
                t(
                    "Nothing imported. Check the project and reopen the table.",
                    "Записи не добавлены. Проверьте проект и заново откройте таблицу.",
                )
            )
            cancel.enable()
            dialog.props(remove="persistent")
            return
        pending = []
        dialog.close()
        ui.notify(f"{t('Imported', 'Импортировано записей')}: {count}")
        refresh()

    with ui.dialog() as dialog, ui.card().classes("ok-card record-import"):
        ui.label(t("Import records", "Импорт записей")).classes("text-2xl")
        ui.label(
            t(
                "UTF-8 CSV or single-sheet XLSX · 1–500 rows · 512 KB. By default, all rows are appended, including duplicates.",
                "CSV в UTF-8 или XLSX с одним листом · 1–500 строк · 512 КБ. По умолчанию добавляются все строки, включая повторы.",
            )
        ).classes("ok-muted")
        uploader = (
            ui.upload(
                label=t("Choose file", "Выберите файл"),
                auto_upload=True,
                max_file_size=MAX_INPUT,
                on_upload=receive,
                on_rejected=reject,
            )
            .props('accept=".csv,.xlsx" flat bordered')
            .classes("w-full")
        )
        mapping = ui.column().classes("w-full gap-2")
        with ui.element("div").classes("import-options") as options:
            mode = ui.select(
                {
                    "append": t("Append all rows", "Добавить все строки"),
                    "skip": t("Skip matches", "Пропустить совпадения"),
                    "update": t("Update matches", "Обновить совпадения"),
                },
                label=t("Duplicates", "Совпадения"),
                value="append",
            ).props("outlined dense")
            key = ui.select(
                list(table.schema), label=t("Key field", "Ключевое поле")
            ).props("outlined dense")
        options.set_visibility(False)
        status = ui.label().props('role="status"')
        preview = ui.column().classes("w-full gap-1")
        with ui.row().classes("gap-2"):
            commit = ui.button(
                t("Append records", "Добавить записи"), on_click=save
            ).props("no-caps")
            commit.disable()
            cancel = ui.button(t("Cancel"), on_click=dialog.close).props("flat no-caps")
    dialog.on("hide", dialog.delete)
    dialog.open()
