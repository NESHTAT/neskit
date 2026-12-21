import asyncio
import sqlite3
from contextlib import closing
from datetime import date
from io import BytesIO

import pytest

from neskit.record_import import prepare, read_file
from neskit.storage import Collection, Conflict, ImportIssue


def test_import_guard_runs_under_write_lock(tmp_path):
    store = Collection(tmp_path / "demo.sqlite3", "classes")
    plan = asyncio.run(store._plan_import([{"Name": "A"}], "update", "Name", "text"))

    def guard() -> None:
        with closing(sqlite3.connect(store.path, timeout=0)) as other:
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                other.execute("BEGIN IMMEDIATE")
        raise Conflict("stale revision")

    with pytest.raises(Conflict, match="stale revision"):
        asyncio.run(store._apply_import(plan, guard=guard))
    assert asyncio.run(store.latest()) == []


def test_import_race_and_replay(tmp_path):
    async def run():
        a, b = (Collection(tmp_path / "race.sqlite3", "demo") for _ in range(2))
        old = await a.save({"Name": "A", "Qty": 1})
        batches = [
            [{"Name": "A", "Qty": n}, {"Name": k, "Qty": n}]
            for n, k in [(2, "B"), (3, "C")]
        ]
        plans = await asyncio.gather(
            *(
                s._plan_import(rows, "update", "Name", "text")
                for s, rows in zip((a, b), batches, strict=True)
            )
        )
        results = await asyncio.gather(
            a._apply_import(plans[0]), b._apply_import(plans[1]), return_exceptions=True
        )
        assert results.count(None) == 1
        assert sum(isinstance(r, Conflict) for r in results) == 1
        winner = batches[results.index(None)]
        saved = await a.latest()
        assert [r.data for r in saved] == winner[::-1]
        assert (saved[1].id, saved[1].revision) == (old.id, 2)
        for mode, action in [("update", "unchanged"), ("skip", "skip")]:
            plan = await b._plan_import(winner, mode, "Name", "text")
            assert plan.actions == (action, action)
            await b._apply_import(plan)
            assert await a.latest() == saved

    asyncio.run(run())


def test_import_validation_and_mapping():
    schema = {"Name": "text", "Qty": "integer", "Paid": "boolean"}
    mapping = {"Name": "Person", "Qty": "Count", "Paid": "Flag"}
    rows = read_file(
        "demo.CSV", "\ufeffFlag,Count,Person\nда,4,Ян\nнет,3.5,Ева\n".encode()
    )
    assert prepare(rows, schema, mapping) == ([], [(3, "Qty")])
    rows[1]["Count"] = "0"
    assert prepare(rows, schema, mapping)[0][1] == {
        "Name": "Ева",
        "Qty": 0,
        "Paid": False,
    }
    for bad in ({}, dict(mapping, Qty="Person"), dict(mapping, Qty="Missing")):
        with pytest.raises(ValueError):
            prepare(rows, schema, bad)
    for raw in (b"Name\n", b"A,A\n1,2", b"A\n" + b"1\n" * 501):
        with pytest.raises(ValueError):
            read_file("data.csv", raw)


def test_excel_native_cells():
    excel = pytest.importorskip("openpyxl")
    book = excel.Workbook()
    schema = {"Date": "date", "Paid": "boolean", "Price": "decimal", "Count": "integer"}
    book.active.append(list(schema))
    book.active.append([date(2027, 1, 7), True, 0.000001, 12])
    stream = BytesIO()
    book.save(stream)
    rows = read_file("demo.xlsx", stream.getvalue())
    assert prepare(rows, schema, {key: key for key in schema}) == (
        [{"Date": "2027-01-07", "Paid": True, "Price": "0.000001", "Count": 12}],
        [],
    )


def test_batch_rollback(tmp_path):
    store = Collection(tmp_path / "app.sqlite3", "classes")
    asyncio.run(store.save({"Name": "Original"}))
    with closing(sqlite3.connect(store.path)) as db:
        db.execute("""CREATE TRIGGER stop_batch BEFORE INSERT ON neskit_records
            WHEN (SELECT count(*) FROM neskit_records) = 2
            BEGIN SELECT RAISE(ABORT,'full'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        asyncio.run(store._append_batch([{"Name": "First"}, {"Name": "Second"}]))
    assert [r.data for r in asyncio.run(store.latest())] == [{"Name": "Original"}]


def test_update_plan_order_identity_and_revision(tmp_path):
    store = Collection(tmp_path / "demo.sqlite3", "classes")
    first = asyncio.run(store.save({"Name": "A", "Qty": 1}))
    same = asyncio.run(store.save({"Name": "B", "Qty": 2}))
    rows = [{"Name": "A", "Qty": 3}, {"Name": "a", "Qty": 4}, {"Qty": 2, "Name": "B"}]
    plan = asyncio.run(store._plan_import(rows, "update", "Name", "text"))
    assert plan.actions == ("update", "insert", "unchanged")
    assert plan.before == (first, None, same)
    assert asyncio.run(store.latest()) == [same, first]
    rows[0]["Qty"] = 99
    asyncio.run(store._apply_import(plan))
    result = {r.data["Name"]: r for r in asyncio.run(store.latest())}
    assert result["A"].id == first.id
    assert result["A"].revision == 2
    assert result["A"].data["Qty"] == 3
    assert result["B"] == same
    assert result["a"].revision == 1
    with pytest.raises(Conflict):
        asyncio.run(store._apply_import(plan))


def test_import_entire_collection_and_bucket(tmp_path):
    store = Collection(tmp_path / "demo.sqlite3", "classes")
    old = asyncio.run(store.save({"Name": "old"}))
    asyncio.run(store._append_batch([{"Name": str(i)} for i in range(500)]))
    other = Collection(store.path, "other")
    asyncio.run(other.save({"Name": "new"}))
    plan = asyncio.run(
        store._plan_import([{"Name": "old"}, {"Name": "new"}], "skip", "Name", "text")
    )
    assert plan.actions == ("skip", "insert")
    assert plan.before == (old, None)
    with pytest.raises(Conflict):
        asyncio.run(other._apply_import(plan))
    asyncio.run(store._apply_import(plan))
    assert asyncio.run(store.by_ids({old.id})) == [old]
    assert asyncio.run(store.latest(1))[0].data == {"Name": "new"}


@pytest.mark.parametrize("mode", ["skip", "update"])
def test_duplicate_decimal_file_keys(tmp_path, mode):
    store = Collection(tmp_path / "demo.sqlite3", "classes")
    rows = [{"Price": "1.00"}, {"Price": "2"}, {"Price": "1.0"}]
    with pytest.raises(ImportIssue) as issue:
        asyncio.run(store._plan_import(rows, mode, "Price", "decimal"))
    assert (issue.value.code, issue.value.row) == ("duplicate", 4)
    assert asyncio.run(store.latest()) == []


def test_decimal_ambiguity_and_skip(tmp_path):
    store = Collection(tmp_path / "demo.sqlite3", "classes")
    first = asyncio.run(store.save({"Price": "1.00"}))
    second = asyncio.run(store.save({"Price": "1.0"}))
    rows = [{"Price": "2"}, {"Price": "1"}]
    with pytest.raises(ImportIssue) as issue:
        asyncio.run(store._plan_import(rows, "update", "Price", "decimal"))
    assert (issue.value.code, issue.value.row) == ("ambiguous", 3)
    plan = asyncio.run(store._plan_import(rows, "skip", "Price", "decimal"))
    assert plan.actions == ("insert", "skip")
    asyncio.run(store._apply_import(plan))
    assert asyncio.run(store.latest())[1:] == [second, first]


@pytest.mark.parametrize("mode", ["skip", "update"])
@pytest.mark.parametrize("change", ["revision", "payload", "delete", "extra", "insert"])
def test_stale_import_is_atomic(tmp_path, mode, change):
    store = Collection(tmp_path / "demo.sqlite3", "classes")
    old = asyncio.run(store.save({"Name": "A", "Qty": 1}))
    rows = [{"Name": "B", "Qty": 2}, {"Name": "A", "Qty": 3}]
    plan = asyncio.run(store._plan_import(rows, mode, "Name", "text"))
    if change == "revision":
        asyncio.run(store.save(old.data, previous=old))
    elif change == "payload":
        with closing(sqlite3.connect(store.path)) as db, db:
            db.execute(
                "UPDATE neskit_records SET payload=? WHERE id=?",
                ('{"Name":"A","Qty":9}', old.id),
            )
    elif change == "delete":
        asyncio.run(store.delete(old))
    elif change == "extra":
        asyncio.run(store.save(old.data))
    else:
        asyncio.run(store.save(rows[0]))
    before = asyncio.run(store.latest())
    with pytest.raises(Conflict):
        asyncio.run(store._apply_import(plan))
    assert asyncio.run(store.latest()) == before


def test_import_update_rollback(tmp_path):
    store = Collection(tmp_path / "demo.sqlite3", "classes")
    original = asyncio.run(store.save({"Name": "A", "Qty": 1}))
    plan = asyncio.run(
        store._plan_import(
            [{"Name": "A", "Qty": 2}, {"Name": "B", "Qty": 3}], "update", "Name", "text"
        )
    )
    with closing(sqlite3.connect(store.path)) as db:
        db.execute("""CREATE TRIGGER stop_import BEFORE INSERT ON neskit_records
            BEGIN SELECT RAISE(ABORT,'full'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        asyncio.run(store._apply_import(plan))
    assert asyncio.run(store.latest()) == [original]


def test_import_batch_guards(tmp_path):
    store = Collection(tmp_path / "demo.sqlite3", "classes")
    linked = Collection(store.path, "ref:classes")
    for rows in ([], [{"Name": str(i)} for i in range(501)], [{"Other": "A"}]):
        with pytest.raises(ValueError):
            asyncio.run(store._plan_import(rows, "update", "Name", "text"))
    with pytest.raises(ValueError):
        asyncio.run(linked._plan_import([{"Name": "A"}], "skip", "Name", "text"))
    with pytest.raises(ValueError):
        asyncio.run(store._plan_import([{"Name": "A"}], "append", "Name", "text"))
