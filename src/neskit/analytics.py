"""Sales activity by UTC posting day, including later stock returns."""

import asyncio
import json
import re
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

from nicegui import ui

from . import cart
from .core import State
from .data import table
from .i18n import t
from .storage import PARENT, Collection

if TYPE_CHECKING:
    from .records_table import RecordsTable


@dataclass(frozen=True)
class Event:
    day: str
    gross: int
    discount: int
    refund: int
    products: tuple[tuple[str, str, int], ...]
    orders: int
    cost: int = 0
    expense: int = 0
    category: str = ""


@dataclass
class Day:
    orders: int = 0
    gross: int = 0
    discounts: int = 0
    refunds: int = 0
    cost: int = 0
    expense: int = 0

    @property
    def profit(self) -> int:
        return self.net - self.cost - self.expense

    @property
    def net(self) -> int:
        return self.gross - self.discounts - self.refunds

    def include(self, event: Event) -> None:
        self.orders += event.orders
        self.gross += event.gross
        self.discounts += event.discount
        self.refunds += event.refund
        self.cost += event.cost
        self.expense += event.expense


def events(lines: list[cart.Line], dates: dict[str, str]) -> list[Event]:
    amounts = cart.Sales().add(lines)
    result = [
        Event(
            dates[lines[0].movement],
            amounts.gross,
            amounts.discounts,
            0,
            tuple((x.product, x.label, x.units) for x in lines),
            1,
            sum(x.units * (x.cost or 0) for x in lines),
        )
    ]
    changes: dict[int, list[tuple[str, str, int]]] = defaultdict(list)
    days: dict[int, str] = {}
    costs: dict[int, int] = defaultdict(int)
    for line in lines:
        for revision, qty, movement in line.returns:
            days.setdefault(revision, dates[movement])
            changes[revision].append((line.product, line.label, -qty))
            costs[revision] -= qty * (line.cost or 0)
    for number, cents in cart.refund_history(lines):
        rev = number + 1
        result.append(Event(days[rev], 0, 0, cents, tuple(changes[rev]), 0, costs[rev]))
    return result


async def activity(orders: "RecordsTable") -> list[Event]:
    stock = orders.catalog
    assert stock and orders.price
    records = [
        r
        for r in orders.entries
        if not orders.selected or r.data[PARENT] == orders.selected
    ]
    carts = [cart.decode(r.data[cart.LINES], r.revision) for r in records]
    dates = orders.preview_dates.copy()
    if stock.store:
        journal = Collection(stock.store.path, stock.journal)
        ids = {lines[0].movement for lines in carts}
        ids.update(
            mid for lines in carts for line in lines for _, _, mid in line.returns
        )
        keys = list(ids)
        for offset in range(0, len(keys), 500):
            for record in await journal.by_ids(set(keys[offset : offset + 500])):
                stamp = datetime.fromisoformat(str(record.data["utc"]))
                dates[record.id] = stamp.astimezone(UTC).date().isoformat()
    return [event for lines in carts for event in events(lines, dates)]


def summarize(
    source: list[Event], start: str = "", end: str = ""
) -> tuple[Day, dict[str, Day], list[tuple[str, str, int]]]:
    if any(v and date.fromisoformat(v).isoformat() != v for v in (start, end)) or (
        start and end and start > end
    ):
        raise ValueError("Invalid date range.")
    total = Day()
    daily: dict[str, Day] = defaultdict(Day)
    units: dict[str, int] = defaultdict(int)
    labels: dict[str, str] = {}
    for event in source:
        if (start and event.day < start) or (end and event.day > end):
            continue
        total.include(event)
        daily[event.day].include(event)
        for product, label, n in event.products:
            units[product] += n
            labels.setdefault(product, label)
    top = sorted(
        ((pid, labels[pid], n) for pid, n in units.items() if n > 0),
        key=lambda x: (-x[2], x[1], x[0]),
    )[:10]
    return total, dict(sorted(daily.items())), top


def amount(cents: int) -> str:
    return ("-" if cents < 0 else "") + cart.money(abs(cents))


def expense_cents(value: object) -> int:
    if isinstance(value, str):
        raw = value.strip().replace(",", ".")
        if re.fullmatch(r"[0-9]{1,14}(?:\.[0-9]{1,2})?", raw) and (
            cents := cart.price(raw)
        ):
            return cents
    raise ValueError("Enter a positive expense with up to two decimal places.")


async def financial_activity(orders: "RecordsTable") -> list[Event]:
    """Read the entire cart and its overheads from one consistent snapshot."""
    ledger = orders.expense_table()
    stock = orders.catalog
    assert stock

    def expense(data: dict[str, object]) -> Event:
        return Event(
            str(data["Date"]),
            0,
            0,
            0,
            (),
            0,
            expense=expense_cents(data["Amount"]),
            category=str(data["Category"]),
        )

    if not orders.store:
        result = [
            e
            for r in orders.entries
            for e in events(
                cart.decode(r.data[cart.LINES], r.revision), orders.preview_dates
            )
        ]
        result.extend(expense(dict(r.data)) for r in ledger.entries)
        return result

    def read(db: sqlite3.Connection) -> list[Event]:
        db.execute("BEGIN")
        # Retain daily totals, not every line item in the database.
        daily: dict[tuple[str, str], Day] = defaultdict(Day)
        for bucket, revision, payload in db.execute(
            "SELECT bucket,revision,payload FROM neskit_records WHERE bucket IN (?,?) ORDER BY seq DESC",
            (orders.bucket, ledger.bucket),
        ):
            data = json.loads(payload)
            if bucket == ledger.bucket:
                entry = expense(data)
                daily[entry.day, entry.category].include(entry)
                continue
            lines = cart.decode(data[cart.LINES], revision)
            ids = {lines[0].movement}
            ids.update(mid for line in lines for _, _, mid in line.returns)
            dates = {}
            for mid in ids:
                row = db.execute(
                    "SELECT payload FROM neskit_records WHERE id=? AND bucket=?",
                    (mid, stock.journal),
                ).fetchone()
                if not row:
                    raise ValueError("Missing stock movement.")
                stamp = datetime.fromisoformat(json.loads(row[0])["utc"])
                dates[mid] = stamp.astimezone(UTC).date().isoformat()
            for entry in events(lines, dates):
                daily[entry.day, ""].include(entry)
        return [
            Event(
                day,
                d.gross,
                d.discounts,
                d.refunds,
                (),
                d.orders,
                d.cost,
                d.expense,
                category,
            )
            for (day, category), d in daily.items()
        ]

    return await asyncio.to_thread(orders.store._run, read)


async def dashboard(orders: "RecordsTable", *, financial: bool = False) -> None:
    if orders.busy:
        return
    orders.busy = True
    try:
        source = (
            await financial_activity(orders) if financial else await activity(orders)
        )
    except (ValueError, KeyError, OSError, sqlite3.Error):
        ui.notify(
            t(
                "Cannot load order history. Refresh records.",
                "Не удалось загрузить историю. Обновите записи.",
            ),
            type="negative",
        )
        return
    finally:
        orders.busy = False
    with ui.dialog() as dialog, ui.card().classes("ok-card w-full max-w-5xl gap-3"):
        with ui.row().classes("w-full items-center justify-between"):
            ui.label(
                t("Financial report", "Финансовый отчёт")
                if financial
                else t("Sales dashboard", "Аналитика продаж")
            ).classes("text-2xl font-medium")
            ui.button(t("Close", "Закрыть"), on_click=dialog.close).props(
                "flat no-caps"
            )
        customer = orders.options.get(
            orders.selected or "", t("All customers", "Все клиенты")
        )
        ui.label(
            t(
                "All customers · all orders · UTC · net profit includes recorded expenses only",
                "Все клиенты · все заказы · UTC · чистая прибыль учитывает только внесённые расходы",
            )
            if financial
            else customer
            + " · "
            + t(
                "Latest 500 orders · transaction dates in UTC",
                "Последние 500 заказов · даты операций в UTC",
            )
        ).classes("ok-muted text-sm")
        with ui.row().classes("items-center w-full gap-2"):
            start = (
                ui.input(t("From", "С даты"), value="")
                .props("type=date outlined stack-label dense")
                .classes("flex-1")
                .style("min-width:145px")
            )
            end = (
                ui.input(t("Through", "По дату"), value="")
                .props("type=date outlined stack-label dense")
                .classes("flex-1")
                .style("min-width:145px")
            )
            apply = ui.button(t("Apply dates", "Применить даты")).props("no-caps")
            reset = ui.button(t("All dates", "Все даты")).props("flat no-caps")
        error = ui.label().props('role="alert"').classes("text-negative")
        body = ui.column().classes("w-full gap-4")

        def render() -> None:
            try:
                total, daily, products = summarize(
                    source, start.value or "", end.value or ""
                )
            except ValueError:
                error.set_text(t("Check the date range.", "Проверьте диапазон дат."))
                return
            error.set_text("")
            body.clear()
            with body:
                if len(daily) > 5000:
                    ui.label(
                        t(
                            "Select at most 5,000 active days.",
                            "Выберите не более 5 000 дней с операциями.",
                        )
                    )
                    return
                if not daily:
                    ui.label(
                        t(
                            "No transactions for these dates.",
                            "За выбранные даты нет операций.",
                        )
                        if financial
                        else t(
                            "No sales or returns for these dates.",
                            "За выбранные даты нет продаж и возвратов.",
                        )
                    ).props('role="status"')
                    return
                headings = [
                    t("Orders"),
                    t("Gross sales", "До скидок"),
                    t("Discounts", "Скидки"),
                    t("Refunds", "Возвраты"),
                    t("Net sales", "Выручка"),
                ]
                if orders.cost:
                    headings.extend(cart.profit_labels())
                if financial:
                    headings.extend(
                        [t("Expenses", "Расходы"), t("Net profit", "Чистая прибыль")]
                    )

                def values(day: Day) -> list[str]:
                    return [
                        str(day.orders),
                        amount(day.gross),
                        amount(day.discounts),
                        amount(day.refunds),
                        amount(day.net),
                        *(cart.profit_values(day.net, day.cost) if orders.cost else []),
                        *(
                            [amount(day.expense), amount(day.profit)]
                            if financial
                            else []
                        ),
                    ]

                with ui.row().classes("w-full gap-3"):
                    for title, value in zip(headings, values(total), strict=True):
                        with (
                            ui.column().classes("flex-1 gap-1").style("min-width:118px")
                        ):
                            ui.label(title).classes("ok-muted text-sm")
                            ui.label(value).classes("text-xl font-medium").style(
                                "overflow-wrap:anywhere;max-width:100%"
                            )
                ui.label(
                    t("Net sales and net profit", "Выручка и чистая прибыль")
                    if financial
                    else t("Net sales and gross profit", "Выручка и валовая прибыль")
                    if orders.cost
                    else t("Net sales by active day", "Выручка по дням с операциями")
                ).classes("text-lg")
                ui.echart(
                    {
                        "animation": False,
                        "color": ["#4174d9", "#159678"],
                        "legend": {"show": bool(orders.cost), "top": 0},
                        "tooltip": {"trigger": "axis", "renderMode": "richText"},
                        "grid": {
                            "left": 8,
                            "right": 22,
                            "top": 38 if orders.cost else 18,
                            "bottom": 8,
                            "containLabel": True,
                        },
                        "xAxis": {
                            "type": "category",
                            "data": list(daily),
                            "axisLabel": {"hideOverlap": True},
                        },
                        "yAxis": {"type": "value"},
                        "series": [
                            {
                                "name": t("Net sales", "Выручка"),
                                "type": "line",
                                "symbolSize": 8,
                                "areaStyle": {"opacity": 0.09},
                                "data": [d.net / 100 for d in daily.values()],
                            },
                            *(
                                [
                                    {
                                        "name": t("Net profit", "Чистая прибыль")
                                        if financial
                                        else t("Gross profit", "Валовая прибыль"),
                                        "type": "line",
                                        "symbolSize": 8,
                                        "data": [
                                            d.profit / 100 for d in daily.values()
                                        ],
                                    }
                                ]
                                if orders.cost
                                else []
                            ),
                        ],
                    },
                    renderer="svg",
                ).classes("w-full h-56")
                if financial:
                    categories: dict[str, int] = defaultdict(int)
                    for event in source:
                        if event.expense and event.day in daily:
                            categories[event.category] += event.expense
                    if categories:
                        ui.label(
                            t("Expenses by category", "Расходы по категориям")
                        ).classes("text-lg")
                        for label, cents in sorted(
                            categories.items(), key=lambda item: -item[1]
                        )[:10]:
                            with ui.row().classes("w-full justify-between"):
                                ui.label(label).style(
                                    "overflow-wrap:anywhere;max-width:100%"
                                )
                                ui.label(amount(cents))
                        if len(categories) > 10:
                            ui.label(
                                t(
                                    "Showing the ten largest categories.",
                                    "Показаны 10 крупнейших категорий.",
                                )
                            ).classes("ok-muted")
                else:
                    ui.label(
                        t(
                            "Top products · units sold less returns",
                            "Топ товаров · продажи за вычетом возвратов, шт.",
                        )
                    ).classes("text-lg")
                if products and not financial:
                    maximum = products[0][2]
                    names = Counter(label for _, label, _ in products)
                    for pid, label, count in products:
                        with ui.column().classes("gap-1 w-full"):
                            with ui.row().classes(
                                "w-full justify-between items-center"
                            ):
                                ui.label(
                                    f"{label} · {pid[:8]}"
                                    if names[label] > 1
                                    else label
                                ).classes("text-base").style(
                                    "overflow-wrap:anywhere;max-width:100%"
                                )
                                ui.label(str(count)).classes("font-medium")
                            ui.linear_progress(
                                value=count / maximum, show_value=False
                            ).props("rounded size=7px").classes("w-full")
                elif not financial:
                    ui.label(
                        t(
                            "No products with positive net units.",
                            "Нет товаров с положительным числом продаж.",
                        )
                    )
                columns = ["UTC", *headings]
                rows = [
                    dict(zip(columns, [day, *values(stats)], strict=True))
                    for day, stats in reversed(daily.items())
                ]
                table(State(rows), columns, exports=("csv", "json"))

        def clear() -> None:
            start.set_value("")
            end.set_value("")
            render()

        apply.on_click(render)
        reset.on_click(clear)
        render()
    dialog.on("hide", dialog.delete)
    dialog.open()
