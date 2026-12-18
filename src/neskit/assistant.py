"""Turn a page brief into a validated, editable Builder proposal."""

import os
import re
from collections.abc import Callable
from dataclasses import replace
from typing import Literal
from uuid import uuid4

from nicegui import ui
from pydantic import BaseModel, ConfigDict, Field

from .builder import (
    LIMIT,
    Block,
    Draft,
    actions_draft,
    api_draft,
    finance_draft,
    motion_draft,
    orders_draft,
)
from .dataset import Sum
from .i18n import t
from .providers import Model


class Component(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal[
        "title",
        "pixel_banner",
        "animated_metric",
        "text",
        "badge",
        "text_input",
        "date_input",
        "select",
        "checkbox",
        "switch",
        "slider",
        "progress",
        "counter",
        "action",
        "table",
        "sqlite",
        "chart",
    ]
    label: str
    value: str
    source: int
    group: str
    measure: str

    def block(self) -> Block:
        binding = None
        if self.group or self.measure:
            if self.kind != "chart" or not self.group or not self.measure:
                raise ValueError("Only a chart can sum a table column")
            binding = Sum(self.group, self.measure, top=True)
        return Block(self.kind, self.label, self.value, self.source, binding)


class PagePlan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    columns: Literal[1, 2, 3]
    blocks: list[Component] = Field(min_length=1, max_length=LIMIT)

    def draft(self) -> Draft:
        return Draft(tuple(item.block() for item in self.blocks), self.columns)


INSTRUCTIONS = """Design one editable Neskit page. Match the user's language.
Return only the requested structured data, no code, URLs or secrets.
Give every block a short label. All unused strings are empty; source is 0
unless linked, otherwise a 1-based position in this list. Start with a title.
value: select uses comma-separated choices, checkbox/switch On or Off, date_input
YYYY-MM-DD or empty, slider/progress 0..100, counter or animated_metric 0..9999,
pixel_banner uses a #RRGGBB accent, e.g. #1745df. text_input optional
initial text. title/text/badge use label only. action targets a slider, progress
or counter (including animated_metric) with value add:10, subtract:10, set:50 or reset. chart uses points
like East:200, West:160 optionally scaled by a numeric source. table value is
comma-separated column names for uploaded files. sqlite value is up to 8 fields,
e.g. Client:text,Region:text,Units:integer,Amount:decimal,Due:date,Paid:boolean.
A chart summing a table or sqlite source has empty value and exact column names
in group and measure. Use a numeric measure. All other group and measure are empty.
User brief:
"""


def offline(brief: str) -> Draft:
    text = brief.casefold()
    ru = bool(re.search("[а-яё]", text))
    if re.search(
        "studio pulse|pixel banner|animated metric|пиксель|анимированн|загрузка студии",
        text,
    ):
        draft = motion_draft()
    elif re.search(r"\bapi\b|апи|json", text):
        draft = api_draft()
    elif re.search("финанс|доход|расход|бюджет|finance|budget|cash flow", text):
        draft = finance_draft()
    elif re.search("заказ|склад|заявк|клиент|order|inventory|sqlite|crm", text):
        draft = orders_draft()
    elif re.search("продаж|прогноз|sales|forecast|slider|ползунок", text):
        draft = actions_draft()
        if ru:
            labels = (
                "План продаж",
                "Цель",
                "Прибавить 10",
                "Вычесть 10",
                "Весь план",
                "Сбросить",
                "Прогноз",
            )
            draft = replace(
                draft,
                blocks=tuple(
                    replace(
                        b,
                        label=label,
                        value="Восток:200, Запад:160, Север:120, Юг:240"
                        if b.kind == "chart"
                        else b.value,
                    )
                    for b, label in zip(draft.blocks, labels, strict=True)
                ),
            )
        match = re.search(r"(?<![\d.,])(100|[1-9]?\d)\s*%", text)
        if match:
            draft = replace(
                draft,
                blocks=tuple(
                    replace(b, value=match[1]) if b.kind == "slider" else b
                    for b in draft.blocks
                ),
            )
    elif re.search(
        r"задач|\bдела\b|чеклист|task|checklist|todo|счётчик|счетчик|counter", text
    ):
        draft = Draft(
            (
                Block("title", "Задачи" if ru else "Tasks"),
                Block("text_input", "Исполнитель" if ru else "Owner"),
                Block("date_input", "Срок" if ru else "Due date"),
                Block("counter", "Выполнено" if ru else "Completed", "0"),
                Block(
                    "action",
                    "Отменить одну" if ru else "Remove one",
                    "subtract:1",
                    source=4,
                ),
                Block("action", "Сбросить" if ru else "Reset count", "reset", source=4),
            ),
            columns=2,
        )
    else:
        raise ValueError(
            "Try Studio pulse, sales, orders, finance, API or tasks. Offline mode uses keyword templates."
        )
    count = re.search(r"\b([123])\s*[- ]?\s*(?:колон|столб|column)", text)
    # Avoid reusing a previous project's preview data or SQLite collection IDs.
    return Draft(
        tuple(replace(b, uid=uuid4().hex) for b in draft.blocks),
        int(count[1]) if count else draft.columns,
    )


async def propose(brief: str, *, use_model: bool = False) -> Draft:
    brief = brief.strip()
    if not 1 <= len(brief) <= 1500:
        raise ValueError("Describe your page in 1–1,500 characters.")
    if not use_model:
        return offline(brief)
    try:
        model = Model(
            provider="openai-compatible",
            name=os.environ["NESKIT_MODEL"].split(",")[0].strip(),
            base_url=os.environ["NESKIT_BASE_URL"],
            api_key=os.getenv("NESKIT_API_KEY", ""),
        )
        plan = await model.structured(INSTRUCTIONS + brief, PagePlan)
        return plan.draft()
    except ImportError:
        raise ValueError("Install neskit[ai] to connect a model.") from None
    except Exception:
        raise ValueError(
            "No valid layout received. Check the model, JSON schema support and brief."
        ) from None


def merge(page: Draft, proposal: Draft, *, append: bool) -> Draft:
    offset = len(page.blocks) if append else 0
    additions = tuple(
        replace(block, source=block.source + offset) if block.source else block
        for block in proposal.blocks
    )
    return replace(
        page,
        blocks=page.blocks[:offset] + additions,
        columns=page.columns if append else proposal.columns,
    )


def open_assistant(page: Draft, apply: Callable[[Draft], bool]) -> None:
    proposal: Draft | None = None
    running = False
    model = os.getenv("NESKIT_MODEL", "").split(",")[0].strip()
    available = bool(model and os.getenv("NESKIT_BASE_URL"))
    with (
        ui.dialog() as dialog,
        ui.card()
        .classes("ok-card w-full")
        .style("width:850px;max-width:94vw;border-radius:12px;padding:20px;gap:12px"),
    ):
        with ui.row().classes("w-full items-center"):
            ui.label(t("Layout assistant", "Помощник по макетам")).classes(
                "text-2xl font-medium"
            )
            ui.space()
            ui.button(t("Close"), on_click=dialog.close).props("flat no-caps")
        brief = (
            ui.textarea(
                t("Describe your page", "Опишите страницу"),
                placeholder="План продаж на 75%, 2 колонки",
            )
            .props("outlined autogrow maxlength=1500")
            .classes("w-full")
        )
        samples = []
        with ui.row().classes("gap-2"):
            for sample in (
                "Sales plan at 75%",
                "Studio pulse",
                "SQLite orders",
                "Task counter",
                "Finance",
                "API sales",
            ):
                samples.append(
                    ui.button(
                        t(sample), on_click=lambda text=t(sample): brief.set_value(text)
                    )
                    .props("flat dense no-caps")
                    .style("background:#eef1f7;color:#203dc2;padding:4px 10px")
                )
        remote = ui.switch(
            t("Use configured model", "Использовать настроенную модель"), value=False
        )
        remote.set_enabled(available)
        hint = ui.label().classes("ok-muted")
        status = ui.label().props('role="status"').classes("text-base")
        status.set_visibility(False)
        review = ui.column().classes("w-full min-w-0")

        def invalidate() -> None:
            nonlocal proposal
            proposal = None
            review.clear()
            review.set_visibility(False)
            status.set_visibility(False)
            if remote.value and available:
                hint.set_text(
                    t(
                        f"Generate sends the brief and layout instructions to {model}. No existing page data is included.",
                        f"Модель {model} получит описание и инструкции для макета без содержимого текущей страницы.",
                    )
                )
            else:
                hint.set_text(
                    t(
                        "Offline · English and Russian keyword templates. No model request.",
                        "Локальные шаблоны по ключевым словам на русском и английском. Запрос к модели не отправляется.",
                    )
                    + (
                        ""
                        if available
                        else t(
                            " Set NESKIT_MODEL and NESKIT_BASE_URL for AI.",
                            " Для подключения ИИ задайте NESKIT_MODEL и NESKIT_BASE_URL.",
                        )
                    )
                )
            append.disable()
            swap.disable()

        async def generate() -> None:
            nonlocal proposal, running
            if running or dialog.is_deleted:
                return
            running = True
            invalidate()
            create.disable()
            brief.disable()
            remote.disable()
            for sample_button in samples:
                sample_button.disable()
            prompt = brief.value
            status.set_visibility(True)
            status.set_text(t("Preparing layout…", "Подготовка макета…"))
            try:
                result = await propose(
                    prompt, use_model=bool(available and remote.value)
                )
                if dialog.is_deleted or not dialog.value or brief.value != prompt:
                    return
                if not remote.value:
                    from .layouts import local_example

                    result = local_example(result)
                review.set_visibility(True)
                with (
                    review,
                    ui.column()
                    .classes("builder-preview w-full")
                    .style("border:1px solid #dfe3ed;border-radius:10px;padding:20px"),
                ):
                    result.render({}, lambda *_: None)
                proposal = result
                fits = len(page.blocks) + len(result.blocks) <= LIMIT
                append.set_enabled(fits)
                swap.enable()
                status.set_text(
                    t(
                        f"Preview · {len(result.blocks)} blocks · {result.columns} {'column' if result.columns == 1 else 'columns'}. Apply to this page or close to discard.",
                        f"Предпросмотр · Блоков: {len(result.blocks)} · Колонок: {result.columns}. Примените макет или закройте окно.",
                    )
                    if fits
                    else t(
                        "Adding would exceed 24 blocks. Replace this page or request fewer blocks.",
                        "На странице не может быть больше 24 блоков. Замените страницу или сократите макет.",
                    )
                )
            except ValueError as exc:
                if not dialog.is_deleted:
                    review.clear()
                    review.set_visibility(False)
                    status.set_text(str(exc))
            finally:
                running = False
                if not dialog.is_deleted:
                    create.enable()
                    brief.enable()
                    remote.set_enabled(available)
                    for sample_button in samples:
                        sample_button.enable()

        def commit(add: bool) -> None:
            nonlocal proposal
            if proposal is None or running or dialog.is_deleted:
                return
            try:
                new = merge(page, proposal, append=add)
                if apply(new):
                    proposal = None
                    dialog.close()
            except ValueError as exc:
                status.set_text(str(exc))

        with (
            ui.row()
            .classes("w-full items-center gap-2")
            .style(
                "position:sticky;bottom:-20px;background:white;padding:12px 0;z-index:2"
            )
        ):
            create = ui.button(
                t("Generate layout", "Создать макет"), on_click=generate
            ).props("no-caps")
            append = ui.button(
                t("Add to page", "Добавить на страницу"), on_click=lambda: commit(True)
            ).props("outline no-caps")
            swap = ui.button(
                t("Replace page", "Заменить страницу"), on_click=lambda: commit(False)
            ).props("outline no-caps")
        brief.on_value_change(invalidate)
        remote.on_value_change(invalidate)
        invalidate()
    dialog.on("hide", dialog.delete)
    dialog.open()
