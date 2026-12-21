"""Editable SQLite collection with a page-local, non-persistent design preview."""

import hashlib
import json
import logging
import re
import sqlite3
from collections.abc import Awaitable, Callable, Mapping, Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from nicegui import ui

from . import analytics, cart
from .core import State
from .data import table
from .dataset import NUMBER, Dataset, Sum
from .formats import Cell, check_columns
from .forms import FieldError
from .i18n import ru, t
from .storage import (
    MOVEMENT,
    PARENT,
    PRODUCT,
    Collection,
    Conflict,
    InUse,
    Record,
    Sale,
    stock_change,
)

TYPES = {
    "text": "Text",
    "integer": "Integer",
    "decimal": "Decimal",
    "date": "Date",
    "boolean": "Yes / No",
}
KEY = "__record_id"
ParentSpec = (
    tuple[str, str, str] | tuple[str, str, str, str] | tuple[str, str, str, str, str]
)


def fields(spec: str) -> dict[str, str]:
    pairs = [part.partition(":") for part in spec.split(",")]
    names = [name.strip() for name, _, _ in pairs]
    check_columns(names)
    if len(names) > 8 or len(set(n.casefold() for n in names)) != len(names):
        raise ValueError("Use 1–8 distinct field names")
    result = {}
    for name, (_, _, kind) in zip(names, pairs, strict=True):
        if name == KEY or not name.isprintable() or len(name) > 32 or kind not in TYPES:
            raise ValueError("Choose a field type and a name up to 32 characters")
        result[name] = kind
    return result


def check_sum(schema: dict[str, str], spec: Sum) -> None:
    if (
        schema.get(spec.value) not in ("integer", "decimal")
        or schema.get(spec.group) in (None, "boolean")
        or not spec.top
    ):
        raise ValueError("SQLite charts need a category, numeric sum and Top 100")


def parse(kind: str, value: object) -> Cell:
    if kind == "boolean" and type(value) is bool:
        return value
    if (
        not isinstance(value, str)
        or not (text := value.strip())
        or len(text) > 80
        or not (text.replace("\n", "") if kind == "text" else text).isprintable()
    ):
        raise ValueError("enter 1–80 characters")
    if kind == "text":
        return text
    if kind == "integer" and re.fullmatch(r"[+-]?[0-9]{1,14}", text):
        return int(text)
    if kind == "decimal" and NUMBER.fullmatch(text):
        return format(Decimal(text), "f")
    if kind == "date":
        try:
            if date.fromisoformat(text).isoformat() == text:
                return text
        except ValueError:
            pass
        raise ValueError("use YYYY-MM-DD")
    raise ValueError("enter a valid " + kind)


def form_value(kind: str, value: str) -> object:
    if not isinstance(value, str):
        raise ValueError("Invalid form value")
    if kind == "boolean":
        token = value.strip().casefold()
        if token in ("true", "1", "да"):
            return True
        if token in ("false", "0", "нет"):
            return False
    parse(kind, value)
    return value


def schema_editor(spec: str) -> Callable[[], str]:
    rows: list[tuple[ui.input, ui.select]] = []
    ui.label(t("Fields", "Поля")).classes("builder-caption")
    with ui.column().classes("w-full gap-2") as container:

        def add(name: str = "", kind: str = "text") -> None:
            if len(rows) >= 8:
                ui.notify(t("Up to 8 fields", "Не более 8 полей"), type="warning")
                return
            with (
                container,
                ui.row().classes("w-full items-center no-wrap gap-2") as row,
            ):
                title = (
                    ui.input(t("Field name", "Название поля"), value=name)
                    .props("dense outlined maxlength=32")
                    .classes("min-w-0 flex-1")
                )
                choice = (
                    ui.select(
                        {k: t(v) for k, v in TYPES.items()}, label=t("Type"), value=kind
                    )
                    .props("dense outlined")
                    .style("width:115px")
                )
                rows.append((title, choice))

                def remove() -> None:
                    rows.remove((title, choice))
                    row.delete()

                ui.button(icon="close", on_click=remove).props(
                    'flat dense aria-label="Remove field"'
                )

        for name, kind in fields(spec).items():
            add(name, kind)
    ui.button(
        t("Add field", "Добавить поле"), icon="add", on_click=lambda: add()
    ).props("flat no-caps")
    ui.label(
        t(
            "Preview rows are temporary. Running apps use SQLite. Changing field names or types opens a separate collection; the original rows stay on disk.",
            "Данные предпросмотра временные. Приложение хранит записи в SQLite. При смене названий или типов полей создаётся новая коллекция, исходные записи остаются на диске.",
        )
    ).classes("ok-muted text-sm")

    def read() -> str:
        if any(set(name.value) & {":", ","} for name, _ in rows):
            raise ValueError("Field names cannot contain commas or colons")
        return ",".join(f"{name.value.strip()}:{kind.value}" for name, kind in rows)

    return read


class RecordsTable(Dataset):
    empty_hint = "Add a record to the linked SQLite table."

    def __init__(
        self,
        uid: str,
        spec: str,
        sums: Sequence[Sum] = (),
        *,
        path: Path | None = None,
        previous: Dataset | None = None,
        parent: ParentSpec | None = None,
        stock: str = "",
        price: str = "",
        cost: str = "",
        catalog: tuple[str, str, str, str] | None = None,
        catalog_preview: Dataset | None = None,
        parent_preview: Dataset | None = None,
        previews: dict[str, dict[str, Dataset]] | None = None,
    ):
        self.schema = fields(spec)
        super().__init__(list(self.schema), sums)
        for s in sums:
            check_sum(self.schema, s)
        identity = json.dumps([uid, self.schema], sort_keys=True).encode()
        self.parent = None
        self.previews = previews
        self.options: dict[str, str] = {}
        self.parent_label = ""
        self.parent_display = ""
        self.selected: str | None = None
        self.bucket = hashlib.sha256(identity).hexdigest()
        self.stock = stock
        self.price = price
        self.cost = cost
        self.expense_rows: list[Record] = []
        self.expense_labels: dict[str, str] = {}
        self.total_label = "Order total"
        self.status_label = "Order status"
        self.statuses = ("Posted", "Cancelled", "Partially returned")
        self.sales = cart.Sales()
        self.financial_labels = ["Discount", "Refunds", "Net sales"]
        if cost:
            self.financial_labels.extend(
                ["Cost of sales", "Gross profit", "Gross margin", "Return on cost"]
            )
        self.journal = ""
        self.movements: list[Record] = []
        self.preview_dates: dict[str, str] = {}
        self.traded: set[str] = set()
        if stock:
            if parent or self.schema.get(stock) != "integer" or len(self.schema) < 2:
                raise ValueError(
                    "Choose an integer balance field on an independent table with at least two fields."
                )
            self.bucket = hashlib.sha256(
                identity + b":stock:" + stock.encode()
            ).hexdigest()
            self.journal = "ref:stock:" + self.bucket[:54]
        if parent:
            parent_uid, spec_parent, label = parent[:3]
            self.parent = RecordsTable(
                parent_uid,
                spec_parent,
                path=path,
                previous=parent_preview,
                stock=parent[3] if len(parent) >= 4 else "",
            )
            if len(parent) == 5:
                self.parent_display = parent[4]
                if (
                    not isinstance(self.parent_display, str)
                    or self.parent_display not in self.parent.schema
                    or self.parent_display == self.parent.stock
                ):
                    raise ValueError("Choose a valid parent display field.")
            if PARENT in self.schema:
                raise ValueError("Reserved link field")
            self.parent_label = label[:64].strip() or "ID"
            while self.parent_label in self.columns or self.parent_label == KEY:
                self.parent_label += " · ID"
            self.columns.insert(0, self.parent_label)
            self.bucket = (
                "ref:"
                + hashlib.sha256(identity + self.parent.bucket.encode()).hexdigest()[
                    :60
                ]
            )
        self.catalog: RecordsTable | None = None
        self.product_names: dict[str, str] = {}
        self.quantity = ""
        self.product_label = ""
        if catalog:
            quantities = [k for k, v in self.schema.items() if v == "integer"]
            if (
                not self.parent
                or self.parent.stock
                or len(quantities) != 1
                or {PRODUCT, MOVEMENT}.intersection(self.schema)
            ):
                raise ValueError(
                    "Orders need a customer table and exactly one integer quantity field."
                )
            self.quantity = quantities[0]
            pid, pspec, label, balance = catalog
            if not balance:
                raise ValueError("Select a stock table.")
            self.catalog = RecordsTable(pid, pspec, path=path, stock=balance)
            if (
                not path
                and isinstance(catalog_preview, RecordsTable)
                and catalog_preview.bucket == self.catalog.bucket
            ):
                self.catalog = catalog_preview
            self.product_label = label[:64].strip() or "SKU"
            while self.product_label in self.columns or self.product_label == KEY:
                self.product_label += " · ID"
            self.columns.insert(1, self.product_label)
            self.bucket = (
                "ref:"
                + hashlib.sha256(
                    (self.bucket + self.catalog.bucket).encode()
                ).hexdigest()[:60]
            )
        if price:
            if (
                not self.catalog
                or self.catalog.schema.get(price) != "decimal"
                or len(self.catalog.schema) < 3
                or len(self.schema) != 1
                or cart.LINES in self.schema
            ):
                raise ValueError(
                    "Use a decimal product price and only one integer field in orders."
                )
            self.bucket = (
                "ref:"
                + hashlib.sha256((self.bucket + ":cart:" + price).encode()).hexdigest()[
                    :60
                ]
            )
        if cost:
            if (
                not self.catalog
                or not price
                or cost == price
                or self.catalog.schema.get(cost) != "decimal"
                or len(self.catalog.schema) < 4
            ):
                raise ValueError(
                    "Choose a separate decimal unit cost field and a product label."
                )
            self.bucket = (
                "ref:"
                + hashlib.sha256((self.bucket + ":cost:" + cost).encode()).hexdigest()[
                    :60
                ]
            )
        self.store = Collection(path, self.bucket) if path is not None else None
        self.entries: list[Record] = []
        if (
            not self.store
            and isinstance(previous, RecordsTable)
            and previous.bucket == self.bucket
        ):
            self.entries = previous.entries.copy()
            self.movements = previous.movements.copy()
            self.preview_dates = previous.preview_dates.copy()
            self.expense_rows = previous.expense_rows.copy()
            self.traded = previous.traded.copy()
        self.busy = False
        self._chart_refresh = False
        self._table_refresh: Callable[[], Awaitable[None]] | None = None

    def publish_entries(self) -> None:
        rows = []
        sales = cart.Sales()
        for r in self.entries:
            if self.selected and r.data.get(PARENT) != self.selected:
                continue
            row = {**r.data, KEY: r.id}
            if self.parent:
                key = str(row.pop(PARENT))
                row[self.parent_label] = self.options.get(key, key)
            if self.price:
                lines = cart.decode(row.pop(cart.LINES), r.revision)
                row[self.product_label] = ", ".join(item.label for item in lines)[:240]
                row[self.total_label] = cart.total(lines)
                state = (
                    0
                    if r.revision == 1
                    else 2
                    if any(x.remaining for x in lines)
                    else 1
                )
                row[self.status_label] = self.statuses[state]
                sales = sales.add(lines)
                amounts = cart.Sales().add(lines)
                financial = [
                    cart.money(v)
                    for v in (amounts.discounts, amounts.refunds, amounts.net)
                ]
                if self.cost:
                    financial.extend(cart.profit_values(amounts.net, amounts.cost))
                row.update(zip(self.financial_labels, financial, strict=True))
            elif self.catalog:
                pid = str(row.pop(PRODUCT))
                row.pop(MOVEMENT)
                row[self.product_label] = self.product_names.get(pid, pid)
            if self.expense_labels:
                row = {self.expense_labels.get(k, k): v for k, v in row.items()}
            rows.append(row)
        self._publish(rows, imported=True)
        self.sales = sales

    async def reload(self) -> None:
        if self.store:
            self.entries = await self.store.latest(500, parent_id=self.selected)
        if self.parent:
            await self.parent.reload()
            parents = self.parent.entries.copy()
            if self.parent.store:
                ids = {str(r.data[PARENT]) for r in self.entries}
                if self.selected:
                    ids.add(self.selected)
                parents.extend(
                    await self.parent.store.by_ids(ids - {r.id for r in parents})
                )
            field = self.parent_display or next(
                c for c in self.parent.columns if c != self.parent.stock
            )
            self.options = {r.id: f"{r.data[field]} · {r.id[:8]}" for r in parents}
        if self.catalog:
            if self.catalog.store:
                self.catalog.entries = await self.catalog.store.latest(500)
            products = self.catalog.entries.copy()
            if self.catalog.store and not self.price:
                missing = {str(r.data[PRODUCT]) for r in self.entries} - {
                    r.id for r in products
                }
                products.extend(await self.catalog.store.by_ids(missing))
            label = next(
                c
                for c in self.catalog.columns
                if c not in (self.catalog.stock, self.price, self.cost)
            )
            self.product_names = {
                r.id: f"{r.data[label]} · {r.id[:8]}" for r in products
            }
        self.publish_entries()

    async def submit_form(self, values: dict[str, str]) -> None:
        if (
            self.stock
            or self.parent
            or self.catalog
            or values.keys() != self.schema.keys()
        ):
            raise ValueError("Incompatible records form")
        if self.busy:
            raise Conflict
        data: dict[str, object] = {}
        for name, value in values.items():
            kind = self.schema[name]
            try:
                data[name] = form_value(kind, value)
            except ValueError:
                raise FieldError(name, kind) from None
        self.busy = True
        try:
            await self.write(data)
        finally:
            self.busy = False
        # A failed refresh must never invite a retry of the committed insert.
        try:
            await (self._table_refresh or self.reload)()
        except Exception:
            logging.getLogger(__name__).warning("Record saved; refresh failed")

    async def write(
        self, values: Mapping[str, object], old: Record | None = None
    ) -> None:
        if self.price:
            raise InUse
        if self.expense_labels:
            values = {
                **values,
                "Amount": cart.money(analytics.expense_cents(values.get("Amount"))),
            }
        data = {}
        for name, kind in self.schema.items():
            if name == self.stock:
                data[name] = old.data[name] if old else 0
                continue
            try:
                data[name] = parse(kind, values.get(name))
            except ValueError as exc:
                if name == self.quantity:
                    raise ValueError("Enter a positive whole quantity.") from exc
                raise ValueError(f"{name}: {exc}") from exc
        if self.parent:
            key = values.get(PARENT)
            if not isinstance(key, str) or not key:
                raise ValueError("Choose a linked record.")
            if not self.store and not any(r.id == key for r in self.parent.entries):
                raise Conflict
            data[PARENT] = key
        if self.catalog:
            if old:
                raise InUse
            assert self.parent
            product = next(
                (r for r in self.catalog.entries if r.id == values.get(PRODUCT)), None
            )
            if not product:
                raise ValueError("Select a product.")
            units = data[self.quantity]
            if type(units) is not int or units <= 0:
                raise ValueError("Enter a positive whole quantity.")
            if self.catalog.store:
                await self.catalog.store.move_stock(
                    product,
                    self.catalog.stock,
                    -units,
                    self.catalog.journal,
                    sale=Sale(self.bucket, self.parent.bucket, data),
                )
                return
            if len(self.entries) >= 500:
                raise ValueError("Preview limit: 500 records")
            await self.catalog.move(product, -units)
            data[PRODUCT] = product.id
            data[MOVEMENT] = self.catalog.movements[0].id
        if self.store:
            await self.store.save(
                data,
                previous=old,
                parent_bucket=self.parent.bucket if self.parent else None,
                preserve=self.stock,
            )
        elif old:
            self.entries[self.entries.index(old)] = Record(
                old.id, old.revision + 1, data
            )
        else:
            if len(self.entries) >= 500:
                raise ValueError("Preview limit: 500 records")
            self.entries.insert(0, Record(uuid4().hex, 1, data))

    async def move(self, old: Record, delta: int) -> None:
        if not self.stock:
            raise ValueError("Stock tracking is disabled.")
        if self.store:
            await self.store.move_stock(old, self.stock, delta, self.journal)
            return
        if old not in self.entries:
            raise Conflict
        updated, movement = stock_change(old, self.stock, delta)
        self.entries[self.entries.index(old)] = updated
        self.movements.insert(0, movement)
        self.traded.add(old.id)
        del self.movements[500:]

    async def history(self) -> list[Record]:
        if not self.stock:
            return []
        if self.store:
            return await Collection(self.store.path, self.journal).latest(500)
        return self.movements.copy()

    async def remove(self, old: Record) -> None:
        if self.catalog:
            raise InUse
        if self.store:
            await self.store.delete(old)
            return
        if old.id in self.traded:
            raise InUse
        for page in (self.previews or {}).values():
            for table_data in page.values():
                if (
                    isinstance(table_data, RecordsTable)
                    and table_data.parent
                    and any(r.data.get(PARENT) == old.id for r in table_data.entries)
                ):
                    raise InUse
        self.entries.remove(old)

    def linked_chart(self, spec: Sum, *, title: str, source: str) -> None:
        """Read a table owned by another page without mounting its editor."""
        self.empty_hint = t(
            f"Add a record on {source}.", f"Добавьте запись на странице «{source}»."
        )
        self.chart(spec, title=title)
        ui.label(
            t(
                f"Source: {source} · Latest 500 records",
                f"Источник: {source} · Последние 500 записей",
            )
        ).classes("ok-muted text-sm")
        if not self.store:
            self.publish_entries()
            return

        if self._chart_refresh:
            return
        self._chart_refresh = True
        status = ui.label().props('role="status"').classes("text-negative")

        async def refresh() -> None:
            if self.busy:
                return
            self.busy = True
            try:
                await self.reload()
                status.set_text("")
            except (sqlite3.Error, OSError, ValueError):
                status.set_text(
                    "Could not refresh charts. Check the database and retry."
                )
            finally:
                self.busy = False

        ui.button(
            t("Refresh linked charts", "Обновить графики"), on_click=refresh
        ).props("flat no-caps")
        ui.timer(0.01, refresh, once=True)

    def stock_controls(self, refresh: Callable) -> None:
        field = next(c for c in self.schema if c != self.stock)

        def transact(sign: int) -> None:
            items = {r.id: r for r in self.entries}
            if not items:
                ui.notify(t("Add a product first.", "Сначала добавьте товар."))
                return
            action = t("Receive", "Поступление") if sign == 1 else t("Sell", "Продажа")
            with ui.dialog() as dialog, ui.card().classes("ok-card w-full max-w-md"):
                ui.label(action).classes("text-xl")
                product = (
                    ui.select(
                        {
                            k: f"{r.data[field]} · {r.data[self.stock]} · {k[:8]}"
                            for k, r in items.items()
                        },
                        label=t("Product"),
                        with_input=True,
                        value=next(iter(items)) if len(items) == 1 else None,
                    )
                    .classes("w-full")
                    .props("outlined dense")
                )
                qty = (
                    ui.input(t("Quantity", "Количество"))
                    .props("outlined inputmode=numeric maxlength=14")
                    .classes("w-full")
                )
                error = ui.label().classes("text-negative").props('role="alert"')
                committed = False

                async def submit() -> None:
                    nonlocal committed
                    if self.busy or committed:
                        return
                    item = items.get(product.value)
                    if not item:
                        error.set_text(t("Select a product.", "Выберите товар."))
                        return
                    if not re.fullmatch(r"[1-9][0-9]{0,13}", qty.value):
                        error.set_text(t("Enter a positive whole quantity."))
                        return
                    self.busy = True
                    try:
                        await self.move(item, sign * int(qty.value))
                        committed = True
                    except Conflict:
                        error.set_text(
                            t(
                                "Stock changed. Cancel and refresh.",
                                "Остаток изменился. Отмените операцию и обновите записи.",
                            )
                        )
                        return
                    except ValueError as exc:
                        error.set_text(t(str(exc)))
                        return
                    except (sqlite3.Error, OSError):
                        error.set_text(
                            t(
                                "Write failed. Try again.",
                                "Не удалось записать операцию. Повторите попытку.",
                            )
                        )
                        return
                    finally:
                        self.busy = False
                    dialog.close()
                    await refresh()

                with ui.row():
                    ui.button(t("Confirm", "Подтвердить"), on_click=submit).props(
                        "no-caps"
                    )
                    ui.button(t("Cancel"), on_click=dialog.close).props("flat no-caps")
            dialog.on("hide", dialog.delete)
            dialog.open()

        async def show_history() -> None:
            try:
                moves = await self.history()
                products = self.entries
                if self.store:
                    products = await self.store.by_ids(
                        {str(m.data[PARENT]) for m in moves}
                    )
            except (sqlite3.Error, OSError):
                ui.notify(t("Cannot load history.", "Не удалось открыть журнал."))
                return
            names = {r.id: r.data[field] for r in products}
            with ui.dialog() as dialog, ui.card().classes("ok-card w-full max-w-3xl"):
                ui.label(t("Latest 500 movements", "Последние 500 операций")).classes(
                    "text-xl"
                )
                labels = [t("Product"), t("Change", "Изменение"), t("Balance"), "UTC"]
                rows = []
                for m in moves:
                    key = str(m.data[PARENT])
                    rows.append(
                        dict(
                            zip(
                                labels,
                                [
                                    f"{names.get(key, '')} · {key[:8]}",
                                    m.data["delta"],
                                    m.data["balance"],
                                    m.data["utc"],
                                ],
                                strict=True,
                            )
                        )
                    )
                table(State(rows), labels, searchable=True, exports=("csv", "json"))
                ui.button(t("Close", "Закрыть"), on_click=dialog.close).props(
                    "flat no-caps"
                )
            dialog.on("hide", dialog.delete)
            dialog.open()

        ui.button(t("Receive", "Поступление"), on_click=lambda: transact(1)).props(
            "outline no-caps"
        )
        ui.button(t("Sell", "Продажа"), on_click=lambda: transact(-1)).props(
            "outline no-caps"
        )
        ui.button(t("Movements", "Журнал операций"), on_click=show_history).props(
            "flat no-caps"
        )

    def expense_table(self) -> "RecordsTable":
        if not self.cost:
            raise ValueError("Expenses require a cost field.")
        ledger = RecordsTable(self.bucket, "Date:date,Category:text,Amount:decimal")
        ledger.bucket = "exp:" + self.bucket[4:]
        if self.store:
            ledger.store = Collection(self.store.path, ledger.bucket)
        else:
            ledger.entries = self.expense_rows
        ledger.expense_labels = {
            "Date": "Date",
            "Category": "Category",
            "Amount": "Amount",
        }
        return ledger

    def show_expenses(self) -> None:
        ledger = self.expense_table()
        ledger.expense_labels = {
            "Date": t("Date", "Дата"),
            "Category": t("Category", "Категория"),
            "Amount": t("Amount", "Сумма"),
        }
        ledger.columns = list(ledger.expense_labels.values())
        with ui.dialog() as dialog, ui.card().classes("ok-card w-full max-w-3xl"):
            ui.label(t("Operating expenses", "Операционные расходы")).classes(
                "text-2xl"
            )
            ui.label(
                t(
                    "All customers · latest 500 entries · UTC dates",
                    "Все клиенты · последние 500 записей · даты по UTC",
                )
            ).classes("ok-muted")
            ledger.table()
            ui.button(t("Close", "Закрыть"), on_click=dialog.close).props(
                "flat no-caps"
            )
        dialog.on("hide", dialog.delete)
        dialog.open()

    def table(self, *, title: str = "") -> None:
        if self.price:
            self.statuses = (
                t("Posted", "Оформлен"),
                t("Cancelled", "Отменён"),
                t("Partially returned", "Частичный возврат"),
            )
            self.total_label = t("Order total", "Итого по заказу")
            self.status_label = t("Order status", "Статус заказа")
            while self.total_label in self.columns:
                self.total_label += " ·"
            while self.status_label in self.columns:
                self.status_label += " ·"
            self.columns.extend([self.total_label, self.status_label])
            self.financial_labels = []
            for name in (
                t("Discount", "Скидка"),
                t("Refunds", "Возвраты"),
                t("Net sales", "Выручка"),
                *(cart.profit_labels() if self.cost else []),
            ):
                while name in self.columns:
                    name += " ·"
                self.financial_labels.append(name)
                self.columns.append(name)
        ui.label(title).classes("nk-section").props('role="heading" aria-level="2"')
        ui.label(
            t("SQLite · Latest 500 records", "SQLite · Последние 500 записей")
            if self.store
            else t(
                "Preview only · Test records are not saved",
                "Предпросмотр · Тестовые записи не сохраняются",
            )
        ).classes("ok-muted text-sm")
        status = ui.label().props('role="status"').classes("text-sm")
        selector = None
        if self.parent:
            selector = (
                ui.select(
                    {},
                    label=t("Filter by", "Фильтр") + ": " + self.parent_label,
                    with_input=True,
                )
                .props("clearable outlined dense")
                .classes("w-full")
            )

        metrics = []
        if self.price:
            ui.label(
                t(
                    "Sales summary · customer filter only, before table search",
                    "Продажи · по фильтру клиента, до поиска в таблице",
                )
            ).classes("ok-muted text-sm")
            with ui.row().classes("w-full gap-3"):
                for title_text in [
                    t("Gross sales", "До скидок"),
                    *self.financial_labels,
                ]:
                    with ui.column().classes("gap-1 flex-1").style("min-width:130px"):
                        ui.label(title_text).classes("ok-muted text-sm")
                        metrics.append(
                            ui.label("—")
                            .classes("text-xl font-medium")
                            .style("overflow-wrap:anywhere;max-width:100%")
                        )

        async def refresh() -> None:
            if self.busy:
                return
            self.busy = True
            try:
                if selector:
                    selector.disable()
                    self.selected = selector.value
                await self.reload()
                if selector:
                    if self.selected and self.selected not in self.options:
                        self.selected = None
                        await self.reload()
                    selector.set_options(
                        self.options,
                        value=self.selected if self.selected in self.options else None,
                    )
                if metrics:
                    s = self.sales
                    values = [
                        cart.money(v) for v in (s.gross, s.discounts, s.refunds, s.net)
                    ]
                    if self.cost:
                        values.extend(cart.profit_values(s.net, s.cost))
                    for metric, value in zip(metrics, values, strict=True):
                        metric.set_text(value)
                status.set_text(
                    f"Записей: {len(self.view.get())}"
                    if ru()
                    else "1 record"
                    if len(self.view.get()) == 1
                    else f"{len(self.view.get())} records"
                )
            except (sqlite3.Error, OSError, ValueError):
                status.set_text(
                    t(
                        "Could not read records. Check the database and refresh.",
                        "Не удалось прочитать записи. Проверьте базу и обновите таблицу.",
                    )
                )
            finally:
                if selector:
                    selector.enable()
                self.busy = False

        self._table_refresh = refresh

        def form(old: Record | None = None) -> None:
            with ui.dialog() as dialog, ui.card().classes("ok-card w-full max-w-md"):
                ui.label(
                    t("Edit record", "Изменить запись")
                    if old
                    else t("New order", "Новый заказ")
                    if self.catalog
                    else t("New record", "Новая запись")
                ).classes("text-xl")
                controls: dict[
                    str, ui.input | ui.textarea | ui.checkbox | ui.select
                ] = {}
                if self.parent:
                    initial = str(old.data[PARENT]) if old else self.selected
                    controls[PARENT] = (
                        ui.select(
                            self.options,
                            label=self.parent_label,
                            value=initial if initial in self.options else None,
                            with_input=True,
                        )
                        .classes("w-full")
                        .props("outlined dense")
                    )
                    if not self.options:
                        ui.label(
                            t("Add a record first", "Сначала добавьте запись")
                            + ": "
                            + self.parent_label
                        )
                read_items = cart.editor(self) if self.price else None
                if self.catalog and not self.price:
                    if not self.catalog.entries:
                        ui.label(
                            t(
                                "Add a product and receive stock first.",
                                "Сначала добавьте товар на складе и оформите поступление.",
                            )
                        )
                    controls[PRODUCT] = (
                        ui.select(
                            {
                                r.id: f"{self.product_names[r.id]} · {self.catalog.stock}: {r.data[self.catalog.stock]}"
                                for r in self.catalog.entries
                                if r.id in self.product_names
                            },
                            label=self.product_label,
                            with_input=True,
                        )
                        .classes("w-full")
                        .props("outlined dense")
                    )
                    ui.label(
                        t(
                            "Posting deducts stock. Posted orders are read-only.",
                            "При оформлении товар спишется со склада. Готовый заказ нельзя изменить.",
                        )
                    ).classes("ok-muted text-sm")
                for name, kind in self.schema.items():
                    if self.price:
                        continue
                    if name == self.stock:
                        ui.label(f"{name}: {old.data[name] if old else 0}")
                        continue
                    value = old.data[name] if old else ""
                    if kind == "boolean":
                        controls[name] = ui.checkbox(name, value=bool(value))
                    elif kind == "text" and "\n" in str(value):
                        controls[name] = (
                            ui.textarea(name, value=str(value))
                            .classes("w-full")
                            .props("outlined dense maxlength=160")
                        )
                    else:
                        control = (
                            ui.input(
                                self.expense_labels.get(name, name), value=str(value)
                            )
                            .classes("w-full")
                            .props(
                                "outlined dense maxlength=160"
                                if kind == "text"
                                else "outlined dense maxlength=80"
                            )
                        )
                        if kind == "date":
                            control.props("type=date")
                        elif name == self.quantity:
                            control.props("inputmode=numeric maxlength=14")
                        elif kind in ("integer", "decimal"):
                            control.props("inputmode=decimal")
                        controls[name] = control
                next(iter(controls.values())).props("autofocus")
                error = ui.label().classes("text-negative").props('role="alert"')

                committed = False

                async def submit(delete: bool = False) -> None:
                    nonlocal committed
                    if self.busy or committed:
                        return
                    self.busy = True
                    try:
                        if delete and old:
                            await self.remove(old)
                        elif read_items:
                            if not controls[PARENT].value:
                                raise ValueError("Choose a linked record.")
                            items, discount = read_items()
                            await cart.commit(
                                self, controls[PARENT].value, items, discount=discount
                            )
                        else:
                            await self.write(
                                {k: c.value for k, c in controls.items()}, old
                            )
                        committed = True
                    except InUse:
                        if self.stock:
                            error.set_text(
                                t(
                                    "Products with movements or links cannot be deleted.",
                                    "Товар с операциями или связями удалить нельзя.",
                                )
                            )
                            return
                        error.set_text(
                            t(
                                "Reassign or delete linked records first.",
                                "Сначала переназначьте или удалите связанные записи.",
                            )
                        )
                        return
                    except Conflict:
                        error.set_text(
                            t(
                                "Record changed or removed. Cancel and refresh before editing.",
                                "Запись изменена или удалена. Отмените правку и обновите таблицу.",
                            )
                        )
                        return
                    except ValueError as exc:
                        error.set_text(t(str(exc)))
                        return
                    except (sqlite3.Error, OSError):
                        error.set_text(
                            t(
                                "Write failed. Check the database and try again.",
                                "Не удалось сохранить запись. Проверьте базу и повторите попытку.",
                            )
                        )
                        return
                    finally:
                        self.busy = False
                    dialog.close()
                    await refresh()

                with ui.row():
                    ui.button(
                        t("Post order", "Оформить заказ")
                        if self.catalog
                        else t("Save record", "Сохранить запись"),
                        on_click=submit,
                    ).props("no-caps")
                    ui.button(t("Cancel"), on_click=dialog.close).props("flat no-caps")
                    if old:

                        async def confirm() -> None:
                            await submit(True)

                        with ui.expansion(t("Delete record", "Удалить запись")).classes(
                            "w-full"
                        ):
                            ui.button(
                                t("Confirm deletion", "Подтвердить удаление"),
                                on_click=confirm,
                            ).props("no-caps color=negative")
            dialog.on("hide", dialog.delete)
            dialog.open()

        def edit(row: Mapping[str, object]) -> None:
            entry = next((r for r in self.entries if r.id == row[KEY]), None)
            if entry:
                if self.price:
                    cart.details(self, entry, refresh)
                else:
                    form(entry)

        if selector:
            selector.on_value_change(refresh)
        with ui.row().classes("items-center"):
            ui.button(
                t("New order", "Новый заказ")
                if self.catalog
                else t("Add product", "Добавить товар")
                if self.stock
                else t("Add record", "Добавить запись"),
                icon="add",
                on_click=lambda: form(),
            ).props("no-caps")
            if self.stock:
                self.stock_controls(refresh)
            if self.cost:
                ui.button(t("Expenses", "Расходы"), on_click=self.show_expenses).props(
                    "outline no-caps"
                )
                ui.button(
                    t("Financial report", "Финансовый отчёт"),
                    on_click=lambda: analytics.dashboard(self, financial=True),
                ).props("outline no-caps")
            if self.price:
                ui.button(
                    t("Sales dashboard", "Аналитика продаж"),
                    on_click=lambda: analytics.dashboard(self),
                ).props("outline no-caps")
            ui.button(t("Refresh records", "Обновить записи"), on_click=refresh).props(
                "flat no-caps"
            )
        table(
            self.view,
            self.columns,
            searchable=True,
            sortable=True,
            exports=("csv", "json"),
            on_edit=None if self.catalog and not self.price else edit,
            details=bool(self.price),
        )
        ui.timer(0.01, refresh, once=True)
