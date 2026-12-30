import asyncio
import json
import os
import socket
import sqlite3
from contextlib import closing

import pytest
from playwright.async_api import async_playwright, expect

from neskit.data_manager import database
from neskit.layouts import client_orders, order_insights
from neskit.workspace import Workspace


def test_data_manager_checks_revision_and_database(tmp_path):
    history = Workspace(tmp_path).create_draft("OrderBook", order_insights())
    first = history.open()
    path = database(history, first)
    assert path == history.directory / "app.sqlite3" and not path.exists()
    latest = history.save(first, client_orders())
    with pytest.raises(ValueError, match="Reopen"):
        database(history, first)
    path.with_name("app.sqlite3-wal").mkdir()
    with pytest.raises(ValueError, match="regular"):
        database(history, latest)


def test_catalog(tmp_path):
    manager = Workspace(tmp_path)
    for bad in ["..", "../outside", "top/folder", "bad name", "x" * 49]:
        with pytest.raises(ValueError):
            manager.create(bad, "counter")
    manager.create("budget", "finance")
    project = manager.projects["budget"]
    project.configure(8101)
    with pytest.raises(ValueError):
        manager.create("budget", "table")
    with pytest.raises(ValueError):
        project.configure(65536)
    (tmp_path / "other").mkdir()
    (tmp_path / "other/app.py").write_text("raise RuntimeError")
    (tmp_path / "other/.neskit.json").write_text(
        json.dumps({"template": "missing", "port": 0})
    )
    restored = Workspace(tmp_path)
    assert list(restored.projects) == ["budget"]
    assert restored.projects["budget"].port == 8101
    assert restored.projects["budget"].template == "finance"


def test_favorites_persist_and_reject_failed_writes(tmp_path):
    manager = Workspace(tmp_path)
    manager.create("Atlas", "counter")
    manager.create("Notes", "counter")
    manager.toggle_favorite("Notes")
    manager.toggle_favorite("Atlas")
    reopened = Workspace(tmp_path)
    assert reopened.favorites == {"Atlas", "Notes"}
    reopened.toggle_favorite("Notes")
    assert Workspace(tmp_path).favorites == {"Atlas"}
    path = tmp_path / ".neskit-favorites.json"
    path.write_text('["missing", {}, "Atlas","Atlas"]')
    assert Workspace(tmp_path).favorites == {"Atlas"}
    path.write_text("invalid")
    assert not Workspace(tmp_path).favorites
    with pytest.raises(OSError):
        reopened.toggle_favorite("Notes")
    assert path.read_text() == "invalid"
    path.write_text('["Notes"]')
    reopened.toggle_favorite("Atlas")
    assert reopened.favorites == {"Atlas", "Notes"}
    reopened.toggle_favorite("Notes")
    path.unlink()
    path.mkdir()
    with pytest.raises(OSError):
        reopened.toggle_favorite("Notes")
    assert reopened.favorites == {"Atlas"}


def test_recent_projects(tmp_path):
    manager = Workspace(tmp_path)
    for key in "abcdef":
        manager.create(key, "counter")
        manager.remember(key)
    manager.remember("c")
    assert Workspace(tmp_path).recent == ("c", "f", "e", "d", "b")
    path = tmp_path / ".neskit-recent.json"
    path.write_text('["missing", "a", "a", {}, "b"]')
    assert Workspace(tmp_path).recent == ("a", "b")
    path.write_text("invalid")
    assert Workspace(tmp_path).recent == ()
    path.unlink()
    path.mkdir()
    manager.remember("a")
    assert manager.recent[0] == "a" and path.is_dir()


def test_busy_port_and_shutdown(tmp_path, monkeypatch):
    monkeypatch.setenv("NICEGUI_PORT", "8096")
    monkeypatch.setenv("NICEGUI_HOST", "localhost")
    monkeypatch.setenv("NICEGUI_PROTOCOL", "https")
    # NiceGUI skips normal server startup inside a pytest process.
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)

    async def run():
        manager = Workspace(tmp_path)
        manager.create("test", "counter")
        project = manager.projects["test"]
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            project.configure(sock.getsockname()[1])
            manager.start("test")
            await project.task
            assert project.state == "Failed" and not project.address and project.logs
            assert not manager.recent
        project.configure(0)
        manager.start("test")
        try:
            async with asyncio.timeout(15):
                while project.state == "Starting":
                    await asyncio.sleep(0.05)
            assert project.state == "Running", project.logs
            assert manager.recent == ("test",)
            assert not any("Ignoring NICEGUI_" in line for line in project.logs)
            process = project.process
            manager.start("test")
            assert project.process is process
        finally:
            await manager.shutdown()
        assert process.returncode is not None
        assert not project.active and not project.address and project.state == "Stopped"

    asyncio.run(run())


def test_order_recovery_after_lock_and_process_exit(tmp_path, monkeypatch):
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    manager = Workspace(tmp_path)
    manager.create_draft("recovery", order_insights())
    project = manager.projects["recovery"]
    database = project.directory / "app.sqlite3"

    async def start():
        manager.start("recovery")
        async with asyncio.timeout(20):
            while project.state == "Starting":
                await asyncio.sleep(0.05)
        assert project.state == "Running", list(project.logs)

    async def run():
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                headless=True,
                channel=os.getenv("BROWSER_CHANNEL", "chrome"),
                args=["--disable-gpu"],
            )
            try:
                await start()
                page = await browser.new_page()
                page.set_default_timeout(10000)
                await page.goto(project.address)
                await expect(page.get_by_text("0 records", exact=True)).to_be_visible()
                await page.get_by_role("button", name="Add record").click()
                fields = {
                    "Customer": "Demo Finch",
                    "Region": "West",
                    "Units": "4",
                    "Amount": "42.50",
                }
                for label, value in fields.items():
                    await page.get_by_label(label, exact=True).fill(value)
                save = page.get_by_role("button", name="Save record")
                with closing(sqlite3.connect(database)) as db:
                    db.execute("BEGIN IMMEDIATE")
                    await save.click()
                    await expect(
                        page.get_by_text("Write failed.", exact=False)
                    ).to_be_visible(timeout=10000)
                    for label, value in fields.items():
                        await expect(
                            page.get_by_label(label, exact=True)
                        ).to_have_value(value)
                    assert db.execute(
                        "SELECT COUNT(*) FROM neskit_records"
                    ).fetchone() == (0,)
                    db.rollback()
                await save.click()
                await expect(
                    page.get_by_role("cell", name="Demo Finch")
                ).to_be_visible()

                # Only kill the child created for this temporary project.
                child = project.process
                assert child is not None
                child.kill()
                await asyncio.wait_for(project.task, timeout=10)
                assert project.state == "Failed" and not project.address
                await page.close()
                await start()
                restored = await browser.new_page()
                await restored.goto(project.address + "insights")
                await expect(
                    restored.get_by_text("Total: 42.50", exact=False)
                ).to_be_visible()
                await expect(
                    restored.get_by_text(
                        "Sum of Units by Region · Total: 4", exact=True
                    )
                ).to_be_visible()
                with closing(sqlite3.connect(database)) as db:
                    assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
                    assert db.execute(
                        "SELECT COUNT(*) FROM neskit_records"
                    ).fetchone() == (1,)
            finally:
                await manager.shutdown()
                await browser.close()

    asyncio.run(run())
