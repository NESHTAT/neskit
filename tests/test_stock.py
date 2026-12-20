import asyncio
import json
import sqlite3
from dataclasses import replace

import pytest

from neskit import backup
from neskit.builder import FORMAT, python_source, restore, serialize
from neskit.layouts import stock_ledger
from neskit.records_table import RecordsTable
from neskit.storage import Conflict, InUse
from neskit.workspace import Workspace


def test_stock_schema():
    draft = stock_ledger()
    assert restore(serialize(draft)) == draft
    compile(python_source(draft), "app.py", "exec")
    with pytest.raises(ValueError):
        restore(serialize(draft).replace(FORMAT, "neskit/14"))
    with pytest.raises(ValueError):
        replace(draft.blocks[0], stock="SKU")


def test_stock_transactions(tmp_path):
    async def run():
        draft = stock_ledger()
        block = draft.blocks[0]
        workspace = Workspace(tmp_path)
        workspace.create_draft("demo", draft)

        def open_table(project="demo"):
            path = workspace.projects[project].directory / "app.sqlite3"
            return RecordsTable(block.uid, block.value, path=path, stock=block.stock)

        a = open_table()
        values = {"Product": "Demo", "SKU": "A", "Balance": "999"}
        await a.write(values)
        await a.reload()
        assert a.entries[0].data["Balance"] == 0
        await a.move(a.entries[0], 10)
        b = open_table()
        await asyncio.gather(a.reload(), b.reload())
        results = await asyncio.gather(
            a.move(a.entries[0], -7), b.move(b.entries[0], -7), return_exceptions=True
        )
        assert results.count(None) == 1
        assert sum(isinstance(e, Conflict) for e in results) == 1
        with pytest.raises(Conflict):
            await a.write(values, a.entries[0])
        await a.reload()
        item = a.entries[0]
        assert item.data["Balance"] == 3
        for invalid in (-4, 0, True, 10**14 - 1):
            with pytest.raises(ValueError):
                await a.move(item, invalid)
        with pytest.raises(InUse):
            await a.remove(item)
        with sqlite3.connect(a.store.path) as db:
            db.execute(
                "CREATE TRIGGER reject_log BEFORE INSERT ON neskit_records BEGIN SELECT RAISE(ABORT, 'busy'); END"
            )
        with pytest.raises(sqlite3.IntegrityError):
            await a.move(item, 5)
        await a.reload()
        assert a.entries == [item]
        await a.write(
            {**values, "Product": "Updated"},
            replace(item, data={**item.data, "Balance": 999}),
        )
        blob = await workspace.download_backup("demo")
        raw, _ = backup.unpack(blob)
        row = raw["rows"][0]
        row[-1] = json.dumps({**json.loads(row[-1]), "Balance": 1})
        with pytest.raises(ValueError, match="balance"):
            backup._validate(raw)
        await workspace.restore_backup("copy", blob)
        restored = open_table("copy")
        await restored.reload()
        assert restored.entries[0].data["Balance"] == 3
        assert [m.data["delta"] for m in await restored.history()] == [-7, 10]

    asyncio.run(run())
