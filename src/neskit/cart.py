"""Priced orders: compute the entire batch before changing stock."""

import asyncio
import json
import re
import sqlite3
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import uuid4

from nicegui import ui

from .i18n import t
from .storage import PARENT, Conflict, Record, stock_change

if TYPE_CHECKING:
    from .records_table import RecordsTable

LINES = "__neskit_lines"
LIMIT = 20


@dataclass(frozen=True)
class Line:
    product: str
    label: str
    units: int
    cents: int
    movement: str
    discount: int = 0
    returns: tuple[tuple[int, int, str], ...] = ()
    cost: int | None = None

    @property
    def remaining(self) -> int:
        return self.units - sum(qty for _, qty, _ in self.returns)


def discounted(cents: int, percent: int) -> int:
    if type(percent) is not int or not 0 <= percent <= 100:
        raise ValueError("Enter a whole discount from 0 to 100%.")
    return (cents * (100 - percent) + 50) // 100


@dataclass(frozen=True)
class Sales:
    gross: int = 0
    discounts: int = 0
    refunds: int = 0
    net: int = 0
    cost: int = 0

    def add(self, lines: list[Line]) -> "Sales":
        gross = sum(line.units * line.cents for line in lines)
        paid = discounted(gross, lines[0].discount)
        net = discounted(
            sum(line.remaining * line.cents for line in lines), lines[0].discount
        )
        return Sales(
            self.gross + gross,
            self.discounts + gross - paid,
            self.refunds + paid - net,
            self.net + net,
            self.cost + sum(line.remaining * (line.cost or 0) for line in lines),
        )


def price(value: object) -> int:
    amount = Decimal(str(value)) * 100
    if not 0 <= amount < 10**16 or amount != int(amount):
        raise ValueError("Use a non-negative price with at most two decimal places.")
    return int(amount)


def money(cents: int) -> str:
    if cents < 0:
        return "-" + money(-cents)
    return f"{cents // 100}.{cents % 100:02d}"


def ratio(profit: int, base: int) -> str:
    if base <= 0:
        return "—"
    hundredths = (abs(profit) * 10000 + base // 2) // base
    return money(-hundredths if profit < 0 else hundredths) + "%"


def profit_labels() -> list[str]:
    return [
        t("Cost of sales", "Себестоимость"),
        t("Gross profit", "Валовая прибыль"),
        t("Gross margin", "Маржа"),
        t("Return on cost", "Рентабельность затрат"),
    ]


def profit_values(net: int, cost: int) -> list[str]:
    profit = net - cost
    return [money(cost), money(profit), ratio(profit, net), ratio(profit, cost)]


def total(lines: list[Line]) -> str:
    return money(
        discounted(sum(line.units * line.cents for line in lines), lines[0].discount)
    )


def refund_history(lines: list[Line]) -> list[tuple[int, int]]:
    """Reconstruct each return from its revision, using the original prices."""
    events: dict[int, int] = {}
    gross = sum(line.units * line.cents for line in lines)
    for line in lines:
        for revision, units, _ in line.returns:
            events[revision] = events.get(revision, 0) + units * line.cents
    result = []
    for revision, value in sorted(events.items()):
        before = discounted(gross, lines[0].discount)
        gross -= value
        result.append((revision - 1, before - discounted(gross, lines[0].discount)))
    return result


def encode(lines: list[Line]) -> str:
    legacy = (
        lines[0].cost is None
        and not lines[0].discount
        and (
            all(not x.returns for x in lines)
            or all(
                len(x.returns) == 1 and x.returns[0][0] == 2 and not x.remaining
                for x in lines
            )
        )
    )
    rows = []
    for x in lines:
        extra = (
            [x.returns[0][2] if x.returns else ""]
            if legacy
            else [x.discount, x.returns]
        )
        row = [x.product, x.label, x.units, x.cents, x.movement, *extra]
        if x.cost is not None:
            row.append(x.cost)
        rows.append(row)
    return json.dumps(rows, ensure_ascii=False)


def decode(raw: object, revision: int) -> list[Line]:
    if not isinstance(raw, str) or revision < 1:
        raise ValueError("Invalid order.")
    items = json.loads(raw)
    if not isinstance(items, list) or not 1 <= len(items) <= LIMIT:
        raise ValueError("Invalid cart.")
    lines: list[Line] = []
    seen = set()
    revisions: set[int] = set()
    for row in items:
        if (
            not isinstance(row, list)
            or len(row) not in (6, 7, 8)
            or len(row) != len(items[0])
        ):
            raise ValueError("Invalid order line.")
        if len(row) == 6:
            if (
                revision not in (1, 2)
                or not isinstance(row[5], str)
                or bool(row[5]) != (revision == 2)
            ):
                raise ValueError("Invalid order line.")
            discount, events = 0, ([[2, row[2], row[5]]] if row[5] else [])
        else:
            discount, events = row[5:7]
        cost = row[7] if len(row) == 8 else None
        if len(row) == 8 and (type(cost) is not int or not 0 <= cost < 10**16):
            raise ValueError("Invalid unit cost.")
        discounted(0, discount)
        if not isinstance(events, list) or (lines and discount != lines[0].discount):
            raise ValueError("Invalid order discount.")
        history: list[tuple[int, int, str]] = []
        for event in events:
            if not isinstance(event, list) or len(event) != 3:
                raise ValueError("Invalid return movement.")
            rev, qty, mid = event
            if (
                type(rev) is not int
                or not (history[-1][0] if history else 1) < rev <= revision
                or type(qty) is not int
                or qty <= 0
                or not isinstance(mid, str)
                or not mid
            ):
                raise ValueError("Invalid return movement.")
            revisions.add(rev)
            history.append((rev, qty, mid))
        line = Line(
            row[0], row[1], row[2], row[3], row[4], discount, tuple(history), cost
        )
        if (
            not all(
                isinstance(s, str) for s in (line.product, line.label, line.movement)
            )
            or not line.label.isprintable()
            or not 1 <= len(line.label) <= 80
            or type(line.units) is not int
            or not 1 <= line.units < 10**14
            or type(line.cents) is not int
            or not 0 <= line.cents < 10**16
            or line.product in seen
            or line.remaining < 0
        ):
            raise ValueError("Invalid order line.")
        seen.add(line.product)
        lines.append(line)
    if len(revisions) != revision - 1:
        raise ValueError("Invalid return history.")
    return lines


async def commit(
    orders: "RecordsTable",
    customer: str,
    items: list[tuple[str, int]],
    cancel: Record | None = None,
    *,
    discount: int = 0,
    returns: dict[str, int] | None = None,
) -> None:
    discounted(0, discount)
    if returns is not None and (
        not cancel
        or not returns
        or any(type(n) is not int or n <= 0 for n in returns.values())
    ):
        raise ValueError("Check return quantities.")
    if returns is not None:
        returns = returns.copy()
    stock, clients = orders.catalog, orders.parent
    if not orders.price or not stock or not clients:
        raise ValueError("Select a stock table.")
    if not cancel and (
        not 1 <= len(items) <= LIMIT or len({pid for pid, _ in items}) != len(items)
    ):
        raise ValueError("Choose 1–20 distinct products.")
    snapshot = {r.id: r for r in stock.entries}
    label = next(
        k for k in stock.schema if k not in (stock.stock, orders.price, orders.cost)
    )

    def apply(db: sqlite3.Connection | None) -> None:
        assert stock and clients

        def find(bucket: str, key: str, preview: list[Record]) -> Record:
            if db:
                row = db.execute(
                    "SELECT revision,payload FROM neskit_records WHERE bucket=? AND id=?",
                    (bucket, key),
                ).fetchone()
                if row:
                    return Record(key, row[0], json.loads(row[1]))
            else:
                for r in preview:
                    if r.id == key:
                        return r
            raise Conflict

        if db:
            db.execute("BEGIN IMMEDIATE")
        previous = None
        if cancel:
            previous = find(orders.bucket, cancel.id, orders.entries)
            if previous.revision != cancel.revision:
                raise Conflict
            lines = decode(previous.data[LINES], previous.revision)
            if not any(x.remaining for x in lines):
                raise Conflict
            if returns is not None and not returns.keys() <= {x.product for x in lines}:
                raise ValueError("Check return quantities.")
            client_id = str(previous.data[PARENT])
        else:
            if not db and len(orders.entries) >= 500:
                raise ValueError("Preview limit: 500 records")
            client_id = customer
            lines = []
            for pid, units in items:
                if (
                    pid not in snapshot
                    or type(units) is not int
                    or not 0 < units < 10**14
                ):
                    raise ValueError("Enter a positive whole quantity.")
                product = find(stock.bucket, pid, stock.entries)
                lines.append(
                    Line(
                        pid,
                        str(product.data[label]),
                        units,
                        price(product.data[orders.price]),
                        "",
                        discount,
                        cost=price(product.data[orders.cost]) if orders.cost else None,
                    )
                )
        find(clients.bucket, client_id, clients.entries)
        changes = []
        for i, line in enumerate(lines):
            qty = line.remaining if returns is None else returns.get(line.product, 0)
            if qty > line.remaining:
                raise ValueError("Check return quantities.")
            if not qty:
                continue
            current = find(stock.bucket, line.product, stock.entries)
            if not cancel and current.revision != snapshot[line.product].revision:
                raise Conflict
            updated, movement = stock_change(
                current, stock.stock, qty if cancel else -line.units
            )
            changes.append((current, updated, movement))
            lines[i] = (
                replace(
                    line,
                    returns=(*line.returns, (cancel.revision + 1, qty, movement.id)),
                )
                if cancel
                else replace(line, movement=movement.id)
            )
        count = sum(line.units for line in lines)
        if count >= 10**14:
            raise ValueError("Balance exceeds 14 digits.")
        encoded = encode(lines)
        order = Record(
            cancel.id if cancel else uuid4().hex,
            cancel.revision + 1 if cancel else 1,
            {PARENT: client_id, orders.quantity: count, LINES: encoded},
        )
        if db:

            def insert(bucket: str, record: Record) -> None:
                db.execute(
                    "INSERT INTO neskit_records(bucket,id,revision,payload) VALUES(?,?,1,?)",
                    (bucket, record.id, json.dumps(record.data, ensure_ascii=False)),
                )

            for _, updated, movement in changes:
                db.execute(
                    "UPDATE neskit_records SET revision=?,payload=? WHERE id=?",
                    (
                        updated.revision,
                        json.dumps(updated.data, ensure_ascii=False),
                        updated.id,
                    ),
                )
                insert(stock.journal, movement)
            if cancel:
                db.execute(
                    "UPDATE neskit_records SET revision=?,payload=? WHERE id=?",
                    (
                        order.revision,
                        json.dumps(order.data, ensure_ascii=False),
                        order.id,
                    ),
                )
            else:
                insert(orders.bucket, order)
        else:
            for current, updated, movement in changes:
                stock.entries[stock.entries.index(current)] = updated
                stock.movements.insert(0, movement)
                orders.preview_dates[movement.id] = str(movement.data["utc"])[:10]
                stock.traded.add(updated.id)
            del stock.movements[500:]
            if previous:
                orders.entries[orders.entries.index(previous)] = order
            else:
                orders.entries.insert(0, order)

    if orders.store:
        await asyncio.to_thread(orders.store._run, apply)
    else:
        apply(None)


def editor(orders: "RecordsTable") -> Callable[[], tuple[list[tuple[str, int]], int]]:
    stock = orders.catalog
    assert stock
    prices = {}
    choices = {}
    for r in stock.entries:
        try:
            if orders.cost:
                price(r.data[orders.cost])
            prices[r.id] = price(r.data[orders.price])
        except ValueError:
            continue
        choices[r.id] = (
            f"{orders.product_names[r.id]} · {money(prices[r.id])} · {stock.stock}: {r.data[stock.stock]}"
        )
    if not choices:
        ui.label(
            t(
                "Add stock with a valid price first.",
                "Сначала добавьте товары с корректной ценой.",
            )
        )
    elif len(choices) < len(stock.entries):
        ui.label(
            t(
                "Products with invalid prices or costs are hidden.",
                "Товары с некорректной ценой или себестоимостью скрыты.",
            )
        )
    rows: list[tuple[ui.select, ui.input, ui.label]] = []
    container = ui.column().classes("w-full gap-2")
    discount = (
        ui.input(t("Discount (%)", "Скидка (%)"), value="0")
        .props("outlined dense maxlength=3 inputmode=numeric")
        .classes("w-full")
    )
    summary = ui.label().classes("text-lg font-medium").props('role="status"')

    def percent() -> int:
        if not re.fullmatch(r"[0-9]{1,3}", discount.value) or int(discount.value) > 100:
            raise ValueError("Enter a whole discount from 0 to 100%.")
        return int(discount.value)

    def update() -> None:
        cents = 0
        for product, qty, subtotal in rows:
            n = int(qty.value) if re.fullmatch(r"[1-9][0-9]{0,13}", qty.value) else 0
            amount = prices.get(product.value, 0) * n
            cents += amount
            subtotal.set_text(money(amount))
        try:
            paid = discounted(cents, percent())
        except ValueError as exc:
            summary.set_text(t(str(exc)))
            return
        summary.set_text(t("Order total", "Итого по заказу") + ": " + money(paid))

    def add() -> None:
        if len(rows) >= LIMIT:
            ui.notify(t("Choose 1–20 distinct products."))
            return
        with container, ui.column().classes("w-full gap-1") as group:
            product = (
                ui.select(choices, label=t("Product"), with_input=True)
                .props("outlined dense")
                .classes("w-full")
            )
            with ui.row().classes("items-center w-full"):
                qty = (
                    ui.input(orders.quantity, value="1")
                    .props("outlined dense maxlength=14 inputmode=numeric")
                    .classes("w-28")
                )
                subtotal = ui.label()
                row = (product, qty, subtotal)
                rows.append(row)

                def remove() -> None:
                    rows.remove(row)
                    group.delete()
                    update()

                ui.button(t("Remove", "Убрать"), on_click=remove).props("flat no-caps")
            product.on_value_change(update)
            qty.on_value_change(update)
        update()

    discount.on_value_change(update)
    add()
    ui.button(t("Add item", "Добавить позицию"), on_click=add).props("flat no-caps")

    def read() -> tuple[list[tuple[str, int]], int]:
        items = []
        for product, qty, _ in rows:
            if product.value not in choices:
                raise ValueError("Select a product.")
            if not re.fullmatch(r"[1-9][0-9]{0,13}", qty.value):
                raise ValueError("Enter a positive whole quantity.")
            items.append((product.value, int(qty.value)))
        return items, percent()

    return read


def details(
    orders: "RecordsTable", order: Record, refresh: Callable[[], Awaitable[None]]
) -> None:
    lines = decode(order.data[LINES], order.revision)
    sales = Sales().add(lines)
    with ui.dialog() as dialog, ui.card().classes("ok-card w-full max-w-lg"):
        ui.label(t("Order", "Заказ") + " · " + order.id[:8]).classes("text-xl")
        for line in lines:
            ui.label(
                f"{line.label} · {line.units} × {money(line.cents)} = {money(line.units * line.cents)}"
            )
            if line.returns:
                ui.label(
                    t("Returned", "Возвращено") + f": {line.units - line.remaining}"
                ).classes("ok-muted")
            if line.cost is not None:
                ui.label(
                    t("Unit cost", "Себестоимость за единицу") + ": " + money(line.cost)
                ).classes("ok-muted")
        if lines[0].discount:
            ui.label(
                t("Discount", "Скидка")
                + f" {lines[0].discount}% · {money(sales.discounts)}"
            )
        ui.label(t("Order total", "Итого по заказу") + ": " + total(lines)).classes(
            "text-lg"
        )
        error = ui.label().props('role="alert"').classes("text-negative")
        if orders.cost:
            for label, value in zip(
                profit_labels(), profit_values(sales.net, sales.cost), strict=True
            ):
                ui.label(f"{label}: {value}")
        if order.revision > 1:
            ui.label(
                t("Refunds", "Возвраты")
                + ": "
                + money(sales.refunds)
                + " · "
                + t("Net sales", "Выручка")
                + ": "
                + money(sales.net)
            )
            with ui.expansion(t("Return history", "История возвратов")).classes(
                "w-full"
            ):
                for number, amount in refund_history(lines):
                    ui.label(f"№ {number} · {money(amount)}")

        async def reverse(selected: dict[str, int] | None = None) -> None:
            if orders.busy:
                return
            orders.busy = True
            try:
                await commit(orders, "", [], order, returns=selected)
            except Conflict:
                error.set_text(
                    t(
                        "Order changed. Refresh records.",
                        "Заказ изменился. Обновите записи.",
                    )
                )
                return
            except (ValueError, sqlite3.Error, OSError):
                error.set_text(
                    t("Could not return stock.", "Не удалось вернуть товар на склад.")
                )
                return
            finally:
                orders.busy = False
            dialog.close()
            await refresh()

        if any(line.remaining for line in lines):
            with ui.expansion(t("Partial return", "Частичный возврат")).classes(
                "w-full"
            ):
                fields = {}
                for line in lines:
                    if line.remaining:
                        fields[line.product] = (
                            ui.input(
                                f"{line.label} · {line.product[:8]} · {t('Available', 'Доступно')}: {line.remaining}",
                                value="0",
                            )
                            .props("outlined dense maxlength=14 inputmode=numeric")
                            .classes("w-full")
                        )
                quote = ui.label().props('role="status"')

                def quantities() -> dict[str, int]:
                    result = {}
                    for item in lines:
                        if item.product not in fields:
                            continue
                        raw = fields[item.product].value
                        if (
                            not re.fullmatch(r"[0-9]{1,14}", raw)
                            or int(raw) > item.remaining
                        ):
                            raise ValueError("Check return quantities.")
                        if int(raw):
                            result[item.product] = int(raw)
                    return result

                def update_quote() -> None:
                    try:
                        selected = quantities()
                        gross = sum(
                            (x.remaining - selected.get(x.product, 0)) * x.cents
                            for x in lines
                        )
                        quote.set_text(
                            t("Refund", "К возврату")
                            + ": "
                            + money(sales.net - discounted(gross, lines[0].discount))
                        )
                    except ValueError as exc:
                        quote.set_text(t(str(exc)))

                async def submit_return() -> None:
                    try:
                        selected = quantities()
                        if not selected:
                            raise ValueError("Check return quantities.")
                    except ValueError as exc:
                        quote.set_text(t(str(exc)))
                        return
                    await reverse(selected)

                for control in fields.values():
                    control.on_value_change(update_quote)
                update_quote()
                ui.button(
                    t("Confirm return", "Подтвердить возврат"), on_click=submit_return
                ).props("no-caps")
            with ui.expansion(t("Cancel order", "Отменить заказ")).classes("w-full"):
                ui.button(
                    t("Return all to stock", "Вернуть всё на склад"),
                    on_click=lambda: reverse(),
                ).props("no-caps color=negative")
        else:
            ui.label(t("Cancelled", "Отменён"))
        ui.button(t("Close", "Закрыть"), on_click=dialog.close).props("flat no-caps")
    dialog.on("hide", dialog.delete)
    dialog.open()
