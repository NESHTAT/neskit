import asyncio
from dataclasses import replace

import pytest

from neskit import backup
from neskit.builder import FORMAT, restore, serialize
from neskit.data_manager import shared_tables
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


def test_shared_child_tables_in_legacy_project():
    draft = client_orders()
    orders = draft.pages[0]
    archive = replace(orders, name="Archive", path="/archive")
    shared = replace(draft, pages=(orders, archive))
    legacy = restore(serialize(shared).replace(FORMAT, "neskit/32"))
    assert shared_tables(legacy) == {(1, 0), (2, 0)}
    same = replace(archive.blocks[0], parent_display="Region")
    assert shared_tables(
        replace(shared, pages=(orders, replace(archive, blocks=(same,))))
    ) == {(1, 0), (2, 0)}
    independent = replace(same, uid="archive_orders")
    assert not shared_tables(
        replace(shared, pages=(orders, replace(archive, blocks=(independent,))))
    )


def test_preview_parent_display_roundtrip():
    async def run():
        parent = ("clients", "Name:text,Region:text", "Customer")
        orders = RecordsTable("orders", "Note:text", parent=parent)
        await orders.parent.write({"Name": "Ada", "Region": "East"})
        key = orders.parent.entries[0].id
        await orders.write({"Note": "Demo", PARENT: key})
        original = orders.entries.copy()
        for spec, label in [(parent + ("", "Region"), "East"), (parent, "Ada")]:
            orders = RecordsTable(
                "orders",
                "Note:text",
                parent=spec,
                previous=orders,
                parent_preview=orders.parent,
            )
            await orders.reload()
            assert orders.entries == original
            assert orders.entries[0].data[PARENT] == key
            assert orders.view.get()[0]["Customer"] == f"{label} · {key[:8]}"
        changed = RecordsTable(
            "orders",
            "Note:text",
            parent=("clients", "Name:text,City:text", "Customer"),
            previous=orders,
            parent_preview=orders.parent,
        )
        await changed.reload()
        assert changed.bucket != orders.bucket
        assert not changed.entries
        assert not changed.options

    asyncio.run(run())


def test_linked_record_lifecycle(tmp_path):
    async def run():
        draft = client_orders()
        manager = Workspace(tmp_path)
        history = manager.create_draft("demo", draft)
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
        original = orders.entries.copy()
        child = replace(child, parent_display="Region")
        draft = replace(draft, pages=(replace(draft.pages[0], blocks=(child,)),))
        history.save(history.open(), draft)
        clients, orders = tables("demo")
        await orders.reload()
        assert orders.entries == original
        assert orders.options[a.id] == f"East · {a.id[:8]}"
        assert orders.options[b.id] == f"West · {b.id[:8]}"
        assert orders.view.get()[0]["Customer"] == orders.options[a.id]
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
        assert orders.entries == original
        assert orders.options[a.id] == f"East · {a.id[:8]}"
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
