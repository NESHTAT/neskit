import asyncio
import json
import sqlite3

import pytest

from neskit import backup, cart
from neskit.builder import restore, serialize
from neskit.layouts import order_cart
from neskit.records_table import RecordsTable
from neskit.storage import Conflict
from neskit.workspace import Workspace


def test_cart_lifecycle(tmp_path):
    async def run():
        draft = restore(serialize(order_cart()))
        links = draft.links()
        workspace = Workspace(tmp_path)
        workspace.create_draft("demo", draft)

        def tables(project="demo"):
            for page in draft.screens():
                b = page.blocks[0]
                yield RecordsTable(
                    b.uid,
                    b.value,
                    path=workspace.projects[project].directory / "app.sqlite3",
                    stock=b.stock,
                    parent=b.parent_spec(links),
                    catalog=b.catalog_spec(links),
                    price=b.price,
                )

        customers, stock, orders = tables()
        await customers.write({"Name": "Demo", "Region": "West"})
        await customers.reload()
        cid = customers.entries[0].id
        for name, price in [("A", "0.10"), ("B", "12.34")]:
            await stock.write({"Product": name, "SKU": name, "Price": price})
        await stock.reload()
        for product in stock.entries:
            await stock.move(product, 10)
        await orders.reload()
        b, a = stock.entries
        items = [(a.id, 3), (b.id, 2)]
        for invalid in [[], [(a.id, 3), (a.id, 1)], [(a.id, 1), (b.id, 11)]]:
            with pytest.raises(ValueError):
                await cart.commit(orders, cid, invalid)
        await stock.reload()
        assert [r.data["Balance"] for r in stock.entries] == [10, 10]
        assert len(await stock.history()) == 2
        await cart.commit(orders, cid, items)
        with pytest.raises(Conflict):
            await cart.commit(orders, cid, items)
        await stock.reload()
        assert [r.data["Balance"] for r in stock.entries] == [8, 7]
        await stock.write(
            {"Product": "Renamed", "Price": "123.45", "SKU": "C"}, stock.entries[0]
        )
        await orders.reload()
        assert orders.view.get()[0]["Order total"] == "24.98"
        posted = orders.entries[0]
        with sqlite3.connect(orders.store.path) as db:
            db.execute(
                f"CREATE TRIGGER reject_cancel BEFORE UPDATE ON neskit_records WHEN OLD.id='{posted.id}' BEGIN SELECT RAISE(ABORT,'busy'); END"
            )
        with pytest.raises(sqlite3.IntegrityError):
            await cart.commit(orders, "", [], posted)
        with sqlite3.connect(orders.store.path) as db:
            db.execute("DROP TRIGGER reject_cancel")
        assert len(await stock.history()) == 4
        _, _, other = tables()
        results = await asyncio.gather(
            cart.commit(orders, "", [], posted),
            cart.commit(other, "", [], posted),
            return_exceptions=True,
        )
        assert (
            results.count(None) == 1
            and sum(isinstance(e, Conflict) for e in results) == 1
        )
        blob = await workspace.download_backup("demo")
        raw, _ = backup.unpack(blob)
        row = next(row for row in raw["rows"] if row[2] == posted.id)
        data = json.loads(row[-1])
        lines = json.loads(data[cart.LINES])
        lines[0][-1] = lines[1][-1]
        data[cart.LINES] = json.dumps(lines)
        row[-1] = json.dumps(data)
        with pytest.raises(ValueError, match="return movement"):
            backup._validate(raw)
        await workspace.restore_backup("copy", blob)
        _, stock, orders = tables("copy")
        await orders.reload()
        await stock.reload()
        assert [r.data["Balance"] for r in stock.entries] == [10, 10]
        assert len(await stock.history()) == 6
        assert orders.view.get()[0]["Order status"] == "Cancelled"
        assert orders.view.get()[0]["Order total"] == "24.98"
        with pytest.raises(Conflict):
            await cart.commit(orders, "", [], posted)

        await cart.commit(orders, cid, [(a.id, 3), (b.id, 1)], discount=15)
        await orders.reload()
        sale = orders.entries[0]
        assert orders.sales == cart.Sales(
            gross=14873, discounts=1856, refunds=2498, net=10519
        )
        for invalid in [{}, {a.id: 4}, {a.id: 0}, {a.id: True}, {cid: 1}]:
            with pytest.raises(ValueError):
                await cart.commit(orders, "", [], sale, returns=invalid)
        await cart.commit(orders, "", [], sale, returns={a.id: 1})
        with pytest.raises(Conflict):
            await cart.commit(orders, "", [], sale, returns={a.id: 1})
        await orders.reload()
        assert orders.sales.net == 10510
        assert orders.view.get()[0]["Order status"] == "Partially returned"
        await cart.commit(orders, "", [], orders.entries[0], returns={b.id: 1})
        await orders.reload()
        assert orders.sales.net == 17
        await cart.commit(orders, "", [], orders.entries[0])
        await orders.reload()
        assert orders.sales.net == 0
        await workspace.restore_backup(
            "returned", await workspace.download_backup("copy")
        )
        _, stock, orders = tables("returned")
        await orders.reload()
        await stock.reload()
        assert orders.entries[0].revision == 4 and orders.sales.refunds == 13017
        assert cart.refund_history(
            cart.decode(orders.entries[0].data[cart.LINES], 4)
        ) == [(1, 9), (2, 10493), (3, 17)]
        assert [r.data["Balance"] for r in stock.entries] == [10, 10]

    asyncio.run(run())


def test_discount_rounding():
    assert cart.discounted(1, 50) == 1
    assert cart.discounted(30, 100) == 0
    for pct in [-1, 101, True, 0.5]:
        with pytest.raises(ValueError):
            cart.discounted(100, pct)
