"""Editable examples. Each factory creates a fresh project without writing files."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from importlib.resources import files

from nicegui import ui

from .block_style import BlockStyle
from .builder import (
    TOOLS,
    Block,
    Draft,
    Page,
    Step,
    actions_draft,
    api_draft,
    finance_draft,
    motion_draft,
    orders_draft,
    serialize,
)
from .dataset import Sum
from .i18n import RU, ru, switcher, t
from .records_table import fields


def local_example(draft: Draft, *, russian: bool | None = None) -> Draft:
    """Localize only new examples, never imported designs or stored database keys."""
    if not (ru() if russian is None else russian):
        return draft

    def translate_label(text: str) -> str:
        return RU.get(text, text)

    def translate(blocks: tuple[Block, ...]) -> tuple[Block, ...]:
        result = []
        for b in blocks:
            value, binding = b.value, b.binding
            if b.kind == "sqlite":
                value = ",".join(
                    f"{translate_label(k)}:{v}" for k, v in fields(value).items()
                )
            elif b.kind in ("chart", "select"):
                value = translate_label(value)
            if binding and (
                b.linked_uid or (b.source and blocks[b.source - 1].kind == "sqlite")
            ):
                binding = replace(
                    binding,
                    group=translate_label(binding.group),
                    value=translate_label(binding.value),
                )
            result.append(
                replace(
                    b,
                    label=translate_label(b.label),
                    message=translate_label(b.message),
                    value=value,
                    binding=binding,
                    stock=translate_label(b.stock),
                    parent_display=translate_label(b.parent_display),
                    form_columns=tuple(translate_label(c) for c in b.form_columns),
                    price=translate_label(b.price),
                    cost=translate_label(b.cost),
                )
            )
        return tuple(result)

    return replace(
        draft,
        language="ru",
        home=translate_label(draft.home),
        blocks=translate(draft.blocks),
        pages=tuple(
            replace(p, name=translate_label(p.name), blocks=translate(p.blocks))
            for p in draft.pages
        ),
    )


def register(
    title: str,
    fields: str,
    chart: str,
    group: str,
    measure: str,
) -> tuple[Block, ...]:
    return (
        Block("title", title),
        Block("sqlite", "Records", fields),
        Block("chart", chart, source=2, binding=Sum(group, measure, top=True)),
    )


def client_orders() -> Draft:
    customers = Block("sqlite", "Customer", "Name:text,Region:text")
    orders = Block(
        "sqlite", "Orders", "Product:text,Amount:decimal", parent_uid=customers.uid
    )
    return Draft(
        (customers,),
        home="Clients",
        theme="Ocean",
        pages=(Page("Orders", "/orders", (orders,), 1),),
    )


def order_insights() -> Draft:
    orders = Block(
        "sqlite",
        "Sales ledger",
        "Customer:text,Region:text,Units:integer,Amount:decimal",
    )
    return Draft(
        (Block("title", "Order entry"), orders),
        home="Orders",
        theme="Ocean",
        pages=(
            Page(
                "Insights",
                "/insights",
                (
                    Block(
                        "chart",
                        "Units by region",
                        binding=Sum("Region", "Units", top=True),
                        linked_uid=orders.uid,
                    ),
                    Block(
                        "chart",
                        "Sales by customer",
                        binding=Sum("Customer", "Amount", top=True),
                        linked_uid=orders.uid,
                    ),
                ),
                2,
            ),
        ),
    )


def stock_ledger() -> Draft:
    return Draft(
        (
            Block(
                "sqlite",
                "Products",
                "Product:text,SKU:text,Balance:integer",
                stock="Balance",
            ),
            Block(
                "chart",
                "Stock by product",
                source=1,
                binding=Sum("Product", "Balance", top=True),
            ),
        ),
        home="Stock",
        theme="Ink",
    )


def sales_desk() -> Draft:
    customers = client_orders().blocks[0]
    stock = stock_ledger().blocks
    orders = Block(
        "sqlite",
        "Orders",
        "Units:integer",
        parent_uid=customers.uid,
        catalog_uid=stock[0].uid,
    )
    return Draft(
        (customers,),
        home="Clients",
        theme="Ocean",
        pages=(
            Page("Stock", "/stock", stock, 1),
            Page("Orders", "/orders", (orders,), 1),
        ),
    )


def order_cart() -> Draft:
    draft = sales_desk()
    stock, orders = draft.pages
    product, chart = stock.blocks
    return replace(
        draft,
        pages=(
            replace(
                stock,
                blocks=(
                    replace(
                        product,
                        value="Product:text,SKU:text,Price:decimal,Balance:integer",
                    ),
                    chart,
                ),
            ),
            replace(orders, blocks=(replace(orders.blocks[0], price="Price"),)),
        ),
    )


def profit_desk() -> Draft:
    draft = order_cart()
    stock, orders = draft.pages
    product, chart = stock.blocks
    return replace(
        draft,
        pages=(
            replace(
                stock,
                blocks=(
                    replace(
                        product,
                        value="Product:text,SKU:text,Price:decimal,Cost:decimal,Balance:integer",
                    ),
                    chart,
                ),
            ),
            replace(orders, blocks=(replace(orders.blocks[0], cost="Cost"),)),
        ),
    )


def inventory() -> Draft:
    return Draft(
        register(
            "Stock levels",
            "SKU:text,Location:text,Units:integer,Checked:date",
            "Units by location",
            "Location",
            "Units",
        ),
        home="Stock",
        theme="Ink",
        pages=(
            Page(
                "Purchases",
                "/purchases",
                register(
                    "Purchase orders",
                    "Supplier:text,SKU:text,Units:integer,Due:date,Received:boolean",
                    "Ordered units by supplier",
                    "Supplier",
                    "Units",
                ),
            ),
        ),
    )


def clients() -> Draft:
    return Draft(
        register(
            "Client pipeline",
            "Client:text,Stage:text,Value:decimal,Next contact:date",
            "Pipeline value by stage",
            "Stage",
            "Value",
        ),
        home="Pipeline",
        theme="Ocean",
        pages=(
            Page(
                "Activity",
                "/activity",
                register(
                    "Client activity",
                    "Client:text,Date:date,Type:text,Minutes:integer,Notes:text",
                    "Minutes by client",
                    "Client",
                    "Minutes",
                ),
            ),
        ),
    )


def budget() -> Draft:
    return replace(
        finance_draft(),
        home="Cash flow",
        theme="Paper",
        pages=(
            Page(
                "Budget",
                "/budget",
                register(
                    "Budget plan",
                    "Category:text,Owner:text,USD:decimal,Due:date",
                    "Planned USD by category",
                    "Category",
                    "USD",
                ),
            ),
        ),
    )


def workshop() -> Draft:
    return Draft(
        (
            Block("title", "Pottery workshop", uid="title"),
            Block("slider", "Participants", "8", uid="people"),
            Block("slider", "Portions per person", "3", uid="portions"),
            Block(
                "formula",
                "Clay portions",
                "*",
                uid="total",
                text_refs=("people", "portions"),
                style=BlockStyle(
                    background="#eaf0ff",
                    color="#1745df",
                    size=24,
                    weight=600,
                    padding=18,
                    radius=14,
                ),
            ),
            Block(
                "action",
                "Large group",
                "show:hidden",
                source=7,
                uid="group",
                steps=(Step("people", "set:16"), Step("portions", "set:4")),
                message="Group settings applied",
            ),
            Block(
                "action",
                "Reset workshop",
                "reset",
                source=2,
                uid="reset",
                steps=(Step("portions", "reset"), Step("note", "hide")),
            ),
            Block(
                "text",
                "Set out {1} aprons and tool kits.",
                uid="note",
                text_refs=("people",),
            ),
        )
    )


@dataclass(frozen=True)
class Layout:
    name: str
    description: str
    keywords: str
    build: Callable[[], Draft]


LAYOUTS = {
    "workshop": Layout(
        "Pottery workshop",
        "Calculate clay portions with two sliders and change both with one button.",
        "керамика глина мастерская калькулятор формулы действия кнопки",
        workshop,
    ),
    "order-insights": Layout(
        "Order insights",
        "Enter orders on one page and review two linked charts on another.",
        "связи заказы отчёт",
        order_insights,
    ),
    "client-orders": Layout(
        "Clients and orders",
        "Choose a client when entering an order and filter orders by client.",
        "связи справочник клиенты заказы crm",
        client_orders,
    ),
    "stock-ledger": Layout(
        "Stock ledger",
        "Receive products, record sales and review the movement history.",
        "склад товары продажи поступления остатки журнал",
        stock_ledger,
    ),
    "sales-desk": Layout(
        "Sales desk",
        "Post customer orders and deduct products from stock automatically.",
        "клиенты заказы товары продажи списание",
        sales_desk,
    ),
    "order-cart": Layout(
        "Order cart",
        "Sell several products together, keep original prices and reverse an order.",
        "корзина заказ цены возврат",
        order_cart,
    ),
    "profit-desk": Layout(
        "Profit desk",
        "Track cost of sales, gross profit and margin after discounts and returns.",
        "прибыль себестоимость маржа рентабельность",
        profit_desk,
    ),
    "inventory": Layout(
        "Inventory desk",
        "Count stock by location and track purchase orders.",
        "склад закупки остатки",
        inventory,
    ),
    "client-desk": Layout(
        "Client desk",
        "Compare deal stages and log time spent with clients.",
        "crm клиенты сделки",
        clients,
    ),
    "budget": Layout(
        "Budget planner",
        "Explore a sample ledger and plan expenses by category.",
        "бюджет финансы расходы",
        budget,
    ),
    "studio-pulse": Layout(
        "Studio pulse",
        "Estimate hours and costs as order volume changes.",
        "студия анимация",
        motion_draft,
    ),
    "api-sales": Layout(
        "API sales",
        "Refresh a regional sales chart from offline JSON snapshots.",
        "продажи апи",
        api_draft,
    ),
    "sales-actions": Layout(
        "Sales actions",
        "Change a forecast with a slider and four buttons.",
        "прогноз продажи",
        actions_draft,
    ),
    "order-book": Layout(
        "Order book",
        "Record orders and sum their value by region.",
        "заказы продажи",
        orders_draft,
    ),
    "finance": Layout(
        "Finance dashboard",
        "Filter transactions and compare cash flow by category.",
        "финансы доходы",
        finance_draft,
    ),
}


def gallery() -> None:
    ui.add_css(files("neskit").joinpath("layouts.css").read_text(encoding="utf-8"))
    with ui.row().classes("w-full items-center justify-between"):
        ui.link(t("Workspace"), "/")
        switcher()
    ui.label(t("Builder layouts")).classes("layouts-heading").props(
        'role="heading" aria-level="1"'
    )
    ui.label(
        t(
            "Try a layout in Builder. Choose Create project there to save your own copy.",
            "Откройте макет в конструкторе и нажмите «Создать проект», чтобы сохранить свою копию.",
        )
    ).classes("ok-muted text-base")
    with ui.row().classes("w-full items-center"):
        search = (
            ui.input(t("Search layouts", "Поиск макетов"))
            .props("outlined dense clearable maxlength=80")
            .classes("layout-search")
        )
        kind = (
            ui.select(
                {
                    name: t(name)
                    for name in [
                        "All layouts",
                        "Formulas",
                        "Multi-page",
                        "Linked pages",
                        "SQLite",
                        "Reports",
                        "API",
                        "Motion",
                    ]
                },
                label=t("Features", "Возможности"),
                value="All layouts",
            )
            .props("outlined dense")
            .classes("layout-filter")
        )
        count = ui.label().classes("ok-muted").props('role="status"')
    cards = []
    with ui.element("div").classes("layout-cards"):
        for key, entry in LAYOUTS.items():
            draft = local_example(entry.build())
            pages = draft.screens()
            blocks = [b for page in pages for b in page.blocks]
            kinds = {b.kind for b in blocks}
            features = {"All layouts"}
            if len(pages) > 1:
                features.add("Multi-page")
            if draft.links():
                features.add("Linked pages")
            for name, component in (
                ("Formulas", "formula"),
                ("SQLite", "sqlite"),
                ("API", "api"),
                ("Reports", "table"),
                ("Motion", "pixel_banner"),
            ):
                if component in kinds:
                    features.add(name)
            terms = " ".join(
                [
                    entry.name,
                    entry.description,
                    RU[entry.name],
                    RU[entry.description],
                    entry.keywords,
                    draft.theme,
                    *(p.name for p in pages),
                    *(b.label for b in blocks),
                    *(TOOLS[k][0] for k in kinds),
                ]
            ).casefold()
            with ui.element("article").classes("layout-card") as card:
                cards.append((card, terms, features))
                with (
                    ui.column()
                    .classes(f"layout-cover cover-{draft.theme.lower()}")
                    .props("aria-hidden=true")
                ):
                    ui.label(
                        " / ".join(p.name for p in pages)
                        if draft.pages
                        else draft.blocks[0].label
                    ).classes("cover-title")
                    table = next(
                        (
                            b
                            for b in draft.blocks
                            if b.kind in ("sqlite", "table", "api")
                        ),
                        None,
                    )
                    if table:
                        with ui.element("div").classes("cover-table"):
                            for column in table.options()[:3]:
                                ui.label(column)
                    else:
                        with ui.row().classes("cover-bars"):
                            for height in (35, 65, 50, 95, 78, 100):
                                ui.element("span").style(f"height:{height}%")
                ui.label(
                    f"Страниц: {len(pages)} · Блоков: {len(blocks)} · {draft.theme}"
                    if ru()
                    else f"{len(pages)} {'pages' if len(pages) > 1 else 'page'} · {len(blocks)} blocks · {draft.theme}"
                ).classes("ok-muted")
                ui.label(t(entry.name)).classes("layout-name").props(
                    'role="heading" aria-level="2"'
                )
                ui.label(t(entry.description)).classes("text-base")
                with ui.row().classes("layout-actions items-center"):
                    ui.link(
                        t("Open in Builder", "Открыть в конструкторе"),
                        f"/builder?example={key}",
                    ).props(
                        f'aria-label="Открыть в конструкторе: {t(entry.name)}"'
                        if ru()
                        else f'aria-label="Open {entry.name} in Builder"'
                    )
                    ui.button(
                        t("Draft JSON", "Макет JSON"),
                        on_click=lambda d=draft, k=key: ui.download.content(
                            serialize(d).encode(),
                            f"{k}.json",
                            media_type="application/json",
                        ),
                    ).props(
                        f'flat no-caps aria-label="Скачать макет: {t(entry.name)}"'
                        if ru()
                        else f'flat no-caps aria-label="Download {entry.name} draft"'
                    )

    empty = ui.label(
        t(
            "No matches. Clear the search or choose another feature.",
            "Ничего не найдено. Очистите поиск или измените фильтр.",
        )
    ).classes("text-base")

    def filter_cards() -> None:
        words = (search.value or "").casefold().split()
        shown = 0
        for card, terms, features in cards:
            visible = kind.value in features and all(word in terms for word in words)
            card.set_visibility(visible)
            shown += visible
        count.set_text(f"{shown} {t('of', 'из')} {len(cards)}")
        empty.set_visibility(not shown)

    search.on_value_change(filter_cards)
    kind.on_value_change(filter_cards)
    filter_cards()
