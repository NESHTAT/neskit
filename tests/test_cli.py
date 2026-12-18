import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from importlib.metadata import version

import pytest

from neskit.cli import main
from neskit.starters import CATALOG, source


def test_templates(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    def invoke(*args):
        monkeypatch.setattr(sys, "argv", ["neskit", *args])
        main()
        return capsys.readouterr().out

    names = invoke("templates")
    for name in CATALOG:
        assert name in names
        invoke("create", name, "-t", name)
        app = tmp_path / name / "app.py"
        assert app.read_text() == source(name)
        assert "Syntax OK" in invoke("check", str(app))
    with pytest.raises(SystemExit):
        invoke("create", "bad", "-t", "missing")
    assert not (tmp_path / "bad").exists()
    script = tmp_path / "app.py"
    script.write_text("raise RuntimeError('must not execute')")
    assert "Syntax OK" in invoke("check")
    script.write_text("def broken(:")
    with pytest.raises(SystemExit):
        invoke("check")
    assert "app.py:1:" in capsys.readouterr().err
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        with pytest.raises(SystemExit):
            invoke("doctor", "--port", str(sock.getsockname()[1]), "--json")
        report = json.loads(capsys.readouterr().out)
        assert not report["ready"] and report["packages"]["nicegui"]


def test_dev_reload(tmp_path):
    env = os.environ.copy()
    env.pop("PYTEST_CURRENT_TEST", None)
    command = [sys.executable, "-m", "neskit"]

    def cli(*args, success=True):
        run = subprocess.run(
            [*command, *args],
            env=env,
            cwd=tmp_path,
            text=True,
            capture_output=True,
            timeout=12,
        )
        assert (run.returncode == 0) == success, run.stderr
        return run.stdout if success else run.stderr

    assert cli("version").strip() == version("neskit")
    assert "Port must" in cli("doctor", "--port", "65536", success=False)
    assert "existing Python file" in cli("run", "missing.py", success=False)
    cli("create", "work")
    app = tmp_path / "work" / "app.py"
    initial = app.read_text()
    assert "Cannot create" in cli("create", "work", success=False)
    assert app.read_text() == initial
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
        assert "Cannot bind" in cli("doctor", "--port", port, success=False)
    assert "Ready" in cli("doctor", "--port", port)
    proc = subprocess.Popen([*command, "dev", "--port", port], env=env, cwd=app.parent)

    def wait_page(title):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and proc.poll() is None:
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/", timeout=1
                ) as response:
                    if title.encode() in response.read():
                        return
            except (OSError, urllib.error.URLError):
                pass
            time.sleep(0.1)
        raise AssertionError(f"Could not load {title}")

    try:
        wait_page("My application")
        app.write_text(initial.replace("My application", "Updated title"))
        wait_page("Updated title")
    finally:
        proc.send_signal(signal.SIGINT)
        assert proc.wait(timeout=12) == 0
