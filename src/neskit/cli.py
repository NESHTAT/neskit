import argparse
import json
import os
import runpy
import shlex
import socket
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from .core import App, text, title
from .starters import CATALOG, source


def _installed(package: str) -> str | None:
    try:
        return version(package)
    except PackageNotFoundError:
        return None


def _launch(script: Path | None, port: int | None, show: bool, *, command: str) -> None:
    if port is not None:
        os.environ["_NESKIT_CLI_PORT"] = str(port)
    if show:
        os.environ["_NESKIT_CLI_OPEN"] = "1"
    if command == "studio":
        from .studio import studio

        studio().run()
    elif command == "gallery":
        from .gallery import gallery

        gallery().run()
    elif script is None:
        app = App("Neskit × НЕШТАТ")

        @app.page("/")
        def home():
            title("Hello, Neskit")
            text("From Python to product.")

        app.run()
    else:
        sys.path.insert(0, str(script.parent))
        sys.argv = [str(script)]
        runpy.run_path(str(script), run_name="__main__")


def main() -> None:
    parser = argparse.ArgumentParser(prog="neskit", description="Run local Neskit apps")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("version", help="Print the SDK version")
    commands.add_parser("templates", help="List built-in applications")
    check = commands.add_parser(
        "check", help="Check Python syntax without executing the file"
    )
    check.add_argument("file", type=Path, nargs="?", default=Path("app.py"))
    verify = commands.add_parser(
        "check-backup", help="Validate a Neskit backup without restoring it"
    )
    verify.add_argument("file", type=Path)
    verify.add_argument("--json", action="store_true", help="Print summary as JSON")
    create = commands.add_parser(
        "create", help="Create a starter app in a new directory"
    )
    create.add_argument("directory", type=Path)
    create.add_argument("-t", "--template", choices=CATALOG, default="counter")
    for command, help_text in [
        ("doctor", "Check environment and local port"),
        ("hello", "Serve a local greeting"),
        ("gallery", "Try the built-in apps and download their source"),
        ("studio", "Design a theme and export Python or JSON"),
        ("workspace", "Create and manage local apps in a browser"),
        ("run", "Run a Python application"),
        ("dev", "Run and restart on Python changes"),
    ]:
        sub = commands.add_parser(command, help=help_text)
        sub.add_argument("--port", type=int)
        if command == "workspace":
            sub.add_argument(
                "--root",
                type=Path,
                default=Path("neskit-apps"),
                help="Trusted project folder (default: ./neskit-apps)",
            )
        if command in {"run", "dev"}:
            sub.add_argument("file", type=Path, nargs="?", default=Path("app.py"))
        if command == "run":
            sub.add_argument("--reload", action="store_true")
        if command != "doctor":
            sub.add_argument("--open", action="store_true", help="Open the browser")
        else:
            sub.add_argument(
                "--json", action="store_true", help="Print machine-readable diagnostics"
            )

    args = parser.parse_args()
    if args.command == "version":
        print(version("neskit"))
        return
    if args.command == "templates":
        for name, description in CATALOG.items():
            print(f"{name:12} {description}")
        return
    if args.command == "check-backup":
        from . import backup

        if not args.file.is_file():
            parser.error("Expected an existing backup file.")
        try:
            with args.file.open("rb") as stream:
                data, _ = backup.unpack(stream.read(backup.LIMIT + 1))
        except OSError:
            parser.error("Cannot read backup file.")
        except ValueError as exc:
            parser.error(str(exc))
        summary = {
            "revisions": len(data["history"]),
            "records": len(data["rows"]),
            "port": data["port"],
        }
        if args.json:
            print(json.dumps(summary))
        else:
            print(
                f"Backup OK: {summary['revisions']} revisions, "
                f"{summary['records']} records, port {summary['port'] or 'auto'}"
            )
        return
    if args.command == "check":
        if args.file.suffix != ".py" or not args.file.is_file():
            parser.error(f"Expected an existing Python file: {args.file}")
        try:
            compile(args.file.read_bytes(), str(args.file), "exec", dont_inherit=True)
        except SyntaxError as exc:
            parser.error(f"{args.file}:{exc.lineno}:{exc.offset}: {exc.msg}")
        except OSError as exc:
            parser.error(str(exc))
        print(f"Syntax OK: {args.file}")
        return
    if args.command == "create":
        try:
            code = source(args.template)
            args.directory.mkdir(parents=True, exist_ok=False)
            path = args.directory / "app.py"
            with path.open("x", encoding="utf-8") as file:
                file.write(code)
        except OSError as exc:
            parser.error(f"Cannot create app: {exc}")
        print(f"Created {path}. Run: neskit run {shlex.quote(str(path))}")
        return
    try:
        port = (
            args.port
            if args.port is not None
            else int(os.getenv("NESKIT_PORT", "8080"))
        )
    except ValueError:
        parser.error("NESKIT_PORT must be a number")
    if not 1 <= port <= 65535:
        parser.error("Port must be between 1 and 65535")
    if args.command == "doctor":
        packages = {
            name: _installed(name)
            for name in (
                "neskit",
                "nicegui",
                "httpx",
                "httpx-sse",
                "pandas",
                "polars",
                "openpyxl",
                "defusedxml",
            )
        }
        problem = None
        try:
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", port))
        except OSError as exc:
            problem = f"Cannot bind port {port}: {exc}"
        if args.json:
            print(
                json.dumps(
                    {
                        "python": sys.version.split()[0],
                        "packages": packages,
                        "port": port,
                        "ready": problem is None,
                        "error": problem,
                    }
                )
            )
            if problem:
                raise SystemExit(2)
            return
        print(
            f"Python {sys.version.split()[0]} · Neskit {packages['neskit']} · NiceGUI {packages['nicegui']}"
        )
        for name, installed in packages.items():
            if name not in {"neskit", "nicegui"}:
                print(f"{name:12} {installed or 'not installed (optional)'}")
        if problem:
            parser.error(problem)
        print(f"Ready: 127.0.0.1:{port}")
        return
    if args.command == "workspace":
        from .workspace import Workspace, dashboard

        try:
            manager = Workspace(args.root.expanduser())
        except OSError as exc:
            parser.error(f"Cannot open workspace: {exc}")
        if args.open:
            os.environ["_NESKIT_CLI_OPEN"] = "1"
        dashboard(manager).run(port=port)
        return
    script = args.file.resolve() if hasattr(args, "file") else None
    if script is not None and (script.suffix != ".py" or not script.is_file()):
        parser.error(f"Expected an existing Python file: {script}")
    if args.command == "dev" or getattr(args, "reload", False):
        from watchfiles import PythonFilter, run_process

        assert script is not None
        # NiceGUI only starts a server in MainProcess. Use a fresh interpreter
        # instead of watchfiles' multiprocessing callable mode.
        child = [sys.executable, "-m", "neskit", "run", str(script)]
        if args.port is not None:
            child.extend(["--port", str(args.port)])
        if args.open:
            child.append("--open")
        run_process(
            script.parent,
            target=shlex.join(child),
            target_type="command",
            watch_filter=PythonFilter(),
            debounce=300,
        )
    else:
        _launch(script, args.port, args.open, command=args.command)
