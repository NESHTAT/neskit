import asyncio
import hashlib
import json
import sys
import zlib
from dataclasses import replace

import pytest

from neskit import backup
from neskit.cli import main
from neskit.layouts import order_insights
from neskit.records_table import RecordsTable
from neskit.revisions import History
from neskit.workspace import Workspace


def test_check_backup_rejects_bad_input(tmp_path, monkeypatch, capsys):
    path = tmp_path / "demo.nkbackup"
    monkeypatch.setattr(sys, "argv", ["neskit", "check-backup", str(path), "--json"])
    for blob in (None, b"broken", b"x" * (backup.LIMIT + 1)):
        if blob is not None:
            path.write_bytes(blob)
        with pytest.raises(SystemExit) as exc:
            main()
        assert exc.value.code == 2
        captured = capsys.readouterr()
        assert not captured.out and "error:" in captured.err
    assert list(tmp_path.iterdir()) == [path]


def test_restore_in_another_workspace(tmp_path):
    async def run():
        src = Workspace(tmp_path / "source")
        src.create_draft("orders", order_insights())
        project = src.projects["orders"]
        project.configure(9187)
        history = History(project.directory)
        first = history.open()
        block = first.draft.blocks[1]
        table = RecordsTable(
            block.uid, block.value, path=project.directory / "app.sqlite3"
        )
        await table.write(
            {"Customer": "Тест", "Region": "West", "Units": "4", "Amount": "42.50"}
        )
        await table.reload()
        await table.write(
            {"Customer": "Тест", "Region": "East", "Units": "5", "Amount": "67.25"},
            table.entries[0],
        )
        await table.reload()
        second = history.save(first, replace(first.draft, home="Ledger"))
        (project.directory / ".env").write_text("private fixture")
        blob = await src.download_backup("orders")
        dst = Workspace(tmp_path / "destination")
        await dst.restore_backup("copy", blob)
        copy = Workspace(dst.root).projects["copy"]
        assert copy.port == 9187 and not copy.active
        assert not (copy.directory / ".env").exists()
        restored = History(copy.directory)
        assert restored.get(1) == first and restored.open() == second
        other = RecordsTable(
            block.uid, block.value, path=copy.directory / "app.sqlite3"
        )
        await other.reload()
        assert other.entries == table.entries and other.entries[0].revision == 2
        with pytest.raises(ValueError, match="already"):
            await dst.restore_backup("copy", blob)
        with pytest.raises(ValueError):
            await dst.restore_backup("../elsewhere", blob)
        history.script.write_text("# custom code")
        with pytest.raises(ValueError, match="Manual Python"):
            await src.download_backup("orders")
        assert history.script.read_text() == "# custom code"

    asyncio.run(run())


def test_backup_rejects_bad_data_before_publication(tmp_path):
    async def run():
        manager = Workspace(tmp_path)
        manager.create_draft("source", order_insights())
        blob = await manager.download_backup("source")
        data, _ = backup.unpack(blob)

        def pack(obj):
            raw = json.dumps(obj).encode()
            return backup.MAGIC + hashlib.sha256(raw).digest() + zlib.compress(raw)

        for bad in (
            blob[:-1],
            blob + b"extra",
            blob.replace(backup.MAGIC, b"wrong", 1),
            pack({**data, "script": "print('unexpected')"}),
            pack({**data, "port": 1}),
            pack({**data, "history": [["not a draft", 0]]}),
            pack({**data, "rows": [[1, "unknown", "a" * 32, 1, "{}"]]}),
            pack("x" * backup.RAW_LIMIT),
        ):
            with pytest.raises(ValueError, match="Invalid"):
                await manager.restore_backup("copy", bad)
            assert list(manager.projects) == ["source"]
            assert [p.name for p in tmp_path.iterdir()] == ["source"]

    asyncio.run(run())
