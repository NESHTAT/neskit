import csv
import io
import zipfile

import pytest

import neskit as nk


@pytest.mark.parametrize("library", ["pandas", "polars"])
def test_frame(library):
    module = pytest.importorskip(library)
    df = module.DataFrame({"team": ["A", "B"], "score": [2, None]})
    expected = [{"team": "A", "score": 2}, {"team": "B", "score": None}]
    assert nk.records(df) == expected
    assert nk.read_json(nk.export_data(df, "json")) == expected
    with pytest.raises(ValueError):
        nk.records(module.DataFrame({"x": list(range(5001))}))


@pytest.mark.parametrize(
    "body",
    [
        b'[{"a":1,"a":2}]',
        b'[{"a":NaN}]',
        b'[{"a":1},{"b":1}]',
        b'{"a":[1],"b":[]}',
        b'[{"a":{"b":1}}]',
        b"null",
        b'{"too_long":["' + b"x" * 257 + b'"]}',
    ],
)
def test_bad_json(body):
    with pytest.raises(ValueError):
        nk.read_json(body)


def test_csv_projection():
    rows = [{"=header": "  =1+1", "value": -4, "hidden": "secret"}]
    data = nk.export_data(rows, columns=["value", "=header"])
    assert list(csv.reader(io.StringIO(data.decode("utf-8-sig")))) == [
        ["value", "'=header"],
        ["-4", "'  =1+1"],
    ]
    assert b"secret" not in data
    assert nk.read_json(b'{"a":[1,2],"b":[true,false]}') == [
        {"a": 1, "b": True},
        {"a": 2, "b": False},
    ]


def test_csv_loss_is_numeric_but_expressions_remain_escaped():
    rows = [{"net": v} for v in ("-20.00", "-20.00+1", "-20.00\n=1", "-1+1")]
    data = nk.export_data(rows, "csv").decode("utf-8-sig")
    assert [row["net"] for row in csv.DictReader(io.StringIO(data))] == [
        "-20.00",
        "'-20.00+1",
        "'-20.00\n=1",
        "'-1+1",
    ]


def test_spreadsheet():
    excel = pytest.importorskip("openpyxl")
    rows = [
        {"name": "=1+1", "qty": 2, "note": None},
        {"name": "#N/A", "qty": 3, "note": "Заказ"},
    ]
    assert nk.read_xlsx(nk.export_data(rows, "xlsx")) == rows
    book = excel.Workbook()
    book.active.append(["formula"])
    book.active.append(["=1+1"])
    stream = io.BytesIO()
    book.save(stream)
    with pytest.raises(ValueError):
        nk.read_xlsx(stream.getvalue())


def test_spreadsheet_archive_limits():
    pytest.importorskip("openpyxl")
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/a.xml", b" " * 8_000_001)
    with pytest.raises(ValueError, match="Invalid or unsupported"):
        nk.read_xlsx(stream.getvalue())
