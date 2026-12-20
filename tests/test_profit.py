import asyncio
import json

import pytest

from neskit import analytics, backup, cart
from neskit.builder import FORMAT, python_source, restore, serialize
from neskit.layouts import profit_desk
from neskit.records_table import RecordsTable
from neskit.storage import Conflict
from neskit.workspace import Workspace


def test_profit_snapshot(tmp_path):
    draft = restore(serialize(profit_desk()))
    assert "cost='Cost'" in python_source(draft)
    with pytest.raises(ValueError):
        restore(serialize(draft).replace(FORMAT, "neskit/17"))
    links = draft.links()
    workspace = Workspace(tmp_path)
    workspace.create_draft("demo", draft)

    def tables(project):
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
                cost=b.cost,
            )

    async def run():
        clients, stock, orders = tables("demo")
        await clients.write({"Name": "Test", "Region": "East"})
        await clients.reload()
        item = {"Product": "Pad", "SKU": "P", "Price": "10.00", "Cost": "6.00"}
        await stock.write(item)
        await stock.reload()
        product = stock.entries[0]
        await stock.move(product, 10)
        await orders.reload()
        await cart.commit(orders, clients.entries[0].id, [(product.id, 3)], discount=10)
        await stock.reload()
        await stock.write({**item, "Cost": "11.00"}, stock.entries[0])
        await orders.reload()
        await cart.commit(orders, "", [], orders.entries[0], returns={product.id: 1})
        ledger = orders.expense_table()
        rent = {"Date": "2025-02-01", "Category": "Rent", "Amount": "9,25"}
        for invalid in ("0", "-1", "1.005", "NaN", ""):
            with pytest.raises(ValueError):
                await ledger.write({**rent, "Amount": invalid})
        await ledger.write(rent)
        await ledger.reload()
        first = ledger.entries[0]
        await ledger.write({**rent, "Amount": "8.50"}, first)
        with pytest.raises(Conflict):
            await ledger.remove(first)
        blob = await workspace.download_backup("demo")
        await workspace.restore_backup("copy", blob)
        _, _, saved = tables("copy")
        await saved.reload()
        row = saved.view.get()[0]
        assert row["Gross profit"] == "6.00" and row["Cost of sales"] == "12.00"
        assert row["Gross margin"] == "33.33%" and row["Return on cost"] == "50.00%"
        sale, refund = await analytics.activity(saved)
        assert sale.cost == 1800 and refund.cost == -600
        saved.selected = "unrelated"
        activity = await analytics.financial_activity(saved)
        total, days, _ = analytics.summarize(activity)
        assert total.profit == -250 and total.expense == 850 and total.orders == 1
        assert days["2025-02-01"].profit == -850
        assert analytics.summarize(activity, "2025-02-01", "2025-02-01")[0].orders == 0
        saved.selected = None
        broken, _ = backup.unpack(blob)
        expense = next(r for r in broken["rows"] if r[2] == first.id)
        expense[-1] = json.dumps({**rent, "Amount": "-1"})
        with pytest.raises(ValueError, match="positive expense"):
            backup._validate(broken)
        raw, _ = backup.unpack(blob)
        record = next(r for r in raw["rows"] if r[2] == saved.entries[0].id)
        data = json.loads(record[-1])
        lines = json.loads(data[cart.LINES])
        lines[0].pop()
        data[cart.LINES] = json.dumps(lines)
        record[-1] = json.dumps(data)
        with pytest.raises(ValueError, match="Invalid unit cost"):
            backup._validate(raw)
        await cart.commit(saved, "", [], saved.entries[0])
        await saved.reload()
        assert saved.sales.cost == saved.sales.net == 0

    asyncio.run(run())


def test_profit_bases_and_losses():
    assert cart.profit_values(100, 120) == ["1.20", "-0.20", "-20.00%", "-16.67%"]
    assert cart.profit_values(0, 100) == ["1.00", "-1.00", "—", "-100.00%"]
    assert cart.profit_values(100, 0) == ["0.00", "1.00", "100.00%", "—"]
    assert cart.profit_values(-100, -60) == ["-0.60", "-0.40", "—", "—"]
