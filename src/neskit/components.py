"""Reusable, self-contained layouts in a local Workspace."""

import json
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from nicegui import ui

from .builder import Draft, restore, serialize
from .i18n import t
from .revisions import _atomic, _read

if TYPE_CHECKING:
    from .canvas import Canvas


class MissingBlock(ValueError):
    """The named dependency must travel with the selected blocks."""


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
        refs = {*b.text_refs, b.condition_uid, *(s.target for s in b.steps)}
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
    with ui.dialog() as dialog, ui.card().classes("ok-card w-full max-w-lg"):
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
                render()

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
        error = ui.label().props('role="alert"').classes("text-negative")
        items = ui.column().classes("w-full gap-2")

        def row(label: str, raw: str) -> None:
            def insert() -> None:
                try:
                    source = restore(raw)
                    if not source.blocks or source.pages:
                        raise ValueError("Invalid component library.")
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

            with ui.row().classes("items-center w-full gap-2"):
                ui.label(label).classes("flex-1 min-w-0").style(
                    "overflow-wrap:anywhere"
                )
                ui.button(t("Insert", "Вставить"), on_click=insert).props(
                    "outline no-caps"
                )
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

        def render() -> None:
            items.clear()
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

        render()
        ui.button(t("Close"), on_click=dialog.close).props("flat no-caps")
    dialog.on("hide", dialog.delete)
    dialog.open()
