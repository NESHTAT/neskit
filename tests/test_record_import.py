import asyncio
import sqlite3
from contextlib import closing
from datetime import date
from io import BytesIO

import pytest

from neskit.record_import import prepare, read_file
from neskit.storage import Collection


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
