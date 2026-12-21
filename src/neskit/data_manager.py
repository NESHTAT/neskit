"""Browse Builder schemas and explicitly open saved project records."""

from collections.abc import Callable
from pathlib import Path

from nicegui import ui

from .builder import Block, Draft
from .i18n import t
from .record_import import import_dialog
from .records_table import TYPES, RecordsTable, fields
from .revisions import History, Revision, _read


def database(history: History, revision: Revision) -> Path:
    if history.open() != revision:
        raise ValueError("Reopen the project to use the latest version.")
    return _database_path(history)


def _database_path(history: History) -> Path:
    path = history.script.with_suffix(".sqlite3")
    for suffix in ("", "-wal", "-shm", "-journal"):
        file = path.with_name(path.name + suffix)
        if file.is_symlink() or (file.exists() and not file.is_file()):
            raise ValueError("Expected regular project database files.")
    return path


def _check_import(history: History, revision: Revision) -> None:
    # Also runs in the SQLite worker. Never recover or migrate the project here.
    if (
        history.directory.resolve() != history.directory
        or history.folder.is_symlink()
        or history.pending.exists()
        or history.pending.is_symlink()
        or _read(history.design) != revision.raw
        or _read(history._file(revision.number)) != revision.raw
        or history._file(revision.number + 1).exists()
    ):
        raise ValueError("Reopen the project to use the latest version.")
    _database_path(history)


def shared_tables(project: Draft) -> set[tuple[int, int]]:
    """Detect shared collections in older or imported drafts without opening SQLite."""
    links = project.links()
    groups: dict[str, list[tuple[int, int]]] = {}
    for page, screen in enumerate(project.screens()):
        for index, block in enumerate(screen.blocks):
            if block.kind != "sqlite":
                continue
            table = RecordsTable(
                block.uid,
                block.value,
                parent=block.parent_spec(links),
                catalog=block.catalog_spec(links),
                stock=block.stock,
                price=block.price,
                cost=block.cost,
            )
            groups.setdefault(table.bucket, []).append((page, index))
    return {entry for group in groups.values() if len(group) > 1 for entry in group}


def data_manager(
    project: Draft,
    active: int,
    edit: Callable[[int, int | None], None],
    history: History | None,
    revision: Revision | None,
) -> None:
    pages = project.screens()
    links = project.links()
    shared = shared_tables(project)
    ready = bool(history and revision and revision.draft == project)

    def schema(page: int, index: int | None = None) -> None:
        dialog.close()
        edit(page, index)

    def show_records(page: int, block: Block) -> None:
        if not ready or not history or not revision:
            return
        try:
            table = RecordsTable(
                block.uid,
                block.value,
                path=database(history, revision),
                parent=block.parent_spec(links),
                catalog=block.catalog_spec(links),
                stock=block.stock,
                price=block.price,
                cost=block.cost,
            )
        except (ValueError, OSError) as exc:
            ui.notify(t(str(exc)), type="negative")
            return
        listing.set_visibility(False)
        records.set_visibility(True)
        with records:

            def check_import() -> None:
                _check_import(history, revision)

            def refresh() -> None:
                back()
                show_records(page, block)

            with ui.row().classes("gap-2"):
                ui.button(t("All tables", "Все таблицы"), on_click=back).props(
                    "outline no-caps"
                )
                if not table.stock and not table.parent and not table.catalog:
                    ui.button(
                        t("Import CSV / Excel", "Импорт CSV / Excel"),
                        icon="upload_file",
                        on_click=lambda: import_dialog(table, check_import, refresh),
                    ).props("outline no-caps")
            ui.label(
                t(
                    "Project data · Changes are saved immediately in app.sqlite3. Layout undo does not affect records.",
                    "Данные проекта · Изменения сразу сохраняются в app.sqlite3. Отмена правок макета не меняет записи.",
                )
            ).classes("ok-muted")
            table.table(title=f"{pages[page].name} / {block.label}")

    def back() -> None:
        records.clear()
        records.set_visibility(False)
        listing.set_visibility(True)

    def relationships(tables: list[tuple[int, int, Block]]) -> None:
        targets = {
            uid for _, _, b in tables for uid in (b.parent_uid, b.catalog_uid) if uid
        }
        with ui.expansion(
            t("Relationships", "Связи таблиц"), icon="account_tree"
        ).classes("data-relationships w-full"):
            if not tables:
                ui.label(t("No SQLite tables yet.", "Пока нет таблиц SQLite."))
            for page, index, block in tables:
                if block.uid in targets and not block.parent_uid:
                    continue
                with ui.element("div").classes("data-edge"):
                    with ui.column().classes("gap-1"):
                        ui.label(f"{pages[page].name} / {block.label}").classes(
                            "text-weight-medium"
                        )
                        if not block.parent_uid:
                            ui.label(t("Independent", "Независимая таблица")).classes(
                                "ok-muted"
                            )
                    with ui.column().classes("gap-2"):
                        for uid, role in (
                            (block.parent_uid, t("Parent", "Родитель")),
                            (block.catalog_uid, t("Catalog", "Каталог")),
                        ):
                            if not uid:
                                continue
                            owner, target = links[uid]
                            with ui.column().classes("data-target gap-1"):
                                ui.label(f"{role}: {owner.name} / {target.label}")
                                if uid == block.parent_uid:
                                    display = block.parent_display or next(
                                        name
                                        for name in fields(target.value)
                                        if name != target.stock
                                    )
                                    ui.label(
                                        f"{t('Parent display field', 'Поле подписи')}: {display}"
                                    ).classes("ok-muted")
                    ui.button(
                        t("Edit relationship", "Настроить связь"),
                        on_click=lambda p=page, i=index: schema(p, i),
                    ).props("outline no-caps")

    def card(page: int, index: int, block: Block) -> None:
        with ui.column().classes("data-table-card w-full gap-2"):
            ui.label(f"{pages[page].name} · {index + 1}").classes("ok-muted text-sm")
            ui.label(block.label).classes("text-lg text-weight-medium")
            if (page, index) in shared:
                ui.label(
                    t(
                        "Shared records · Edits affect another table in this project.",
                        "Общие записи · Изменения затронут другую таблицу проекта.",
                    )
                ).classes("text-weight-medium")
            for name, kind in fields(block.value).items():
                with ui.row().classes("w-full justify-between gap-1"):
                    ui.label(name)
                    ui.label(t(TYPES[kind])).classes("ok-muted")
            if block.parent_uid:
                owner, parent = links[block.parent_uid]
                ui.label(f"{t('Linked to', 'Связь')}: {owner.name} / {parent.label}")
            with ui.row().classes("gap-2"):
                ui.button(
                    t("Open records", "Открыть записи"),
                    on_click=lambda: show_records(page, block),
                ).props("no-caps").set_enabled(ready)
                ui.button(
                    t("Edit fields", "Настроить поля"),
                    on_click=lambda: schema(page, index),
                ).props("outline no-caps")

    with ui.dialog() as dialog, ui.card().classes("ok-card data-manager"):
        with ui.row().classes("w-full justify-between items-center"):
            ui.label(t("Data manager", "Менеджер данных")).classes("text-2xl")
            ui.button(t("Close", "Закрыть"), on_click=dialog.close).props(
                "flat no-caps"
            )
        with ui.column().classes("w-full") as listing:
            ui.label(
                t(
                    "SQLite tables on all pages. Canvas records are temporary.",
                    "Таблицы SQLite всех страниц. Записи на холсте временные.",
                )
            ).classes("ok-muted")
            if not ready:
                ui.label(
                    t(
                        "Save the project in Workspace before opening records.",
                        "Сохраните проект в рабочей области, чтобы открыть записи.",
                    )
                )
            ui.button(
                t("Create table", "Создать таблицу"),
                icon="add",
                on_click=lambda: schema(active),
            ).props("no-caps")
            tables = [
                (page, index, block)
                for page, screen in enumerate(pages)
                for index, block in enumerate(screen.blocks)
                if block.kind == "sqlite"
            ]
            relationships(tables)
            with ui.element("div").classes("data-table-cards"):
                for page, index, block in tables:
                    card(page, index, block)
        records = ui.column().classes("w-full")
        records.set_visibility(False)
    dialog.on("hide", dialog.delete)
    dialog.open()
