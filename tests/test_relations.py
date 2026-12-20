import asyncio
from dataclasses import replace

import pytest

from neskit import backup
from neskit.builder import FORMAT, restore, serialize
from neskit.layouts import client_orders
from neskit.records_table import RecordsTable
from neskit.storage import PARENT, Conflict, InUse
from neskit.workspace import Workspace


def test_parent_required_across_pages():
    draft = client_orders()
    assert restore(serialize(draft)) == draft
    with pytest.raises(ValueError):
        serialize(replace(draft, blocks=()))
    with pytest.raises(ValueError):
        restore(serialize(draft).replace(FORMAT, "neskit/13"))


def test_linked_record_lifecycle(tmp_path):
    async def run():
        draft = client_orders()
        manager = Workspace(tmp_path)
        manager.create_draft("demo", draft)
        parent = draft.blocks[0]
        child = draft.pages[0].blocks[0]

        def tables(name):
            path = manager.projects[name].directory / "app.sqlite3"
            return (
                RecordsTable(parent.uid, parent.value, path=path),
                RecordsTable(
                    child.uid,
                    child.value,
                    parent=child.parent_spec(draft.links()),
                    path=path,
                ),
            )

        clients, orders = tables("demo")
        for region in ("West", "East"):
            await clients.write({"Name": "Demo", "Region": region})
        await clients.reload()
        a, b = clients.entries
        data = {"Product": "Test", "Amount": "42.50", PARENT: a.id}
        with pytest.raises(ValueError, match="Choose a linked"):
            await orders.write({**data, PARENT: None})
        await orders.write(data)
        await clients.write({"Name": "New", "Region": "East"}, a)
        await orders.reload()
        assert orders.view.get()[0]["Customer"].startswith("New · ")
        with pytest.raises(Conflict):
            await orders.write({**data, PARENT: orders.entries[0].id})
        blob = await manager.download_backup("demo")
        raw, _ = backup.unpack(blob)
        raw["rows"].pop(1)
        with pytest.raises(ValueError, match="linked"):
            backup._validate(raw)
        await manager.restore_backup("copy", blob)
        clients, orders = tables("copy")
        await clients.reload()
        with pytest.raises(InUse):
            await clients.remove(clients.entries[0])
        orders.selected = a.id
        await orders.reload()
        old = orders.entries[0]
        await orders.write({**data, PARENT: b.id}, old)
        with pytest.raises(Conflict):
            await orders.write(data, old)
        await orders.reload()
        assert not orders.entries
        await clients.remove(clients.entries[0])
        with pytest.raises(Conflict):
            await orders.write(data)

    asyncio.run(run())
