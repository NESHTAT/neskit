"""Loopback launcher for a trusted directory of Neskit projects."""

import asyncio
import json
import os
import re
import socket
import sqlite3
import sys
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from nicegui import app as runtime
from nicegui import events, ui

from . import backup
from .builder import Draft, builder, python_source, serialize
from .components import Library
from .core import App
from .gallery import starter_preview
from .i18n import install, ru, switcher, t
from .layout import grid
from .revisions import History, _atomic
from .starters import CATALOG, source
from .theme import Theme
from .theme_library import ThemeLibrary

NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}")
MANIFEST = ".neskit.json"
RECENT_LIMIT = 5
FAVORITE_LIMIT = 256


@dataclass
class Project:
    directory: Path
    template: str
    port: int = 0
    address: str = ""
    state: str = "Stopped"
    logs: deque[str] = field(default_factory=lambda: deque(maxlen=80))
    process: asyncio.subprocess.Process | None = None
    task: asyncio.Task[None] | None = None

    @property
    def active(self) -> bool:
        return self.task is not None and not self.task.done()

    def check_path(self) -> None:
        script = self.directory / "app.py"
        if (
            self.directory.resolve() != self.directory
            or script.is_symlink()
            or not script.is_file()
        ):
            raise ValueError("Expected a regular app.py in the project folder.")

    def configure(self, port: int) -> None:
        if self.active:
            raise ValueError("Stop the project before changing its port.")
        if type(port) is not int or (port != 0 and not 1024 <= port <= 65535):
            raise ValueError("Choose 1024–65535 or 0 for automatic allocation.")
        self.check_path()
        with NamedTemporaryFile("w", dir=self.directory, delete=False) as out:
            json.dump({"template": self.template, "port": port}, out)
        try:
            os.replace(out.name, self.directory / MANIFEST)
        finally:
            Path(out.name).unlink(missing_ok=True)
        self.port = port

    async def _capture(self, stream: asyncio.StreamReader) -> None:
        while chunk := await stream.read(4096):
            self.logs.extend(
                line[:400] for line in chunk.decode(errors="replace").splitlines()
            )

    async def _terminate(self) -> None:
        proc = self.process
        if proc is None or proc.returncode is not None:
            return
        try:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), 4)
            except TimeoutError:
                proc.kill()
                await proc.wait()
        except ProcessLookupError:
            await proc.wait()

    async def run(self, on_ready: Callable[[], None] | None = None) -> None:
        reader = None
        try:
            if self.state == "Stopping":
                return
            self.check_path()
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", self.port))
                port = sock.getsockname()[1]
            env = {
                k: v
                for k, v in os.environ.items()
                if not k.startswith("_NESKIT_CLI_")
                and k not in {"NICEGUI_HOST", "NICEGUI_PORT", "NICEGUI_PROTOCOL"}
            }
            env["NESKIT_PORT"] = str(port)
            self.logs.append(f"Starting app.py on port {port}")
            self.process = proc = await asyncio.create_subprocess_exec(
                sys.executable,
                "-I",
                "-u",
                "-m",
                "neskit",
                "run",
                "app.py",
                "--port",
                str(port),
                cwd=self.directory,
                env=env,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                start_new_session=True,
            )
            assert proc.stdout is not None
            reader = asyncio.create_task(self._capture(proc.stdout))
            for _ in range(150):
                if self.state == "Stopping" or proc.returncode is not None:
                    break
                try:
                    _, writer = await asyncio.open_connection("127.0.0.1", port)
                except OSError:
                    await asyncio.sleep(0.1)
                    continue
                writer.close()
                if self.state == "Starting":
                    self.address = f"http://127.0.0.1:{port}/"
                    self.state = "Running"
                    if on_ready:
                        on_ready()
                break
            else:
                self.logs.append("Startup timed out after 15 seconds.")
                await self._terminate()
            if self.state == "Stopping":
                await self._terminate()
            code = await proc.wait()
            self.logs.append(f"Process exited with code {code}")
        except (ValueError, OSError) as exc:
            self.logs.append(str(exc))
        finally:
            self.address = ""
            await self._terminate()
            if reader is not None:
                await reader
            self.process = None
            self.state = "Stopped" if self.state == "Stopping" else "Failed"

    async def stop(self) -> None:
        if self.task is not None and self.active:
            self.state = "Stopping"
            self.address = ""
            await self._terminate()
            await self.task


class Workspace:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.library = Library(self.root)
        self.themes = ThemeLibrary(self.root)
        self.projects: dict[str, Project] = {}
        self.closing = False
        for folder in sorted(self.root.iterdir()):
            manifest = folder / MANIFEST
            if (
                not NAME.fullmatch(folder.name)
                or folder.is_symlink()
                or manifest.is_symlink()
                or not manifest.is_file()
            ):
                continue
            try:
                if manifest.stat().st_size > 1024:
                    continue
                data = json.loads(manifest.read_text(encoding="utf-8"))
                template, port = data["template"], data["port"]
                if (
                    (template not in CATALOG and template != "builder")
                    or type(port) is not int
                    or (port and not 1024 <= port <= 65535)
                ):
                    continue
                project = Project(folder, template, port)
                project.check_path()
            except (OSError, ValueError, TypeError, KeyError):
                continue
            self.projects[folder.name] = project
        self._recent_file = self.root / ".neskit-recent.json"
        self.recent = self._load_recent()
        self._favorites_file = self.root / ".neskit-favorites.json"
        try:
            self.favorites = self._load_favorites()
        except OSError:
            self.favorites = frozenset()

    def _load_favorites(self) -> frozenset[str]:
        path = self._favorites_file
        try:
            if path.is_symlink() or path.stat().st_size > 16384 or not path.is_file():
                raise OSError("Invalid favorites file")
            names = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return frozenset()
        except (ValueError, RecursionError) as exc:
            raise OSError("Invalid favorites file") from exc
        if not isinstance(names, list) or len(names) > FAVORITE_LIMIT:
            raise OSError("Invalid favorites file")
        return frozenset(k for k in names if isinstance(k, str) and k in self.projects)

    def toggle_favorite(self, key: str) -> None:
        if key not in self.projects:
            raise ValueError("Unknown project.")
        updated = self._load_favorites() ^ {key}
        if len(updated) > FAVORITE_LIMIT:
            raise ValueError("Up to 256 favorites. Remove one first.")
        _atomic(self._favorites_file, json.dumps(sorted(updated)))
        self.favorites = updated

    def _load_recent(self) -> tuple[str, ...]:
        path = self._recent_file
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024:
                return ()
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            return ()
        if not isinstance(data, list):
            return ()
        return tuple(
            dict.fromkeys(k for k in data if isinstance(k, str) and k in self.projects)
        )[:RECENT_LIMIT]

    def remember(self, key: str) -> None:
        if key not in self.projects:
            return
        self.recent = (key, *(k for k in self.recent if k != key))[:RECENT_LIMIT]
        try:
            _atomic(self._recent_file, json.dumps(self.recent))
        except (OSError, ValueError):
            # History is optional; a read-only workspace must still launch apps.
            pass

    def suggest_name(self, template: str) -> str:
        if template not in CATALOG:
            raise ValueError("Unknown template")
        candidate = template
        suffix = 1
        while self._occupied(candidate):
            suffix += 1
            candidate = f"{template}-{suffix}"
        return candidate

    def _occupied(self, name: str) -> bool:
        folder = self.root / name
        return name in self.projects or folder.exists() or folder.is_symlink()

    def create(self, name: str, template: str) -> None:
        self._write(name, template, source(template))

    def create_draft(self, name: str, blocks: Draft) -> History:
        self._write(name, "builder", python_source(blocks), serialize(blocks))
        return History(self.projects[name].directory)

    def _destination(self, name: str) -> Path:
        if not NAME.fullmatch(name):
            raise ValueError(
                "Use 1–48 letters A–Z, digits, hyphens or underscores. Start with a letter or digit."
            )
        if self._occupied(name):
            raise ValueError("That name is already in use.")
        return self.root / name

    async def download_backup(self, name: str) -> bytes:
        project = self.projects[name]
        if project.template != "builder" or project.active:
            raise ValueError("Stop the Builder project before backing up.")
        project.check_path()
        return await asyncio.to_thread(backup.snapshot, project.directory, project.port)

    async def restore_backup(self, name: str, blob: bytes) -> None:
        self._destination(name)
        with TemporaryDirectory(dir=self.root, prefix=".restore-") as temp:
            stage = Path(temp) / "project"
            stage.mkdir(mode=0o700)
            port = await asyncio.to_thread(backup.materialize, stage, blob)
            Project(stage, "builder").configure(port)
            folder = self._destination(name)
            stage.rename(folder)
            self.projects[name] = Project(folder, "builder", port)

    def _write(
        self, name: str, template: str, code: str, draft: str | None = None
    ) -> None:
        folder = self._destination(name)
        folder.mkdir()
        with (folder / "app.py").open("x", encoding="utf-8") as script:
            script.write(code)
        if draft is not None:
            with (folder / "draft.json").open("x", encoding="utf-8") as file:
                file.write(draft)
            History(folder).open()
        project = Project(folder, template)
        project.configure(0)
        self.projects[name] = project

    def start(self, name: str) -> None:
        project = self.projects[name]
        if self.closing or project.active:
            return
        if sum(item.active for item in self.projects.values()) >= 4:
            raise ValueError("Four apps are active. Stop one first.")
        project.state = "Starting"
        project.logs.clear()
        project.task = asyncio.create_task(project.run(lambda: self.remember(name)))

    async def shutdown(self) -> None:
        self.closing = True
        await asyncio.gather(*(item.stop() for item in self.projects.values()))


def dashboard(manager: Workspace) -> App:
    app = App(
        "Neskit / Workspace",
        theme=Theme(width=1500, gap=18, radius=0),
        navigation=False,
    )
    runtime.on_shutdown(manager.shutdown)

    @app.page("/layouts")
    def layouts() -> None:
        from .layouts import gallery

        install()
        gallery()

    @app.page("/builder")
    def design() -> None:
        install()
        key = ui.context.client.request.query_params.get("project")
        if key is None:
            builder(
                manager.create_draft, library=manager.library, themes=manager.themes
            )
            return
        project = manager.projects.get(key)
        try:
            if not project or project.template != "builder":
                raise ValueError("Unknown Builder project.")
            project.check_path()
            history = History(project.directory)
            revision = history.open()
        except (ValueError, OSError) as exc:
            ui.link(t("Workspace"), "/")
            ui.label(t(str(exc))).classes("text-negative")
            return
        builder(
            manager.create_draft,
            library=manager.library,
            themes=manager.themes,
            project_history=history,
            revision=revision,
        )
        manager.remember(key)

    def starter_dialog(
        created: Callable[[str], None], preview: str | None = None
    ) -> Callable[[str], None]:
        key = preview or "counter"
        suggested = ""
        with ui.dialog() as dialog, ui.card().classes("ok-card w-full max-w-lg"):
            title = t("New project")
            ui.label(f"{title} · {t(key)}" if preview else title).classes("text-2xl")
            name = (
                ui.input(t("Project name"))
                .props("autofocus outlined maxlength=48")
                .classes("w-full")
            )
            error = ui.label().props("role=alert").classes("text-negative")
            error.set_visibility(False)
            name.on_value_change(lambda: error.set_visibility(False))

            def choose(value: str) -> None:
                nonlocal key, suggested
                key = value
                if name.value == suggested:
                    suggested = manager.suggest_name(key)
                    name.set_value(suggested)
                hint.set_text(t(CATALOG[key]))

            if preview:
                ui.label(
                    t(
                        "The project starts with the original sample data.",
                        "В проекте будут исходные демонстрационные данные.",
                    )
                ).classes("ok-muted")
            else:
                template = (
                    ui.select(
                        {k: t(k) for k in CATALOG},
                        value=key,
                        label=t("Template", "Шаблон"),
                    )
                    .props("outlined")
                    .classes("w-full")
                )
                hint = ui.label(t(CATALOG[key])).classes("ok-muted")
                template.on_value_change(lambda e: choose(e.value))

            pending = ""

            def create() -> None:
                nonlocal pending
                if not dialog.value:
                    return
                project = name.value.strip()
                try:
                    manager.create(project, key)
                except (ValueError, OSError) as exc:
                    error.set_text(t(str(exc)))
                    error.set_visibility(True)
                    name.run_method("focus")
                    return
                pending = project
                dialog.close()

            def after_close() -> None:
                nonlocal pending
                if pending:
                    project, pending = pending, ""
                    created(project)

            dialog.on("hide", after_close)
            name.on(
                "keydown.enter",
                create,
                js_handler="e => { if (!e.repeat && !e.isComposing) emit() }",
            )
            with ui.row():
                ui.button(t("Create project"), on_click=create).props("no-caps")
                ui.button(t("Cancel"), on_click=dialog.close).props("flat no-caps")

        def open_dialog(value: str) -> None:
            nonlocal suggested
            if not preview:
                template.set_value(value)
            suggested = manager.suggest_name(value)
            name.set_value(suggested)
            error.set_visibility(False)
            dialog.open()

        return open_dialog

    def register_preview(key: str) -> None:
        @app.page(f"/preview/{key}")
        def preview() -> None:
            install()
            ui.add_css("""
                .ok-panel {max-width:1080px;--ok-gap:16px}
                .nicegui-content {padding-top:24px}
                .ok-panel pre {overflow:auto}
                .ok-panel .nicegui-code {max-width:100%}
            """)
            pick = starter_dialog(
                lambda project: ui.navigate.to(f"/#projects/{project}"), key
            )
            with ui.row().classes("w-full items-center justify-between"):
                ui.link(t("Templates"), "/#templates")
                ui.label(f"{t('Live preview')} · {t(key)}").classes("font-mono")
                ui.button(
                    t("Use template", "Использовать шаблон"), on_click=lambda: pick(key)
                ).props("no-caps")
            starter_preview(key)

    for starter in CATALOG:
        register_preview(starter)

    @app.page("/")
    def home() -> None:
        install()
        search: ui.input
        ui.add_css(
            Path(__file__).with_name("workspace.css").read_text(encoding="utf-8")
        )
        with ui.element("section").classes("poster"):
            ui.element("canvas").classes("workspace-pixels").props("aria-hidden=true")
            with ui.row().classes("mast"):
                ui.label("Neskit").classes("wordmark")
                ui.button(
                    t("Projects"), on_click=lambda: scroll(".project-head")
                ).props("flat")
                ui.button(t("Templates"), on_click=lambda: scroll(".templates")).props(
                    "flat"
                )
                ui.link(t("Builder"), "/builder").classes("builder-link")
                switcher()
            ui.label(
                t("Build web apps\nwith Python.", "Веб-приложения\nна Python.")
            ).classes("headline").props('role="heading" aria-level="1"')
            ui.link(
                t("Build your first app", "Собрать первое приложение"),
                "/builder?example=first-app",
            ).classes("explore")
            stats = ui.label().classes("running")
        ui.run_javascript(
            Path(__file__).with_name("pixels.js").read_text(encoding="utf-8")
        )

        def scroll(selector: str) -> None:
            ui.run_javascript(f'''const section = document.querySelector("{selector}");
            section.querySelector(".section-title").focus({{preventScroll:true}});
            section.scrollIntoView({{
                behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth"
            }})''')

        selected: Project | None = None
        with ui.dialog() as settings, ui.card().classes("ok-card w-full max-w-lg"):
            heading = ui.label().classes("text-xl font-semibold")
            port = (
                ui.input(t("Port · 0 for automatic", "Порт · 0 для автовыбора"))
                .props("outlined maxlength=5")
                .classes("w-full")
            )

            def save() -> None:
                if selected is None:
                    return
                try:
                    if not re.fullmatch("[0-9]{1,5}", port.value):
                        raise ValueError("Enter a port number.")
                    selected.configure(int(port.value))
                except (ValueError, OSError) as exc:
                    ui.notify(t(str(exc)), type="negative")
                    return
                settings.close()
                sync()

            with ui.row():
                ui.button(
                    t("Save settings", "Сохранить настройки"), on_click=save
                ).props("no-caps")
                ui.button(t("Cancel"), on_click=settings.close).props("flat no-caps")
        with ui.dialog() as logs, ui.card().classes("ok-card w-full max-w-3xl"):
            log_title = ui.label().classes("text-xl font-semibold")
            ui.label(
                t(
                    "This log shows startup messages and errors. Each app runs at its own local address. Use Open app on the project card to view it.",
                    "Здесь видны сообщения о запуске и ошибках. У каждого приложения свой локальный адрес. Чтобы перейти к нему, нажмите «Открыть приложение» на карточке проекта.",
                )
            ).classes("ok-muted")
            output = ui.label().classes(
                "w-full whitespace-pre-wrap break-all font-mono text-xs max-h-80 overflow-auto"
            )
            ui.button(t("Close"), on_click=logs.close).props("no-caps")

        recent_only = favorites_only = False

        def reset_filters() -> None:
            nonlocal recent_only, favorites_only
            recent_only = favorites_only = False
            recent_button.props('aria-pressed="false"')
            favorites_button.props('aria-pressed="false"')
            state_filter.set_value("all")
            search.set_value("")
            sync()

        def created(project: str) -> None:
            reset_filters()
            ui.run_javascript(f"""requestAnimationFrame(() => {{
                const action = document.querySelector('[data-project="{project}"] [data-start]');
                action?.focus({{preventScroll:true}});
                action?.scrollIntoView({{block:'center', behavior:
                    matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'}});
            }})""")

        pick = starter_dialog(created)

        # Issue the document-scoped upload cookie before the dialog is mounted.
        ui.context.client.request.state.ok_upload_client = ui.context.client.id

        def restore_dialog() -> None:
            blob = b""

            def reject() -> None:
                nonlocal blob
                blob = b""
                submit.disable()
                message.set_text(
                    t(
                        "Choose a .nkbackup file up to 512,000 bytes.",
                        "Выберите файл .nkbackup размером до 512 000 байт.",
                    )
                )

            def failed() -> None:
                reject()
                message.set_text(
                    t(
                        "Upload failed. Reload Workspace and retry.",
                        "Не удалось загрузить файл. Обновите страницу и повторите попытку.",
                    )
                )

            def choose_again() -> None:
                nonlocal blob
                blob = b""
                submit.disable()
                selected_file.set_text("")
                message.set_text("")
                replace_file.set_visibility(False)
                upload.set_visibility(True)

            async def accept(event: events.UploadEventArguments) -> None:
                nonlocal blob
                if event.file.size() > backup.LIMIT:
                    reject()
                    return
                blob = await event.file.read()
                upload.reset()
                upload.set_visibility(False)
                selected_file.set_text(
                    f"{event.file.name} · {len(blob):,} {t('bytes', 'байт')}"
                )
                replace_file.set_visibility(True)
                message.set_text("")
                submit.enable()

            async def restore_copy() -> None:
                key = target.value.strip()
                submit.disable()
                try:
                    await manager.restore_backup(key, blob)
                except ValueError as exc:
                    message.set_text(t(str(exc)))
                except (OSError, sqlite3.Error):
                    message.set_text(
                        t(
                            "Could not write project. Check available disk space.",
                            "Не удалось записать проект. Проверьте свободное место на диске.",
                        )
                    )
                else:
                    dialog.close()
                    reset_filters()
                    ui.notify(
                        t(
                            f"Restored {key} as a stopped project.",
                            f"Проект {key} восстановлен и готов к запуску.",
                        )
                    )
                    return
                submit.enable()

            with ui.dialog() as dialog, ui.card().classes("ok-card w-full max-w-lg"):
                ui.label(t("Restore backup")).classes("text-2xl")
                ui.label(
                    t(
                        "Restore a trusted Builder backup into a new folder. The original stays untouched.",
                        "Выберите резервную копию из надёжного источника. Проект будет восстановлен в новой папке.",
                    )
                )
                target = (
                    ui.input(t("New project name", "Название нового проекта"))
                    .props("autofocus outlined maxlength=48")
                    .classes("w-full")
                )
                upload = (
                    ui.upload(
                        label=t("Choose backup", "Выберите резервную копию"),
                        auto_upload=True,
                        max_file_size=backup.LIMIT,
                        on_upload=accept,
                        on_rejected=reject,
                    )
                    .props('accept=".nkbackup" flat bordered')
                    .on("failed", failed)
                    .classes("w-full")
                )
                selected_file = ui.label().props("role=status").classes("break-all")
                replace_file = ui.button(
                    t("Choose another file", "Выбрать другой файл"),
                    on_click=choose_again,
                ).props("flat no-caps")
                replace_file.set_visibility(False)
                message = (
                    ui.label().props("role=alert").classes("text-negative break-all")
                )
                with ui.row():
                    submit = ui.button(
                        t("Restore as new project", "Восстановить как новый проект"),
                        on_click=restore_copy,
                    ).props("no-caps")
                    submit.disable()
                    ui.button(t("Cancel"), on_click=dialog.close).props("flat no-caps")
            dialog.on("hide", dialog.delete)
            dialog.open()

        with ui.element("section").classes("workspace-start"):
            ui.label(
                t(
                    "Design a page visually. Neskit generates the Python code. Run your app locally or download app.py.",
                    "Соберите страницу в конструкторе. Neskit создаст код на Python. Запустите приложение на компьютере или скачайте app.py.",
                )
            ).classes("workspace-intro")
            with ui.row().classes("start-links"):
                ui.link(t("Blank canvas", "Пустой холст"), "/builder?example=blank")
                ui.link(t("Choose a layout", "Выбрать макет"), "/layouts")
        with ui.row().classes("project-head items-center"):
            ui.label(t("Projects")).classes("section-title").props(
                "role=heading aria-level=2 tabindex=-1"
            )
            search = ui.input(t("Filter projects", "Поиск проектов")).props(
                "outlined dense clearable"
            )

            def toggle_recent() -> None:
                nonlocal recent_only
                recent_only = not recent_only
                recent_button.props(f'aria-pressed="{str(recent_only).lower()}"')
                sync()

            recent_button = (
                ui.element("button")
                .props('type="button" aria-pressed="false"')
                .on("click", toggle_recent)
                .classes("recent-filter")
            )
            with recent_button:
                ui.label(t("Recent", "Недавние"))

            def toggle_favorites() -> None:
                nonlocal favorites_only
                favorites_only = not favorites_only
                favorites_button.props(f'aria-pressed="{str(favorites_only).lower()}"')
                sync()

            favorites_button = (
                ui.element("button")
                .props('type="button" aria-pressed="false"')
                .on("click", toggle_favorites)
                .classes("favorites-filter")
            )
            with favorites_button:
                ui.label(t("Favorites", "Избранное"))
            states = ("Starting", "Running", "Stopping", "Stopped", "Failed")
            state_filter = (
                ui.select(
                    {
                        "all": t("All states", "Все состояния"),
                        **{s: t(s) for s in states},
                    },
                    value="all",
                    label=t("Project status", "Состояние проекта"),
                )
                .props("outlined dense")
                .classes("project-state")
            )
            ui.button(t("New project"), on_click=lambda: pick("counter")).props(
                "no-caps"
            ).classes("primary-action")
            ui.button(t("Restore backup"), on_click=restore_dialog).props(
                "outline no-caps"
            )
        ui.label(
            f"{t('Folder', 'Папка')} · {manager.root.name or manager.root.anchor}"
        ).classes("root-path").tooltip(str(manager.root))
        last_view: tuple = ()

        def project_card(key: str, project: Project) -> None:
            def favorite() -> None:
                try:
                    manager.toggle_favorite(key)
                except ValueError as exc:
                    ui.notify(t(str(exc)), type="negative")
                except OSError:
                    ui.notify(
                        t("Cannot save favorites.", "Не удалось сохранить избранное."),
                        type="negative",
                    )
                sync()

            async def download() -> None:
                try:
                    data = await manager.download_backup(key)
                except ValueError as exc:
                    ui.notify(t(str(exc)), type="negative")
                except (sqlite3.Error, OSError):
                    ui.notify(
                        t(
                            "Could not read the project or database.",
                            "Не удалось прочитать проект или базу данных.",
                        ),
                        type="negative",
                    )
                else:
                    ui.download.content(
                        data, f"{key}.nkbackup", media_type="application/octet-stream"
                    )

            def configure() -> None:
                nonlocal selected
                selected = project
                heading.set_text(f"{t('Settings')} · {key}")
                port.set_value(str(project.port))
                settings.open()

            def show_logs() -> None:
                nonlocal selected
                selected = project
                log_title.set_text(f"{t('Logs')} · {key}")
                logs.open()
                sync()

            def start() -> None:
                try:
                    manager.start(key)
                except ValueError as exc:
                    ui.notify(t(str(exc)), type="negative")
                sync()

            with (
                ui.row()
                .classes("project-line items-center")
                .props(f'role=group aria-label="{key}" data-project="{key}"')
            ):
                marked = key in manager.favorites
                label = t("Favorite", "Избранное")
                with (
                    ui.element("button")
                    .classes("project-favorite")
                    .props(
                        f'type="button" aria-label="{label}: {key}" aria-pressed="{str(marked).lower()}"'
                    )
                    .on("click", favorite)
                ):
                    ui.icon("star" if marked else "star_border", size="24px").props(
                        "aria-hidden=true"
                    )
                with ui.column().classes("project-name gap-1"):
                    ui.label(key).classes("text-xl")
                    ui.label(t(project.template)).classes("ok-muted")
                ui.label(
                    f"{t(project.state)} · {project.address.rsplit(':', 1)[-1].strip('/') if project.address else project.port or t('Auto')}"
                ).classes("project-status")
                if project.address:
                    ui.link(
                        t("Open app", "Открыть приложение"),
                        project.address,
                        new_tab=True,
                    ).props("rel=noopener")
                with ui.row().classes("gap-1 ml-auto"):
                    if project.template == "builder":
                        ui.button(
                            t("Edit project", "Редактировать"),
                            on_click=lambda: ui.navigate.to(f"/builder?project={key}"),
                        ).props("outline no-caps")
                    if project.active:
                        ui.button(t("Stop", "Остановить"), on_click=project.stop).props(
                            "no-caps data-run"
                        )
                    else:
                        ui.button(t("Start", "Запустить"), on_click=start).props(
                            "no-caps data-run data-start"
                        )
                        ui.button(t("Settings"), on_click=configure).props(
                            "flat no-caps"
                        )
                        if project.template == "builder":
                            ui.button(
                                t("Backup", "Создать копию"), on_click=download
                            ).props("flat no-caps").tooltip(
                                t(
                                    "Includes unencrypted records, history and port",
                                    "В копии будут незашифрованные данные, история и порт",
                                )
                            )
                    ui.button(t("Logs"), on_click=show_logs).props("flat no-caps")

        @ui.refreshable
        def projects() -> None:
            query = (search.value or "").strip().lower()
            keys = manager.recent if recent_only else reversed(manager.projects)
            matches = []
            for key in keys:
                project = manager.projects[key]
                if favorites_only and key not in manager.favorites:
                    continue
                if state_filter.value not in ("all", project.state):
                    continue
                if query in f"{key} {project.template} {t(project.template)}".lower():
                    matches.append((key, project))
            if favorites_only and not manager.favorites:
                ui.label(
                    t(
                        "Select the star on a project to add it here.",
                        "Нажмите звезду на карточке проекта, чтобы добавить его сюда.",
                    )
                ).classes("empty").props('role="status"')
            elif recent_only and not manager.recent:
                ui.label(
                    t(
                        "Start an app or edit a project to see it here.",
                        "Запустите приложение или откройте проект в редакторе, чтобы он появился здесь.",
                    )
                ).classes("empty").props('role="status"')
            elif not matches:
                ui.label(
                    t("No matches", "Ничего не найдено")
                    if query or favorites_only or state_filter.value != "all"
                    else t(
                        "Your saved apps will appear here. Select Start, then Open app to use one.",
                        "Здесь появятся сохранённые приложения. Нажмите «Запустить», затем «Открыть приложение».",
                    )
                ).classes("empty")
            with ui.column().classes("project-list gap-0"):
                for key, project in matches:
                    project_card(key, project)

        def sync(*, initial: bool = False) -> None:
            nonlocal last_view
            if logs.value and selected:
                output.set_text(
                    "\n".join(selected.logs) or t("No logs yet.", "Журнал пока пуст.")
                )
            view = (
                search.value,
                favorites_only,
                manager.favorites,
                state_filter.value,
                manager.recent if recent_only else None,
                *(
                    (key, p.state, p.port, p.address)
                    for key, p in manager.projects.items()
                ),
            )
            if view != last_view:
                last_view = view
                count = sum(p.active for p in manager.projects.values())
                stats.set_text(
                    f"Проектов: {len(manager.projects)}\nЗапущено: {count} из 4"
                    if ru()
                    else f"{len(manager.projects)} {'project' if len(manager.projects) == 1 else 'projects'}\n{count} of 4 running"
                )
                if initial:
                    projects()
                else:
                    projects.refresh()

        sync(initial=True)
        search.on_value_change(sync)
        state_filter.on_value_change(sync)
        ui.timer(0.5, sync)
        with ui.column().classes("templates"):
            with ui.row().classes("w-full items-center"):
                ui.label(t("Templates")).classes("section-title").props(
                    "role=heading aria-level=2 tabindex=-1"
                )
                ui.link(t("Builder layouts"), "/layouts").classes("text-lg")
            ui.label(
                t(
                    "These are working Python examples. Preview one or select its name to create a copy you can edit in app.py.",
                    "Это примеры приложений на Python. Откройте предпросмотр или нажмите на название, чтобы создать копию для редактирования в app.py.",
                )
            ).classes("ok-muted")

            def option(key: str, description: str) -> None:
                with ui.column().classes("starter"):
                    ui.button(t(key), on_click=lambda: pick(key)).props(
                        "flat no-caps align=left"
                    )
                    ui.label(t(description)).classes("ok-muted")
                    ui.link(t("Live preview"), f"/preview/{key}").classes(
                        "preview-link"
                    )

            with grid(2):
                for key, description in CATALOG.items():
                    option(key, description)
        ui.run_javascript("""
            // A status update rebuilds the project rows, including their controls.
            // Removing a focused node does not reliably send a blur event.
            let tracked = null;
            const restoreFocus = new MutationObserver(() => {
                if (!tracked || tracked.control.isConnected) return;
                const {key, label} = tracked;
                tracked = null;
                restoreFocus.disconnect();
                if (document.activeElement !== document.body) return;
                const row = document.querySelector(`[data-project="${CSS.escape(key)}"]`);
                if (!row) {
                    document.querySelector('.favorites-filter')?.focus();
                    return;
                }
                const actions = [...row.querySelectorAll('button,a')];
                const next = actions.find(el => (el.getAttribute('aria-label') || el.textContent) === label)
                    || row.querySelector('[data-run]');
                next?.focus();
            });
            document.addEventListener('focusin', event => {
                restoreFocus.disconnect();
                tracked = null;
                const control = event.target.closest('.project-line :is(button,a)');
                if (!control) return;
                const key = control.closest('.project-line').dataset.project;
                tracked = {control, key, label: control.getAttribute('aria-label') || control.textContent};
                restoreFocus.observe(document.body, {subtree:true, childList:true});
                control.addEventListener('blur', () => requestAnimationFrame(() => {
                    if (tracked?.control === control && control.isConnected && document.activeElement !== control) {
                        tracked = null;
                        restoreFocus.disconnect();
                    }
                }), {once:true});
            });
            // Track the initial Start focus too, before Enter rebuilds the card.
            const sections = {'#projects': '.project-head', '#templates': '.templates'};
            const saved = location.hash.startsWith('#projects/');
            const section = saved ? sections['#projects'] : sections[location.hash];
            if (section) {
                const target = document.querySelector(section);
                const key = location.hash.slice('#projects/'.length);
                const card = saved && document.querySelector(`[data-project="${CSS.escape(key)}"]`);
                if (saved) history.replaceState(history.state, '', '#projects');
                const action = card && card.querySelector('[data-start]');
                (action || target.querySelector('.section-title')).focus({preventScroll:true});
                (action || target).scrollIntoView({block: action ? 'center' : 'start'});
            }
        """)

    return app
