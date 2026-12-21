"""Reusable, self-contained layouts in a local Workspace."""

import json
import re
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from nicegui import events, ui

from .builder import TOOLS, Draft, restore, serialize
from .i18n import t
from .revisions import _atomic, _read

if TYPE_CHECKING:
    from .canvas import Canvas


class MissingBlock(ValueError):
    """The named dependency must travel with the selected blocks."""


def read_component(raw: str) -> Draft:
    source = restore(raw)
    if not source.blocks or source.pages:
        raise ValueError("Choose a non-empty single-page layout.")
    return source


def categories(source: Draft) -> set[str]:
    kinds = {b.kind for b in source.blocks}
    tags = set()
    if "container" in kinds:
        tags.add("cards")
    if kinds & {"api", "table", "sqlite", "chart"}:
        tags.add("data")
    if kinds & {
        "form",
        "text_input",
        "date_input",
        "select",
        "switch",
        "checkbox",
        "slider",
    }:
        tags.add("inputs")
    if kinds & {"formula", "action", "counter"} or any(
        b.when or b.text_refs for b in source.blocks
    ):
        tags.add("logic")
    if kinds & {
        "title",
        "text",
        "badge",
        "pixel_banner",
        "animated_metric",
        "progress",
    }:
        tags.add("content")
    return tags


def component(draft: Draft, selected: set[str]) -> Draft:
    """Detach selected roots and preserve only references within the selection."""
    ids = selected | {b.uid for b in draft.blocks if b.container_uid in selected}
    indices = [i for i, b in enumerate(draft.blocks) if b.uid in ids]
    if not selected or len(indices) != len(ids):
        raise ValueError("Select blocks on the canvas first.")
    for i in indices:
        b = draft.blocks[i]
        if b.destination or b.linked_uid or b.parent_uid or b.catalog_uid:
            raise ValueError("Choose blocks without links to other pages.")
        refs = {
            *b.text_refs,
            b.condition_uid,
            *b.guard_refs,
            b.change_uid,
            *(s.target for s in (*b.steps, *b.else_steps)),
        }
        if b.source:
            refs.add(draft.blocks[b.source - 1].uid)
        for target in draft.blocks:
            if target.uid in refs and target.uid not in ids:
                raise MissingBlock(target.label)
    copies = draft.copies(indices)
    return Draft(
        tuple(
            replace(copy, container_uid="")
            if draft.blocks[i].container_uid not in ids
            else copy
            for i, copy in zip(indices, copies, strict=True)
        )
    )


class Library:
    def __init__(self, root: Path):
        self.path = root / ".neskit-components.json"

    def entries(self) -> dict[str, str]:
        if not self.path.exists() and not self.path.is_symlink():
            return {}
        data = json.loads(_read(self.path, 2 * 1024 * 1024))
        if (
            not isinstance(data, dict)
            or len(data) > 48
            or any(
                not 1 <= len(name) <= 48
                or not isinstance(raw, str)
                or len(raw.encode()) > 32768
                for name, raw in data.items()
            )
        ):
            raise ValueError("Invalid component library.")
        return data

    def _write(self, data: dict[str, str]) -> None:
        raw = json.dumps(data, ensure_ascii=False)
        if len(raw.encode()) > 2 * 1024 * 1024:
            raise ValueError("Component library is full.")
        _atomic(self.path, raw)

    def add(self, name: str, draft: Draft, selected: set[str]) -> None:
        name = name.strip()
        if not 1 <= len(name) <= 48:
            raise ValueError("Use a component name of 1–48 characters.")
        entries = self.entries()
        if any(key.casefold() == name.casefold() for key in entries):
            raise ValueError("This component name is already in use.")
        if len(entries) >= 48:
            raise ValueError("Component library is full.")
        raw = serialize(component(draft, selected))
        restore(raw)
        entries[name] = raw
        self._write(entries)

    def remove(self, name: str, expected: str) -> None:
        entries = self.entries()
        if entries.get(name) != expected:
            raise ValueError("Library changed. Reopen My components.")
        del entries[name]
        self._write(entries)


def library_dialog(library: Library, canvas: "Canvas") -> None:
    selected = canvas.group.copy() or ({canvas.selected} if canvas.selected else set())
    with ui.dialog() as dialog, ui.card().classes("ok-card w-full component-library"):
        ui.label(t("My components", "Мои компоненты")).classes("text-2xl")
        if selected:
            name = (
                ui.input(t("Component name", "Название компонента"))
                .props("outlined dense maxlength=48")
                .classes("w-full")
            )

            def save() -> None:
                try:
                    library.add(name.value or "", canvas.draft, selected)
                except MissingBlock as exc:
                    error.set_text(
                        t(f"Also select “{exc}”.", f"Добавьте в выделение «{exc}».")
                    )
                    return
                except (ValueError, OSError) as exc:
                    error.set_text(t(str(exc)))
                    return
                name.set_value("")
                render(clear=True)

            ui.button(t("Save selection", "Сохранить выделение"), on_click=save).props(
                "no-caps"
            )
        else:
            ui.label(
                t(
                    "Select blocks on the canvas to save a component.",
                    "Выделите блоки на холсте, чтобы сохранить компонент.",
                )
            ).classes("ok-muted")
        with ui.expansion(t("Import JSON", "Импорт JSON"), icon="upload_file").classes(
            "w-full"
        ):
            pending: Draft | None = None

            def reset_import() -> None:
                nonlocal pending
                pending = None
                imported_name.set_value("")
                summary.set_text("")
                confirm.disable()

            async def receive(event: events.UploadEventArguments) -> None:
                nonlocal pending
                reset_import()
                error.set_text("")
                try:
                    if (
                        not event.file.name.lower().endswith(".json")
                        or event.file.size() > 32768
                    ):
                        raise ValueError("Draft exceeds 32 KiB")
                    pending = read_component(
                        (await event.file.read()).decode("utf-8-sig")
                    )
                except (ValueError, RecursionError):
                    error.set_text(
                        t(
                            "Choose a non-empty single-page Neskit JSON file up to 32 KiB.",
                            "Выберите JSON Neskit до 32 КиБ с одной непустой страницей.",
                        )
                    )
                    return
                finally:
                    uploader.reset()
                imported_name.set_value(Path(event.file.name).stem[:48])
                summary.set_text(
                    t("Blocks: ", "Блоков: ")
                    + str(len(pending.blocks))
                    + " · "
                    + pending.blocks[0].label[:64]
                )
                confirm.enable()

            def import_component() -> None:
                if pending is None:
                    return
                try:
                    library.add(
                        imported_name.value or "",
                        pending,
                        {b.uid for b in pending.blocks if not b.container_uid},
                    )
                except (ValueError, OSError) as exc:
                    error.set_text(t(str(exc)))
                    return
                reset_import()
                render(clear=True)

            def reject() -> None:
                reset_import()
                error.set_text(
                    t("Choose a JSON file up to 32 KiB", "Выберите файл JSON до 32 КиБ")
                )

            uploader = (
                ui.upload(
                    label=t("Component JSON", "JSON компонента"),
                    auto_upload=True,
                    max_file_size=32768,
                    on_upload=receive,
                    on_rejected=reject,
                )
                .props('accept=".json" flat bordered')
                .classes("w-full component-upload")
            )
            summary = ui.label().classes("text-sm break-words")
            imported_name = (
                ui.input(t("Import as", "Имя при импорте"))
                .props("outlined dense maxlength=48")
                .classes("w-full")
            )
            confirm = ui.button(
                t("Add to library", "Добавить в библиотеку"), on_click=import_component
            ).props("no-caps")
            confirm.disable()
        error = ui.label().props('role="alert"').classes("text-negative")
        options = {
            "all": t("All categories", "Все категории"),
            "cards": t("Containers", "Контейнеры"),
            "inputs": t("Inputs", "Поля ввода"),
            "logic": t("Logic", "Логика"),
            "data": t("Data", "Данные"),
            "content": t("Content", "Содержимое"),
        }
        cards: list[tuple[ui.element, str, set[str]]] = []

        def filter_cards() -> None:
            query = (search.value or "").strip().casefold()
            for card, text, tags in cards:
                card.set_visibility(
                    query in text
                    and (category.value == "all" or category.value in tags)
                )
            empty.set_visibility(
                bool(cards) and not any(card.visible for card, _, _ in cards)
            )

        with ui.row().classes("w-full items-center gap-2"):
            search = (
                ui.input(
                    t("Search saved components", "Поиск по библиотеке"),
                    on_change=filter_cards,
                )
                .props("outlined dense clearable maxlength=80")
                .classes("grow min-w-0")
            )
            category = (
                ui.select(
                    options,
                    value="all",
                    label=t("Category", "Категория"),
                    on_change=filter_cards,
                )
                .props("outlined dense")
                .classes("grow")
            )
        empty = (
            ui.label(t("No matching components", "Компоненты не найдены"))
            .classes("ok-muted")
            .props('role="status"')
        )
        items = ui.element("div").classes("component-cards")

        def row(label: str, raw: str) -> None:
            try:
                source = read_component(raw)
            except ValueError:
                source = None

            def insert() -> None:
                if source is None:
                    return
                try:
                    roots = frozenset(
                        b.uid for b in source.blocks if not b.container_uid
                    )
                    new, ids = canvas.draft.paste_group(
                        source, roots, len(canvas.draft.blocks)
                    )
                    canvas.update(new)
                except ValueError as exc:
                    error.set_text(t(str(exc)))
                    return
                if ids[0] in canvas.frames:
                    canvas.group = set(ids) if len(ids) > 1 else set()
                    canvas.select(ids[0])
                    dialog.close()

            def remove() -> None:
                try:
                    library.remove(label, raw)
                except (ValueError, OSError) as exc:
                    error.set_text(t(str(exc)))
                    return
                render()

            with ui.column().classes("component-tile gap-2") as card:
                ui.label(label).classes("text-lg font-medium")
                if source:
                    tags = categories(source)
                    text = " ".join(
                        [
                            label,
                            *(
                                b.label + " " + t(TOOLS[b.kind][0])
                                for b in source.blocks
                            ),
                        ]
                    )
                    cards.append((card, text.casefold(), tags))
                    with ui.column().classes("component-sample w-full gap-1"):
                        for b in source.blocks[:3]:
                            with (
                                ui.row()
                                .classes("items-center no-wrap gap-1")
                                .style(f"width:{b.style.width}%")
                            ):
                                ui.icon(
                                    {
                                        "container": "dashboard_customize",
                                        "formula": "calculate",
                                        "slider": "tune",
                                        "action": "touch_app",
                                        "chart": "bar_chart",
                                        "table": "table_chart",
                                    }.get(b.kind, "widgets")
                                )
                                ui.label(b.label).classes("ellipsis").tooltip(
                                    t(TOOLS[b.kind][0])
                                )
                    ui.label(
                        t("Blocks: ", "Блоков: ")
                        + str(len(source.blocks))
                        + " · "
                        + " · ".join(options[k] for k in options if k in tags)
                    ).classes("ok-muted text-sm")
                else:
                    ui.label(t("Invalid component library.")).classes("text-negative")
                actions = ui.row().classes("items-center w-full gap-1 mt-auto")
            with actions:
                if source:
                    ui.button(t("Insert", "Вставить"), on_click=insert).props(
                        "outline no-caps"
                    )
                    filename = (
                        re.sub(r"[^\w-]+", "-", label).strip("-") or "component"
                    ) + ".json"
                    ui.button(
                        icon="download",
                        on_click=lambda: ui.download.content(
                            raw.encode(), filename, media_type="application/json"
                        ),
                    ).props(
                        t(
                            'flat dense aria-label="Download component"',
                            'flat dense aria-label="Скачать компонент"',
                        )
                    ).tooltip(t("Download component", "Скачать компонент"))
                with (
                    ui.button(icon="delete_outline")
                    .props(
                        t(
                            'flat dense aria-label="Remove component"',
                            'flat dense aria-label="Удалить компонент"',
                        )
                    )
                    .tooltip(t("Remove from library", "Удалить из библиотеки"))
                ):
                    with ui.menu():
                        ui.menu_item(
                            t("Remove from library", "Удалить из библиотеки"), remove
                        )

        def render(*, clear: bool = False) -> None:
            cards.clear()
            items.clear()
            if clear:
                search.set_value("")
                category.set_value("all")
            error.set_text("")
            try:
                entries = library.entries()
            except (ValueError, OSError) as exc:
                error.set_text(t(str(exc)))
                return
            with items:
                for label in sorted(entries, key=str.casefold):
                    row(label, entries[label])
                if not entries:
                    ui.label(
                        t(
                            "No saved components yet.",
                            "Сохранённых компонентов пока нет.",
                        )
                    ).classes("ok-muted")

            filter_cards()

        render()
        ui.button(t("Close"), on_click=dialog.close).props("flat no-caps")
    dialog.on("hide", dialog.delete)
    dialog.open()
