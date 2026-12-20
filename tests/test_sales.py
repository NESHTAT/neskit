import asyncio
import json
import sqlite3
from dataclasses import replace

import pytest

from neskit import backup
from neskit.builder import FORMAT, restore, serialize
from neskit.layouts import sales_desk
from neskit.records_table import RecordsTable
from neskit.storage import MOVEMENT, PARENT, PRODUCT, Conflict, InUse
from neskit.workspace import Workspace


def test_sales_dependencies():
    draft = sales_desk()
    assert restore(serialize(draft)) == draft
    with pytest.raises(ValueError):
        serialize(replace(draft, pages=draft.pages[1:]))
    with pytest.raises(ValueError):
        restore(serialize(draft).replace(FORMAT, "neskit/15"))


def test_atomic_orders(tmp_path):
    async def run():
        draft = sales_desk()
        workspace = Workspace(tmp_path)
        workspace.create_draft("demo", draft)
        links = draft.links()

        def tables(project="demo"):
            path = workspace.projects[project].directory / "app.sqlite3"
            for page in draft.screens():
                b = page.blocks[0]
                yield RecordsTable(
                    b.uid,
                    b.value,
                    path=path,
                    stock=b.stock,
                    parent=b.parent_spec(links),
                    catalog=b.catalog_spec(links),
                )

        customers, stock, orders = tables()
        await customers.write({"Name": "Demo", "Region": "West"})
        await customers.reload()
        await stock.write({"Product": "Kit", "SKU": "A"})
        await stock.reload()
        product = stock.entries[0]
        await stock.move(product, 10)
        payload = {PARENT: customers.entries[0].id, PRODUCT: product.id, "Units": "7"}
        await orders.reload()
        with pytest.raises(Conflict):
            await orders.write({**payload, PARENT: product.id})
        with pytest.raises(ValueError):
            await orders.write({**payload, "Units": "11"})
        with sqlite3.connect(stock.store.path) as db:
            db.execute(
                f"CREATE TRIGGER reject_order BEFORE INSERT ON neskit_records WHEN NEW.bucket='{orders.bucket}' BEGIN SELECT RAISE(ABORT,'busy'); END"
            )
        with pytest.raises(sqlite3.IntegrityError):
            await orders.write(payload)
        with sqlite3.connect(stock.store.path) as db:
            db.execute("DROP TRIGGER reject_order")
        await stock.reload()
        assert (
            stock.entries[0].data["Balance"] == 10 and len(await stock.history()) == 1
        )
        _, _, other = tables()
        await other.reload()
        results = await asyncio.gather(
            orders.write(payload), other.write(payload), return_exceptions=True
        )
        assert (
            results.count(None) == 1
            and sum(isinstance(e, Conflict) for e in results) == 1
        )
        await orders.reload()
        assert len(orders.entries) == 1
        with pytest.raises(InUse):
            await orders.remove(orders.entries[0])
        with pytest.raises(InUse):
            await customers.remove(customers.entries[0])
        blob = await workspace.download_backup("demo")
        raw, _ = backup.unpack(blob)
        row = raw["rows"][-1]
        row[-1] = json.dumps({**json.loads(row[-1]), "Units": 5})
        with pytest.raises(ValueError, match="order movement"):
            backup._validate(raw)
        await workspace.restore_backup("copy", blob)
        _, stock, orders = tables("copy")
        await stock.reload()
        await orders.reload()
        assert stock.entries[0].data["Balance"] == 3
        assert orders.entries[0].data[MOVEMENT] == (await stock.history())[0].id
        assert orders.view.get()[0]["Products"].startswith("Kit ·")

    asyncio.run(run())
