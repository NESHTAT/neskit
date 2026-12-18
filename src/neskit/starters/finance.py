"""Explore one USD ledger in memory. All bundled transactions are fictitious."""

import re
from collections import Counter
from datetime import date
from decimal import Decimal

from nicegui import ui

import neskit as nk

app = nk.App("Neskit / Finance", theme=nk.Theme(width=1080, gap=16))
COLUMNS = ["Date", "Category", "Flow", "USD", "Note"]
SAMPLE = b"""Date,Category,Flow,USD,Note
2026-01-03,Sales,Income,2400.00,Studio order
2026-01-07,Rent,Expense,720.00,Workspace
2026-01-15,Software,Expense,39.90,Tools
2026-01-22,Travel,Expense,125.30,Train
2026-02-01,Sales,Income,3150.00,Workshop
2026-02-07,Rent,Expense,720.00,Workspace
2026-02-11,Software,Expense,49.90,Tools
2026-02-15,Materials,Expense,310.50,Paper
2026-02-20,Travel,Expense,84.40,Train
"""


def ledger(rows: nk.Records) -> nk.Records:
    result: nk.Records = []
    for i, row in enumerate(rows, 1):
        day = str(row.get("Date"))
        try:
            if date.fromisoformat(day).isoformat() != day:
                raise ValueError
        except ValueError:
            raise ValueError(f"Row {i}: expected a date in YYYY-MM-DD.") from None
        category = row.get("Category")
        if not isinstance(category, str) or not 1 <= len(category.strip()) <= 60:
            raise ValueError(f"Row {i}: enter a category of 1–60 characters.")
        if row.get("Flow") not in ("Income", "Expense"):
            raise ValueError(f"Row {i}: Flow must be Income or Expense.")
        amount = str(row.get("USD"))
        if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,2})?", amount):
            raise ValueError(
                f"Row {i}: use nonnegative USD amounts with up to two decimals."
            )
        note = row.get("Note", "")
        if not isinstance(note, str):
            raise ValueError(f"Row {i}: Note must be text.")
        result.append(
            {
                "Date": day,
                "Category": category.strip(),
                "Flow": row["Flow"],
                "USD": f"{Decimal(amount):.2f}",
                "Note": note,
            }
        )
    if len({r["Category"] for r in result}) > 200:
        raise ValueError("Use at most 200 categories.")
    return sorted(result, key=lambda r: str(r["Date"]), reverse=True)


def cents(row: dict) -> int:
    return int(Decimal(str(row["USD"])) * 100)


def money(value: int) -> str:
    return f"{'-' if value < 0 else ''}${abs(value) // 100:,}.{abs(value) % 100:02d}"


@app.page("/")
def home() -> None:
    nk.title("Cash flow")
    demo = ledger(nk.records(nk.read_csv(SAMPLE)))
    all_rows = nk.State(demo)
    visible = nk.State[nk.Records]([])
    source = nk.State("Sample ledger · USD")
    message = nk.State("")
    with nk.row():
        nk.badge(source)
        nk.button(
            "Sample CSV",
            lambda: ui.download.content(SAMPLE, "ledger.csv", media_type="text/csv"),
        )
    incoming = nk.State[nk.Records]([])
    with nk.expander("Import transactions"):
        nk.text(
            "CSV or JSON · Date, Category, Flow, USD and optional Note. Kept only on this page."
        )
        nk.data_upload(incoming)
        nk.text(message)
    with nk.grid(3):
        start = nk.date_input("From")
        end = nk.date_input("Through")
        category = ui.select({}, label="Category").props("outlined").classes("w-full")

    info = nk.State("")
    spending = nk.State[dict[str, float]]({})
    values = [nk.State("") for _ in range(3)]

    def render() -> None:
        low, high = start.get(), end.get()
        invalid = bool(low and high and low > high)
        selected = category.options[category.value] if category.value else None
        rows = [
            r
            for r in all_rows.get()
            if low <= str(r["Date"])
            and (not high or str(r["Date"]) <= high)
            and (selected is None or r["Category"] == selected)
        ]
        income = 0
        costs: Counter[str] = Counter()
        for row in rows:
            if row["Flow"] == "Income":
                income += cents(row)
            else:
                costs[str(row["Category"])] += cents(row)
        expense = costs.total()
        for cell, total in zip(
            values, (income, expense, income - expense), strict=True
        ):
            cell.set(money(total))
        info.set(
            "From must not be later than Through."
            if invalid
            else f"{len(rows)} of {len(all_rows.get())} transactions"
        )
        spending.set({key: value / 100 for key, value in costs.most_common(8)})
        visible.set(rows)

    def reset() -> None:
        start.reset()
        end.reset()
        category.set_value(0)
        render()

    def replace(rows: nk.Records, label: str) -> None:
        names = sorted({str(r["Category"]) for r in rows})
        all_rows.set(rows)
        category.set_options(dict(enumerate(["All categories", *names])), value=0)
        source.set(label)
        message.set("")
        reset()

    def load(rows: nk.Records) -> None:
        try:
            normalized = ledger(rows)
        except ValueError as exc:
            message.set(f"{exc} Previous ledger retained.")
            return
        replace(normalized, "Imported ledger · USD")

    with nk.row():
        nk.button("Clear filters", reset)
        nk.button("Restore sample", lambda: replace(demo, "Sample ledger · USD"))
        nk.text(info)
    with nk.grid(3):
        for label, amount in zip(
            ("Income", "Expenses", "Net cash flow"), values, strict=True
        ):
            with nk.card(label):
                amount.subscribe(ui.label().classes("text-2xl font-semibold").set_text)
    with nk.card("Expenses · top 8 categories in USD"):
        nk.chart(spending)
    nk.table(visible, COLUMNS, page_size=8, sortable=True, exports=("csv", "json"))
    replace(demo, "Sample ledger · USD")
    incoming.subscribe(load, immediate=False)
    start.subscribe(lambda _: render(), immediate=False)
    end.subscribe(lambda _: render(), immediate=False)
    category.on_value_change(render)


if __name__ == "__main__":
    app.run()
