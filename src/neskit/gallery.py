"""Mount the installed starter builders without running their entry points."""

from importlib import import_module

from nicegui import ui

from .core import App
from .i18n import t
from .starters import CATALOG, source
from .theme import Theme


def starter_preview(name: str) -> None:
    """Render a bundled example and offer its standalone source."""
    code = source(name)
    with ui.expansion(t("Python source", "Код Python"), icon="code").classes(
        "w-full ok-soft rounded-xl"
    ):
        ui.code(code, language="python").classes("w-full")
    with ui.row().classes("w-full items-center"):
        ui.label(f"neskit create demo -t {name}").classes("font-mono text-sm break-all")
        ui.button(
            t("Download app.py", "Скачать app.py"),
            on_click=lambda: ui.download.content(
                code.encode(), "app.py", media_type="text/x-python"
            ),
        ).props("outline no-caps")
    ui.separator()
    import_module(f".starters.{name}", __package__).home()


def gallery() -> App:
    app = App("Neskit × НЕШТАТ  /  Component gallery", theme=Theme(width=880, gap=16))

    def register(name: str, description: str) -> None:
        @app.page("/" if name == "counter" else "/" + name)
        def preview() -> None:
            ui.label(description).classes("ok-muted")
            starter_preview(name)

    for name, description in CATALOG.items():
        register(name, description)
    return app
