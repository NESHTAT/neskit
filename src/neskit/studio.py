"""Local theme editor. Each mounted client owns its draft and preview."""

from collections.abc import Callable
from dataclasses import asdict
from typing import Any

from nicegui import ui

from .controls import badge, expander, progress
from .core import App, State, button, title
from .i18n import t
from .layout import card, row
from .theme import Theme

PRESETS = {
    "Monochrome": Theme(),
    "Ink": Theme(mode="dark", primary="#535d76", density="compact", gap=16, radius=12),
    "Paper": Theme(
        primary="#674632",
        background="#f2eee6",
        surface="#fffdf8",
        ink="#392c23",
        font="serif",
        radius=8,
        gap=18,
    ),
    "Ocean": Theme(
        primary="#146478",
        background="#e9f2f4",
        surface="#ffffff",
        ink="#153b43",
        radius=24,
        density="spacious",
    ),
}


def _python(theme: Theme) -> str:
    tokens = "".join(
        f"    {name}={value!r},\n" for name, value in asdict(theme).items()
    )
    return f"""import neskit as nk

THEME = nk.Theme(
{tokens})

if __name__ == "__main__":
    app = nk.App("My workspace", theme=THEME)

    @app.page("/")
    def home():
        nk.title("Project review")
        done = nk.State(60)
        nk.progress("Completion", done)
        nk.button("Review next", lambda: done.update(lambda n: min(n + 10, 100)))

    app.run()
"""


def _contrast(a: str, b: str) -> float:
    def luminance(color: str) -> float:
        channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        return sum(
            weight * (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
            for weight, v in zip((0.2126, 0.7152, 0.0722), channels, strict=True)
        )

    low, high = sorted((luminance(a), luminance(b)))
    return (high + 0.05) / (low + 0.05)


def _read_theme(fields: dict[str, Any]) -> Theme:
    values = {name: field.value for name, field in fields.items()}
    for name in ("width", "radius", "gap"):
        value = values[name]
        if type(value) not in (int, float) or not float(value).is_integer():
            raise ValueError("Use whole numbers for width, radius and gap")
        values[name] = int(value)
    for name in ("background", "surface", "ink"):
        if values[name] == "":
            values[name] = None
    return Theme(**values)


def _palette(theme: Theme, fields: dict[str, Any]) -> tuple[float, float]:
    dark = theme.mode == "dark"
    defaults = {
        "background": "#151619" if dark else "#f5f6f7",
        "surface": "#202226" if dark else "#ffffff",
        "ink": "#f6f7fa" if dark else "#202227",
    }
    for name in ("primary", "background", "surface", "ink"):
        swatch = getattr(theme, name) or defaults[name]
        ink = "#ffffff" if _contrast(swatch, "#ffffff") >= 4.5 else "#000000"
        fields[name].style(replace=f"--swatch:{swatch};--picker-ink:{ink}")
    surfaces = [("#202227", "#ffffff"), ("#f6f7fa", "#202226")]
    if theme.mode != "system":
        surfaces = [surfaces[int(theme.mode == "dark")]]
    body = min(_contrast(theme.ink or fg, theme.surface or bg) for fg, bg in surfaces)
    return _contrast(theme.primary, "#ffffff"), body


def theme_sample(value: Theme) -> ui.column:
    with ui.column().classes(
        f"theme-sample nk-preview nk-{value.mode} w-full"
    ) as sample:
        with ui.row().classes("w-full items-center justify-between"):
            ui.label(t("Preview", "Образец")).classes("text-lg")
            ui.label(t("Continue", "Продолжить")).classes("sample-action")
    sample.style(replace=value._tokens() + value._overrides())
    return sample


def theme_dialog(
    base: Theme,
    current: Theme | None,
    preview: Callable[[Theme | None], None],
    apply: Callable[[Theme | None], bool],
) -> None:
    """Preview changes locally and commit a single project-wide undo step."""
    fields: dict[str, Any] = {}
    updating = False
    committed = False

    def refresh() -> None:
        if updating:
            return
        try:
            value = _read_theme(fields)
        except (ValueError, TypeError) as exc:
            status.set_text(t(str(exc)))
            save.disable()
            return
        save.enable()
        preview(value if value != base else None)
        sample.classes(remove="nk-light nk-dark nk-system", add=f"nk-{value.mode}")
        sample.style(replace=value._tokens() + value._overrides())
        button_ratio, body_ratio = _palette(value, fields)
        status.set_text(
            f"{t('Button', 'Кнопка')} {button_ratio:.2f}:1 · {t('Text', 'Текст')} {body_ratio:.2f}:1"
            + (
                t(" · Below 4.5:1", " · Ниже 4,5:1")
                if min(button_ratio, body_ratio) < 4.5
                else ""
            )
        )

    def populate(value: Theme) -> None:
        nonlocal updating
        updating = True
        try:
            for name, token in asdict(value).items():
                fields[name].set_value(token if token is not None else "")
        finally:
            updating = False
        refresh()

    def commit() -> None:
        nonlocal committed
        try:
            value = _read_theme(fields)
        except (ValueError, TypeError):
            refresh()
            return
        committed = apply(value if value != base else None)
        if committed:
            dialog.close()

    def close() -> None:
        if not committed:
            preview(current)
        dialog.delete()

    with (
        ui.dialog().classes("builder-inspector theme-overlay") as dialog,
        ui.card().classes("ok-card theme-designer"),
    ):
        ui.label(t("App theme", "Тема приложения")).classes("text-2xl")
        ui.label(t("Applies to all pages", "Для всех страниц приложения")).classes(
            "ok-muted"
        )
        sample = theme_sample(current or base)
        with ui.element("div").classes("theme-fields"):
            for name, label, options in (
                (
                    "mode",
                    t("Mode", "Режим"),
                    {
                        "light": t("Light", "Светлый"),
                        "dark": t("Dark", "Тёмный"),
                        "system": t("System", "Системный"),
                    },
                ),
                (
                    "font",
                    t("Font", "Шрифт"),
                    {
                        "sans": t("Sans", "Без засечек"),
                        "serif": t("Serif", "С засечками"),
                        "mono": t("Mono", "Моноширинный"),
                        "system": t("System", "Системный"),
                    },
                ),
                (
                    "density",
                    t("Density", "Плотность"),
                    {
                        "compact": t("Compact", "Компактная"),
                        "regular": t("Regular", "Обычная"),
                        "spacious": t("Spacious", "Свободная"),
                    },
                ),
            ):
                fields[name] = ui.select(options, label=label).props("outlined dense")
            for name, number_label, low, high in (
                ("width", t("Width", "Ширина"), 320, 1600),
                ("radius", t("Radius", "Скругление"), 0, 40),
                ("gap", t("Gap", "Интервал"), 4, 48),
            ):
                fields[name] = ui.number(number_label, min=low, max=high, step=1).props(
                    "outlined dense"
                )
            for name, color_label in (
                ("primary", t("Accent", "Акцент")),
                ("background", t("Background", "Фон")),
                ("surface", t("Surface", "Панель")),
                ("ink", t("Text color", "Цвет текста")),
            ):
                color = ui.color_input(
                    color_label, placeholder=t("Auto", "Авто")
                ).props("outlined dense stack-label maxlength=7")
                color.button.props(
                    f'aria-label="{t("Pick color", "Выбрать цвет")}: {color_label}"'
                )
                fields[name] = color
        ui.label(
            t(
                "Use #RRGGBB. Clear optional colors to follow the mode.",
                "Формат #RRGGBB. Кроме акцента, цвета можно очистить для автовыбора.",
            )
        ).classes("ok-muted text-sm")
        status = ui.label().props('role="status"')
        with ui.row().classes("gap-2"):
            save = ui.button(t("Apply theme", "Применить тему"), on_click=commit).props(
                "no-caps"
            )
            ui.button(
                t("Reset to preset", "Вернуть исходную тему"),
                on_click=lambda: populate(base),
            ).props("flat no-caps")
            ui.button(t("Cancel"), on_click=dialog.close).props("flat no-caps")
        for field in fields.values():
            field.on_value_change(refresh)
        populate(current or base)
    dialog.on("hide", close)
    dialog.open()


def studio() -> App:
    app = App(
        "Neskit × НЕШТАТ  /  Design tools",
        theme=Theme(width=1220, gap=16, radius=18),
        navigation=False,
    )

    @app.page("/builder")
    def design() -> None:
        from .builder import builder

        builder()

    @app.page("/")
    def editor() -> None:
        ui.add_css("""
            .nk-studio {display:grid;grid-template-columns: minmax(290px, .85fr) minmax(0,1.35fr);gap:24px}
            .nk-preview {background:var(--ok-bg);color:var(--ok-ink);padding:clamp(12px,3vw,34px);
                border:1px solid var(--ok-border);border-radius:16px;--q-primary:var(--ok-primary)}
            .nk-preview .ok-panel {padding:var(--ok-pad);overflow-wrap:anywhere}
            .nk-preview .q-btn.bg-primary {background:var(--ok-primary)!important}
            .nk-studio .q-field {min-width:0;width:100%}
            .nk-studio .q-field .q-btn {padding:4px;min-width:28px;min-height:28px}
            .nk-studio .q-field__append {padding-left:2px}
            .nk-studio .q-field__control {border-radius:8px}
            .nk-studio .q-field__native {min-width:0}
            .nk-palette .q-btn {background:var(--swatch);border:1px solid var(--ok-border)}
            .nk-palette .q-icon {color:var(--picker-ink)}
            .nk-studio .ok-card {container-type:inline-size}
            @container (max-width:275px){.nk-studio .nicegui-grid{grid-template-columns:1fr!important}}
            @media(max-width:850px){.nk-studio{grid-template-columns:minmax(0,1fr)}}
        """)
        with ui.row().classes("w-full items-center justify-between"):
            title("Theme studio")
            ui.link("App builder", "/builder")
        ui.label(
            "Choose a starting point, adjust the tokens and take the theme into your app."
        ).classes("ok-muted")
        fields: dict[str, Any] = {}
        changing = False
        current: Theme | None = None

        def apply(theme: Theme) -> None:
            nonlocal changing
            changing = True
            try:
                for key, value in asdict(theme).items():
                    fields[key].set_value(value if value is not None else "")
            finally:
                changing = False
            refresh()

        def preset(name: str) -> None:
            ui.button(name, on_click=lambda: apply(PRESETS[name])).props(
                "no-caps outline"
            )

        with ui.row().classes("gap-2"):
            for name in PRESETS:
                preset(name)

        with ui.element("div").classes("nk-studio w-full"):
            with ui.column().classes("w-full min-w-0 gap-4"):
                with card("Appearance"):
                    with ui.grid(columns=2).classes("w-full gap-3"):
                        for key, options in {
                            "mode": ["light", "dark", "system"],
                            "font": ["sans", "system", "serif", "mono"],
                            "density": ["compact", "regular", "spacious"],
                        }.items():
                            fields[key] = ui.select(options, label=key.title()).props(
                                "outlined dense"
                            )
                        fields["width"] = ui.number(
                            "Width", min=320, max=1600, step=10
                        ).props("outlined dense")
                        fields["radius"] = ui.number("Radius", min=0, max=40).props(
                            "outlined dense"
                        )
                        fields["gap"] = ui.number("Gap", min=4, max=48).props(
                            "outlined dense"
                        )
                with card("Palette"):
                    with ui.grid(columns=2).classes("nk-palette w-full gap-3"):
                        for key in ("primary", "background", "surface", "ink"):
                            color = ui.color_input(
                                key.title(), placeholder="Auto"
                            ).props("outlined dense stack-label maxlength=7")
                            color.button.props(f'aria-label="Pick {key}"')
                            fields[key] = color
                    ui.label(
                        "Use #RRGGBB. Leave optional colors empty to follow the mode."
                    ).classes("ok-muted text-xs")
                with expander("Import theme JSON"):
                    pasted = (
                        ui.textarea("Theme JSON")
                        .props("outlined maxlength=4096")
                        .classes("w-full")
                    )
                    message = ui.label().props('role="alert"')

                    def load() -> None:
                        try:
                            theme = Theme.from_json(pasted.value)
                        except ValueError as exc:
                            message.set_text(str(exc))
                            return
                        apply(theme)
                        message.set_text("Theme imported")

                    button("Apply JSON", load)

            with ui.column().classes("w-full min-w-0 gap-4"):
                with ui.column().classes("nk-preview w-full items-center") as preview:
                    with ui.column().classes("ok-panel"):
                        badge("LIVE PREVIEW")
                        ui.label("Project review").classes("text-3xl font-semibold")
                        done = State(60)
                        progress("Completion", done)
                        with row():
                            button(
                                "Review next",
                                lambda: done.update(lambda n: min(n + 10, 100)),
                            )
                            ui.button("Reset", on_click=done.reset).props(
                                "no-caps flat"
                            )
                status = ui.label().props('role="status"').classes("text-sm ok-muted")

                def download(fmt: str) -> None:
                    if current is None:
                        return
                    data = _python(current) if fmt == "py" else current.to_json()
                    ui.download.content(
                        data.encode(),
                        f"theme.{fmt}",
                        media_type="text/x-python"
                        if fmt == "py"
                        else "application/json",
                    )

                with ui.row().classes("gap-2"):
                    python = ui.button(
                        "Download Python", on_click=lambda: download("py")
                    ).props("no-caps")
                    json_button = ui.button(
                        "Download JSON", on_click=lambda: download("json")
                    ).props("no-caps outline")
                with expander("Python source"):
                    code = ui.code(language="python").classes("w-full")

        def refresh() -> None:
            nonlocal current
            if changing:
                return
            try:
                theme = _read_theme(fields)
            except (TypeError, ValueError) as exc:
                current = None
                status.set_text(
                    f"Invalid theme · {exc}"
                    if isinstance(exc, ValueError)
                    else "Invalid theme"
                )
                python.disable()
                json_button.disable()
                code.set_content("# Fix the invalid tokens to export.")
                return
            current = theme
            preview.classes(remove="nk-light nk-dark nk-system", add=f"nk-{theme.mode}")
            preview.style(replace=theme._tokens() + theme._overrides())
            ratio, body = _palette(theme, fields)
            status.set_text(
                f"Contrast · Button {ratio:.2f}:1 · Body {body:.2f}:1"
                + (" · Below 4.5:1" if min(ratio, body) < 4.5 else "")
            )
            python.enable()
            json_button.enable()
            code.set_content(_python(theme))

        for field in fields.values():
            field.on_value_change(refresh)
        apply(Theme())

    return app
