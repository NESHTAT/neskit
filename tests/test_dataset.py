import json
from decimal import Decimal

import pytest

from neskit import read_csv, read_json
from neskit.builder import Block, Draft, finance_draft, restore, serialize
from neskit.dataset import Dataset, Report, Sum, aggregate


def test_report_filters_and_atomic_import():
    draft = finance_draft()
    assert restore(serialize(draft)) == draft
    table = draft.blocks[2]
    (spec,) = draft.sums(3)
    report = table.report
    data = Dataset(table.options(), [spec], report=report)
    data.filter(start="2026-02-01", end="2026-02-07")
    assert report.metrics(data.view.get()) == {
        "Rows": "2",
        "Income": "$3,150.00",
        "Expense": "$720.00",
        "Net": "$2,430.00",
    }
    assert data.results[spec].get().points == {"Sales": 3150, "Rent": -720}
    data.filter(category="Rent", search="WORKspace", start="2026-02-01")
    previous = data.view.get()
    for key, value in [
        ("Date", "2026-02-29"),
        ("USD", "0.001"),
        ("USD", "-1"),
        ("Flow", "Other"),
    ]:
        with pytest.raises(ValueError, match=f"Row 1, {key}"):
            data.load([{**previous[0], key: value}])
        assert data.view.get() == previous
        assert data.results[spec].get().total == -720
    data.filter(search="absent")
    assert report.metrics(data.view.get())["Net"] == "—"
    data.filter()
    assert len(data.view.get()) == 9
    data.load([{**previous[0], "USD": "0.00"}])
    assert report.metrics(data.view.get())["Net"] == "$0.00"


def test_shared_nonfinancial_view():
    report = Report(category="Region", amount="Units")
    spec = Sum("Region", "Units")
    data = Dataset(["Region", "Units"], [spec], report=report)
    data.load(
        [{"Region": "East", "Units": "0.10"}] * 15 + [{"Region": "West", "Units": 20}]
    )
    data.filter(category="East")
    assert report.metrics(data.view.get()) == {"Rows": "15", "Sum · Units": "1.5"}
    assert data.results[spec].get().total == Decimal("1.50")


def test_csv_json_and_failed_commit():
    spec = Sum("Region", "Units")
    data = Dataset(["Region", "Units"], [spec])
    data.load(read_csv(b"Region,Units\nEast,0.10\nWest,3\nEast,0.2\n"))
    snapshot = data.rows.get()
    data.load(
        read_json(
            b'[{"Region":"East","Units":0.1},{"Region":"West","Units":3},{"Region":"East","Units":"0.20"}]'
        )
    )
    assert data.rows.get() == snapshot
    result = data.results[spec].get()
    assert result.total == Decimal("3.3")
    assert result.points == {"East": 0.3, "West": 3}
    for bad in ["1,500", "NaN", "1.2.3", True, None]:
        with pytest.raises(ValueError, match="Row 2, Units"):
            data.load(
                [{"Region": "East", "Units": 2}, {"Region": "West", "Units": bad}]
            )
        assert data.rows.get() == snapshot and data.results[spec].get() == result
    with pytest.raises(ValueError, match="column 2.*Region"):
        read_csv(b"Region,Region\nEast,East\n")
    with pytest.raises(ValueError, match="Row 1.*Units"):
        read_json(b'[{"Units":1,"Units":2}]')


def test_explicit_category_limit():
    rows = [{"Region": str(i), "Units": i} for i in range(101)]
    assert not aggregate([], Sum("Region", "Units")).points
    with pytest.raises(ValueError, match="101 categories"):
        aggregate(rows, Sum("Region", "Units"))
    result = aggregate(rows, Sum("Region", "Units", top=True))
    assert (
        len(result.points) == 100 and "0" not in result.points and result.total == 5050
    )


def test_table_link_by_id():
    table = Block("table", "Sales", "Region, Units")
    draft = Draft(
        (table, Block("chart", "Units", source=1, binding=Sum("Region", "Units")))
    )
    raw = json.loads(serialize(draft))
    raw["blocks"].reverse()
    moved = restore(json.dumps(raw))
    assert moved.blocks[0].source == 2
    raw["blocks"][1]["uid"] = "other"
    with pytest.raises(ValueError):
        restore(json.dumps(raw))
