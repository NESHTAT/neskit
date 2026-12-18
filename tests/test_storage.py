import asyncio

import pytest

from neskit.builder import Block, Draft, orders_draft, restore, serialize
from neskit.records_table import RecordsTable
from neskit.storage import Collection, Conflict, Record


def test_typed_records_schema_isolation(tmp_path):
    async def run():
        draft = restore(serialize(orders_draft()))
        block = draft.blocks[1]
        path = tmp_path / "app.sqlite3"

        def open_table(spec):
            return RecordsTable(block.uid, spec, draft.sums(2), path=path)

        db = open_table(block.value)
        values = {
            "Customer": "Blue Kite",
            "Region": "West",
            "Units": "2",
            "Amount": "10.20",
            "Due": "2028-02-29",
            "Paid": False,
        }
        for key, bad in [
            ("Units", "1.5"),
            ("Amount", "NaN"),
            ("Due", "2026-02-29"),
            ("Customer", " "),
            ("Paid", "true"),
        ]:
            with pytest.raises(ValueError, match=key):
                await db.write({**values, key: bad})
        assert not path.exists()
        await db.write(values)
        changed = open_table(block.value.replace("Units:integer", "Units:decimal"))
        await changed.reload()
        assert not changed.entries
        reopened = open_table(block.value)
        await reopened.reload()
        assert reopened.entries[0].data == {**values, "Units": 2}
        assert str(reopened.results[draft.sums(2)[0]].get().total) == "10.20"
        assert "Blue Kite" not in serialize(draft)

    asyncio.run(run())


def test_reject_bad_database_schema():
    for spec in [
        "Name:text,name:date",
        "Name:script",
        "__record_id:text",
        "A:text,B:text,C:text,D:text,E:text,F:text,G:text,H:text,I:text",
    ]:
        with pytest.raises(ValueError):
            Draft((Block("sqlite", "Orders", spec),))


def test_persistence_and_concurrent_writes(tmp_path):
    async def run():
        path = tmp_path / "deals.sqlite3"
        a = Collection(path, "contacts")
        b = Collection(path, "contacts")
        before = await a.save({"Company": "O'Brien", "USD": 100})
        assert await b.latest() == [before]
        assert await Collection(path, "other").latest() == []
        results = await asyncio.gather(
            a.save({"USD": 200}, previous=before),
            b.save({"USD": 300}, previous=before),
            return_exceptions=True,
        )
        assert sum(isinstance(item, Conflict) for item in results) == 1
        winner = next(item for item in results if isinstance(item, Record))
        with pytest.raises(Conflict):
            await b.delete(before)
        assert await a.latest() == [winner]
        await a.delete(winner)
        with pytest.raises(Conflict):
            await b.save({"USD": 500}, previous=winner)
        assert not await a.latest()
        with pytest.raises(ValueError):
            await a.save({"USD": float("nan")})

    asyncio.run(run())
