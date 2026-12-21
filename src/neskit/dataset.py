"""Page-local tables and charts sharing one validated import."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from nicegui import ui

from .controls import date_input
from .core import State
from .data import _upload, chart, read_csv, table
from .formats import Cell, DataIssue, Records, check_columns, read_json, records
from .i18n import t
from .report import Report, money

NUMBER = re.compile(r"[+-]?[0-9]{1,14}(?:\.[0-9]{1,8})?")


@dataclass(frozen=True)
class Sum:
    group: str
    value: str
    top: bool = False

    def __post_init__(self) -> None:
        check_columns([self.group, self.value])
        if type(self.top) is not bool:
            raise ValueError("Expected a boolean top flag")


@dataclass(frozen=True)
class Result:
    points: dict[str, float]
    categories: int
    total: Decimal = Decimal(0)


def _decimal(number: Cell, row: int, column: str) -> Decimal:
    token = str(number).strip()
    if isinstance(number, float) and abs(number) < 1e14:
        token = format(Decimal(token), "f")
    if not NUMBER.fullmatch(token):
        raise DataIssue(
            f"Row {row}, {column}: expected a decimal number (example: 12.50)"
        )
    return Decimal(token)


def aggregate(rows: Records, spec: Sum, *, flow: str = "") -> Result:
    totals: dict[str, Decimal] = {}
    for i, row in enumerate(rows, 1):
        raw = row.get(spec.group)
        key = "" if raw is None or isinstance(raw, bool) else str(raw).strip()
        if not key or len(key) > 80 or not key.replace("\n", "").isprintable():
            raise DataIssue(
                f"Row {i}, {spec.group}: expected a category of 1–80 characters"
            )
        value = _decimal(row.get(spec.value), i, spec.value)
        if flow and row[flow] == "Expense":
            value = -value
        totals[key] = totals.get(key, Decimal(0)) + value
    if len(totals) > 100 and not spec.top:
        raise DataIssue(f"{len(totals)} categories: filter to 100 or enable Top 100")
    ordered = sorted(totals, key=lambda key: (-totals[key], key))
    return Result(
        {key: float(totals[key]) for key in ordered[:100]},
        len(totals),
        sum(totals.values(), Decimal(0)),
    )


class Dataset:
    """Validate all chart projections before replacing the current table."""

    def __init__(
        self,
        columns: Sequence[str],
        sums: Sequence[Sum] = (),
        *,
        report: Report | None = None,
    ) -> None:
        check_columns(columns)
        self.columns = list(columns)
        self.sums = tuple(dict.fromkeys(sums))
        for spec in self.sums:
            if not {spec.group, spec.value} <= set(columns):
                raise ValueError("Select two existing table columns")
        self.rows = State[Records]([])
        self.view = State[Records]([])
        self.report = report
        self._mounted = False
        self.results = {s: State(Result({}, 0)) for s in self.sums}
        if report:
            report.check(self.columns)
            if report.sample:
                from .starters.finance import SAMPLE

                self.load(records(read_csv(SAMPLE)))

    def _flow(self, spec: Sum) -> str:
        return (
            self.report.flow if self.report and spec.value == self.report.amount else ""
        )

    def _publish(self, visible: Records, *, imported: bool = False) -> None:
        results = {s: aggregate(visible, s, flow=self._flow(s)) for s in self.sums}
        if imported:
            self.rows.set(visible)
        self.view.set(visible)
        for spec, result in results.items():
            self.results[spec].set(result)

    def filter(
        self, *, category: str = "", start: str = "", end: str = "", search: str = ""
    ) -> None:
        report = self.report
        if not report:
            raise ValueError("Configure a Report to use shared filters")
        if category and not report.category:
            raise ValueError("Configure a category column first")
        for boundary in (start, end):
            if boundary and (
                not report.day or date.fromisoformat(boundary).isoformat() != boundary
            ):
                raise ValueError("Configure a date column and use YYYY-MM-DD")
        query = search.strip().casefold()
        self._publish(
            [
                row
                for row in self.rows.get()
                if (not category or row[report.category] == category)
                and (not start or str(row[report.day]) >= start)
                and (not end or str(row[report.day]) <= end)
                and (
                    not query
                    or any(
                        query in str(row[k]).casefold()
                        for k in self.columns
                        if row[k] is not None
                    )
                )
            ]
        )

    def load(self, incoming: Records) -> None:
        checked = records(incoming)
        if not checked:
            raise DataIssue("No rows to import")
        for col in self.columns:
            if col not in checked[0]:
                raise DataIssue(f"Missing column: {col}")
        # Preserve decimal precision when exporting mixed CSV and JSON inputs.
        numeric = dict.fromkeys(s.value for s in self.sums)
        if self.report and self.report.amount:
            numeric[self.report.amount] = None
        for col in numeric:
            for i, row in enumerate(checked, 1):
                number = _decimal(row[col], i, col)
                row[col] = (
                    int(number)
                    if number == int(number)
                    else format(number.normalize(), "f")
                )
        if self.report:
            self.report.validate(checked)
        self._publish(checked, imported=True)

    def _upload_control(self) -> None:
        _upload(
            self.load,
            {"csv": read_csv, "json": read_json},
            "CSV / JSON",
            explain=True,
            loaded=len(self.rows.get()),
        )

    def _panel(self) -> None:
        report = self.report
        if not report or self._mounted:
            return
        self._mounted = True
        busy = False
        start = State("")
        end = State("")
        category: ui.select | None = None
        with ui.column().classes("nk-report w-full gap-3"):
            with ui.row().classes("w-full items-center justify-between"):
                status = ui.label().classes("ok-muted").props('role="status"')
                ui.button("Clear filters", on_click=lambda: reset()).props(
                    "flat no-caps dense"
                )
            with ui.element("div").classes("nk-filter-grid"):
                if report.day:
                    start = date_input("From")
                    end = date_input("Through")
                if report.category:
                    category = (
                        ui.select({0: "All"}, value=0, label=report.category)
                        .props("outlined")
                        .classes("w-full")
                    )
                search = (
                    ui.input("Search")
                    .props("outlined clearable maxlength=128")
                    .classes("w-full")
                )
            with ui.element("div").classes("nk-totals"):
                cards = {}
                for label in report.metrics([]):
                    with ui.column().classes("nk-kpi ok-soft gap-1"):
                        ui.label(label).classes("ok-muted nk-kpi-label")
                        cards[label] = ui.label()
            with ui.expansion("Import CSV / JSON", icon="upload_file").classes(
                "w-full"
            ):
                ui.label("Required: " + ", ".join(self.columns)).classes("ok-muted")
                self._upload_control()

        def display(rows: Records) -> None:
            total = len(self.rows.get())
            if start.get() and end.get() and start.get() > end.get():
                status.set_text("From must not be later than Through.")
            else:
                status.set_text(
                    f"{len(rows)} of {total} rows"
                    if total
                    else "Import a CSV or JSON file to begin."
                )
            for key, value in report.metrics(rows).items():
                cards[key].set_text(value)

        def apply() -> None:
            if busy:
                return
            selected = (
                category.options[category.value] if category and category.value else ""
            )
            self.filter(
                category=selected,
                start=start.get(),
                end=end.get(),
                search=search.value or "",
            )

        def reset(rows: Records | None = None) -> None:
            nonlocal busy
            busy = True
            try:
                start.reset()
                end.reset()
                search.set_value("")
                if category:
                    if rows is not None:
                        names = sorted({str(r[report.category]) for r in rows})
                        category.set_options(dict(enumerate(["All", *names])), value=0)
                    else:
                        category.set_value(0)
            finally:
                busy = False
            if rows is None:
                apply()

        self.rows.subscribe(reset)
        self.view.subscribe(display)
        start.subscribe(lambda _: apply(), immediate=False)
        end.subscribe(lambda _: apply(), immediate=False)
        if category:
            category.on_value_change(apply)
        search.on_value_change(apply)

    def table(self, *, title: str = "") -> None:
        if self.report:
            self._panel()
        if title:
            ui.label(title).classes("nk-section").props('role="heading" aria-level="2"')
        if not self.report:
            self._upload_control()
        table(
            self.view,
            self.columns,
            searchable=not self.report,
            sortable=True,
            exports=("csv", "json"),
        )

    def chart(self, spec: Sum, *, title: str = "") -> None:
        self._panel()
        if title:
            ui.label(title).classes("nk-section").props('role="heading" aria-level="2"')
        status = ui.label().classes("ok-muted text-base").props('role="status"')
        points = State[dict[str, float]]({})
        with ui.column().classes("w-full min-w-0") as plot:
            chart(points)

        def show(result: Result) -> None:
            plot.set_visibility(bool(result.points))
            if not result.points:
                status.set_text(
                    "No matching rows." if self.rows.get() else self.empty_hint
                )
                return
            summary = t(
                f"Sum of {spec.value} by {spec.group} · Total: {result.total:f}",
                f"{spec.value} по полю «{spec.group}» · Итого: {result.total:f}",
            )
            if self._flow(spec):
                summary = f"Net by {spec.group} · {money(int(result.total * 100))}"
            if result.categories > 100:
                summary += f" · Top 100 of {result.categories}"
            status.set_text(summary)
            points.set(result.points)

        self.results[spec].subscribe(show)

    empty_hint = "Upload a CSV or JSON file in the linked table."
