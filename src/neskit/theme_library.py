"""Reusable, independent theme snapshots for one local Workspace."""

import json
import re
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from nicegui import events, ui

from .i18n import t
from .revisions import _atomic, _read
from .studio import theme_sample
from .theme import Theme

LIMIT = 48
MAX_BYTES = 4096


def _name(value: str) -> str:
    value = value.strip()
    if not 1 <= len(value) <= 48 or not value.isprintable():
        raise ValueError("Use a theme name of 1–48 printable characters.")
    return value


def read_theme(raw: bytes) -> Theme:
    if len(raw) > MAX_BYTES:
        raise ValueError("Theme exceeds 4 KiB.")
    text = raw.decode("utf-8-sig")
    theme = Theme.from_json(text)
    if not json.loads(text):
        raise ValueError("Empty theme.")
    return theme


class ThemeLibrary:
    def __init__(self, root: Path):
        self.path = root / ".neskit-themes.json"

    def entries(self) -> dict[str, Theme]:
        if not self.path.exists() and not self.path.is_symlink():
            return {}
        try:
            data = json.loads(_read(self.path, 65536))
            if (
                not isinstance(data, dict)
                or len(data) > LIMIT
                or len({key.casefold() for key in data}) != len(data)
                or any(_name(key) != key or not tokens for key, tokens in data.items())
            ):
                raise ValueError
            return {key: Theme(**tokens) for key, tokens in data.items()}
        except (ValueError, TypeError, RecursionError) as exc:
            raise ValueError("Invalid theme library.") from exc

    def _write(self, entries: dict[str, Theme]) -> None:
        _atomic(
            self.path,
            json.dumps({k: asdict(v) for k, v in entries.items()}, ensure_ascii=False),
        )

    def add(self, name: str, theme: Theme) -> None:
        name = _name(name)
        entries = self.entries()
        if any(key.casefold() == name.casefold() for key in entries):
            raise ValueError("This theme name is already in use.")
        if len(entries) >= LIMIT:
            raise ValueError("Theme library is full.")
        entries[name] = theme
        self._write(entries)

    def remove(self, name: str, expected: Theme) -> None:
        entries = self.entries()
        if entries.get(name) != expected:
            raise ValueError("Library changed. Reopen My themes.")
        del entries[name]
        self._write(entries)


def theme_gallery(
    library: ThemeLibrary, current: Theme, apply: Callable[[Theme], bool]
) -> None:
    with ui.dialog() as dialog, ui.card().classes("ok-card theme-library"):
        ui.label(t("My themes", "Мои темы")).classes("text-2xl")
        ui.label(
            t(
                "Save a copy for other projects in this Workspace.",
                "Сохраните копию для других проектов этой рабочей области.",
            )
        ).classes("ok-muted")
        error = ui.label().props('role="alert"').classes("text-negative")

        def save(field: ui.input, value: Theme) -> bool:
            try:
                library.add(field.value or "", value)
            except (ValueError, OSError) as exc:
                error.set_text(t(str(exc)))
                return False
            field.set_value("")
            search.set_value("")
            render()
            return True

        with ui.row().classes("w-full gap-2 items-center"):
            name = (
                ui.input(t("Theme name", "Название темы"))
                .props("outlined dense maxlength=48")
                .classes("grow min-w-0")
            )
            ui.button(
                t("Save current theme", "Сохранить текущую тему"),
                on_click=lambda: save(name, current),
            ).props("no-caps")

        with ui.expansion(
            t("Import theme JSON", "Импорт темы JSON"), icon="upload_file"
        ).classes("w-full") as importer:
            pending: Theme | None = None

            def reset() -> None:
                nonlocal pending
                pending = None
                sample.clear()
                imported.set_value("")
                confirm.disable()

            def reject() -> None:
                reset()
                error.set_text(
                    t(
                        "Choose a valid Neskit theme JSON up to 4 KiB.",
                        "Выберите корректный JSON темы Neskit до 4 КиБ.",
                    )
                )

            async def receive(event: events.UploadEventArguments) -> None:
                nonlocal pending
                reset()
                error.set_text("")
                try:
                    if (
                        not event.file.name.lower().endswith(".json")
                        or event.file.size() > MAX_BYTES
                    ):
                        raise ValueError
                    pending = read_theme(await event.file.read())
                except (ValueError, RecursionError):
                    reject()
                    return
                finally:
                    uploader.reset()
                with sample:
                    theme_sample(pending)
                imported.set_value(Path(event.file.name).stem[:48])
                confirm.enable()

            def add_import() -> None:
                if pending is not None and save(imported, pending):
                    reset()
                    importer.close()

            uploader = (
                ui.upload(
                    label=t("Theme JSON", "JSON темы"),
                    auto_upload=True,
                    max_file_size=MAX_BYTES,
                    on_upload=receive,
                    on_rejected=reject,
                )
                .props('accept=".json" flat bordered')
                .classes("w-full theme-upload")
            )
            sample = ui.column().classes("w-full")
            imported = (
                ui.input(t("Import as", "Имя при импорте"))
                .props("outlined dense maxlength=48")
                .classes("w-full")
            )
            confirm = ui.button(
                t("Add to library", "Добавить в библиотеку"), on_click=add_import
            ).props("no-caps")
            confirm.disable()

        cards: dict[str, ui.element] = {}

        def filter_cards() -> None:
            term = (search.value or "").strip().casefold()
            for key, card in cards.items():
                card.set_visibility(term in key.casefold())
            empty.set_visibility(not any(card.visible for card in cards.values()))

        search = (
            ui.input(t("Search themes", "Поиск тем"), on_change=filter_cards)
            .props("outlined dense clearable maxlength=48")
            .classes("w-full")
        )
        empty = ui.label().classes("ok-muted")
        grid = ui.element("div").classes("theme-cards")

        def tile(key: str, value: Theme) -> None:
            def use() -> None:
                if apply(value):
                    dialog.close()

            def download() -> None:
                filename = re.sub(r"[^\w-]+", "-", key).strip("-") or "theme"
                ui.download.content(
                    value.to_json().encode(),
                    f"{filename}.json",
                    media_type="application/json",
                )

            def remove() -> None:
                try:
                    library.remove(key, value)
                except (ValueError, OSError) as exc:
                    error.set_text(t(str(exc)))
                    return
                render()

            with grid, ui.column().classes("theme-tile w-full gap-2") as card:
                cards[key] = card
                ui.label(key).classes("text-lg text-weight-medium")
                theme_sample(value)
                ui.label(f"{value.primary} · {value.width} px · {value.font}").classes(
                    "ok-muted"
                )
                with ui.row().classes("items-center gap-1"):
                    ui.button(t("Apply theme", "Применить тему"), on_click=use).props(
                        "no-caps outline"
                    )
                    for icon, label, handler in (
                        ("download", t("Download theme", "Скачать тему"), download),
                        ("delete_outline", t("Remove theme", "Удалить тему"), remove),
                    ):
                        ui.button(icon=icon, on_click=handler).props(
                            f'flat round aria-label="{label}"'
                        ).tooltip(label)

        def render() -> None:
            error.set_text("")
            grid.clear()
            cards.clear()
            try:
                entries = library.entries()
            except (ValueError, OSError) as exc:
                error.set_text(t(str(exc)))
                empty.set_visibility(False)
                return
            for key in sorted(entries, key=str.casefold):
                tile(key, entries[key])
            empty.set_text(
                t("No matching themes", "Темы не найдены")
                if entries
                else t("No themes saved yet", "Сохранённых тем пока нет")
            )
            filter_cards()

        ui.button(t("Close", "Закрыть"), on_click=dialog.close).props("flat no-caps")
        render()
    dialog.on("hide", dialog.delete)
    dialog.open()
