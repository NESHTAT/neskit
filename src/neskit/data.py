import asyncio
import csv
import io
import math
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any, Literal, TypeVar

from nicegui import events, ui

from .core import State
from .formats import (
    MAX_INPUT,
    DataIssue,
    Format,
    Records,
    check_columns,
    export_data,
    read_json,
    read_xlsx,
    records,
)
from .i18n import t

T = TypeVar("T")
MAX_CSV = MAX_INPUT
Rows = list[dict[str, str]]


def read_csv(data: bytes) -> Rows:
    """Parse bounded, rectangular UTF-8 data. Names are never used as paths."""
    if not 0 < len(data) <= MAX_CSV or b"\0" in data:
        raise ValueError("Invalid CSV size or content")
    try:
        reader = csv.reader(
            io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True
        )
        header = next(reader, [])
        for i, name in enumerate(header[:32]):
            if name in header[:i]:
                raise DataIssue(
                    f"Header row 1, column {i + 1}: duplicate field {name[:64]!r}"
                )
        if (
            not 1 <= len(header) <= 32
            or len(set(header)) != len(header)
            or any(not h.strip() or len(h) > 64 for h in header)
        ):
            raise ValueError("Invalid header")
        rows: Rows = []
        for values in reader:
            if (
                len(rows) >= 5000
                or len(values) != len(header)
                or any(len(v) > 256 for v in values)
            ):
                raise ValueError("Invalid row or too many rows")
            rows.append(dict(zip(header, values, strict=True)))
        if not rows:
            raise ValueError("No data")
        return rows
    except csv.Error as exc:
        raise ValueError("Malformed CSV") from exc


def csv_upload(target: State[T], parse: Callable[[Rows], T]) -> None:
    _upload(lambda rows: target.set(parse(rows)), {"csv": read_csv}, "CSV")


def data_upload(
    target: State[Records], *, xlsx: bool = False, required: Sequence[str] = ()
) -> None:
    if required:
        check_columns(required)

    def validate(incoming: Records) -> Records:
        if not incoming or not set(required) <= incoming[0].keys():
            raise ValueError("No data or missing required columns")
        return incoming

    readers: dict[str, Callable[[bytes], Any]] = {"csv": read_csv, "json": read_json}
    if xlsx:
        readers["xlsx"] = read_xlsx
    _upload(
        lambda rows: target.set(validate(rows)),
        readers,
        " / ".join(k.upper() for k in readers),
    )


def _upload(
    commit: Callable[[Any], None],
    readers: dict[str, Callable[[bytes], Any]],
    label: str,
    *,
    explain: bool = False,
    loaded: int = 0,
) -> None:
    client = ui.context.client
    client.request.state.ok_upload_client = client.id
    busy = False
    status: ui.label
    upload: ui.upload

    async def accept(e: events.UploadEventArguments) -> None:
        nonlocal busy
        if busy:
            return
        busy = True
        try:
            if e.file.size() > MAX_CSV:
                raise ValueError("Too large")
            extension = e.file.name.rpartition(".")[2].lower()
            reader = readers[extension]
            incoming = await asyncio.to_thread(reader, await e.file.read())
            commit(incoming)
        except ImportError:
            status.set_text("Install the xlsx extra to read this file")
        except DataIssue as exc:
            status.set_text(
                f"{exc}. Previous data retained." if explain else f"Invalid {label}"
            )
        except (ValueError, KeyError, OverflowError):
            status.set_text(f"Invalid {label}")
        else:
            status.set_text(f"Loaded {len(incoming)} rows")
        finally:
            busy = False
            upload.reset()

    upload = ui.upload(
        label=f"Upload {label}",
        auto_upload=True,
        max_file_size=MAX_CSV,
        on_upload=accept,
        on_rejected=lambda: status.set_text(f"Invalid {label}"),
    )
    suffixes = ",".join("." + ext for ext in readers)
    upload.props(f'accept="{suffixes}" flat bordered').classes("w-full")
    status = ui.label(
        f"Loaded {loaded} rows" if loaded else f"Waiting for {label}"
    ).props('role="status"')


def chart(
    data: State[dict[str, float]], *, kind: Literal["bar", "line"] = "bar"
) -> None:
    if kind not in {"bar", "line"}:
        raise ValueError("Unsupported chart")
    plot = ui.echart(
        {
            "color": ["#434750"],
            "animation": False,
            "grid": {
                "left": 6,
                "right": 14,
                "bottom": 8,
                "top": 32,
                "containLabel": True,
            },
            "xAxis": {
                "type": "category",
                "data": [],
                "axisLabel": {"fontSize": 14, "margin": 14},
            },
            "yAxis": {"type": "value", "axisLabel": {"fontSize": 13}},
            "series": [
                {
                    "type": kind,
                    "data": [],
                    "barMaxWidth": 52,
                    "label": {
                        "show": True,
                        "position": "top",
                        "fontSize": 15,
                        "fontWeight": 600,
                    },
                    "labelLayout": {"hideOverlap": True},
                }
            ],
        },
        renderer="svg",
    ).classes("ok-chart w-full h-56")

    def render(points: dict[str, float]) -> None:
        if len(points) > 100 or any(
            not isinstance(k, str)
            or len(k) > 80
            or type(v) not in (int, float)
            or abs(v) > 1e100
            or not math.isfinite(v)
            for k, v in points.items()
        ):
            raise ValueError("Expected up to 100 finite points")
        plot.options["xAxis"]["data"] = list(points)
        plot.options["series"][0]["data"] = list(points.values())
        plot.update()

    data.subscribe(render)


def _sort_key(value: object) -> tuple[int, Decimal | str]:
    try:
        number = Decimal(str(value))
        if number.is_finite():
            return (0, number)
    except InvalidOperation:
        pass
    return (1, str(value).casefold())


def table(
    rows: State[Any],
    columns: list[str],
    *,
    page_size: int = 10,
    searchable: bool = False,
    sortable: bool = False,
    exports: tuple[Format, ...] = (),
    on_edit: Callable[[Mapping[str, object]], None] | None = None,
    details: bool = False,
) -> None:
    """Keep row data on the server. Use generated keys, not CSV headers, in JS."""
    check_columns(columns)
    if not 1 <= page_size <= 50:
        raise ValueError("Invalid page size or column count")
    if not set(exports) <= {"csv", "json", "xlsx"}:
        raise ValueError("Unsupported export format")
    source: Sequence[Mapping[str, object]] = []
    view: Sequence[Mapping[str, object]] = []
    reverse = False

    def refresh() -> None:
        nonlocal view
        query = search.value[:128].strip().casefold() if search and search.value else ""
        key = sort.value if sort else None
        view = source
        if query:
            view = [
                r
                for r in source
                if any(
                    r.get(k) is not None and query in str(r[k]).casefold()
                    for k in columns
                )
            ]
        if key in columns:
            valid = [r for r in view if r.get(key) is not None]
            missing = [r for r in view if r.get(key) is None]
            view = (
                sorted(valid, key=lambda r: _sort_key(r[key]), reverse=reverse)
                + missing
            )
        render(0)

    def toggle() -> None:
        nonlocal reverse
        reverse = not reverse
        direction.set_text(
            t("Descending", "По убыванию")
            if reverse
            else t("Ascending", "По возрастанию")
        )
        refresh()

    search = None
    sort = None
    if searchable or sortable:
        with ui.row().classes("items-center w-full"):
            if searchable:
                search = (
                    ui.input(t("Search", "Поиск"), on_change=lambda: refresh())
                    .props("outlined dense maxlength=128 debounce=180")
                    .classes("grow min-w-0")
                )
            if sortable:
                sort = (
                    ui.select(
                        columns,
                        label=t("Sort by", "Сортировка"),
                        on_change=lambda: refresh(),
                    )
                    .props("outlined dense clearable")
                    .classes("nk-sort")
                )
                direction = ui.button(
                    t("Ascending", "По возрастанию"), on_click=toggle
                ).props("flat no-caps")
    fields = [
        {"name": f"c{i}", "field": f"c{i}", "label": name, "align": "left"}
        for i, name in enumerate(columns)
    ]
    if on_edit is not None:
        fields.append({"name": "actions", "field": "id", "label": "", "align": "right"})
    grid = (
        ui.table(rows=[], columns=fields, row_key="id")
        .classes("w-full")
        .props(
            t("flat bordered dense", 'flat bordered dense no-data-label="Нет данных"')
        )
    )
    offset = 0
    generation = 0
    displayed: dict[str, Mapping[str, object]] = {}
    if on_edit is not None:
        grid.add_slot(
            "body-cell-actions",
            f"""
            <q-td :props="props">
              <q-btn flat dense no-caps label="{t("Details", "Подробнее") if details else t("Edit")}" @click="$parent.$emit('edit', props.row.id)" />
            </q-td>
        """,
        )

        def edit(event: events.GenericEventArguments) -> None:
            if (
                isinstance(event.args, str)
                and event.args in displayed
                and on_edit is not None
            ):
                on_edit(dict(displayed[event.args]))

        grid.on("edit", edit)

    def render(start: int) -> None:
        nonlocal offset, generation
        data = view
        offset = max(0, min(start, max(0, (len(data) - 1) // page_size * page_size)))
        generation += 1
        displayed.clear()
        displayed.update(
            (f"{generation}:{i}", row)
            for i, row in enumerate(data[offset : offset + page_size])
        )
        grid.rows = [
            {
                "id": key,
                **{
                    f"c{j}": str(row[k])[:256] if row.get(k) is not None else ""
                    for j, k in enumerate(columns)
                },
            }
            for key, row in displayed.items()
        ]
        grid.update()
        previous.set_enabled(offset > 0)
        following.set_enabled(offset + page_size < len(data))
        summary.set_text(
            f"{offset + 1 if data else 0}–{min(offset + page_size, len(data))} {t('of', 'из')} {len(data)}"
        )

    with ui.row().classes("items-center"):
        previous = ui.button(
            t("Previous", "Назад"), on_click=lambda: render(offset - page_size)
        ).props("flat no-caps")
        summary = ui.label().props('role="status"')
        following = ui.button(
            t("Next", "Далее"), on_click=lambda: render(offset + page_size)
        ).props("flat no-caps")

    exporting = False

    def download(fmt: Format) -> Callable:
        async def send() -> None:
            nonlocal exporting
            if exporting:
                return
            exporting = True
            try:
                content = await asyncio.to_thread(
                    export_data, view, fmt, columns=columns
                )
                ui.download.content(
                    content,
                    f"table.{fmt}",
                    {
                        "csv": "text/csv",
                        "json": "application/json",
                        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    }[fmt],
                )
            except ImportError:
                ui.notify("Install the xlsx extra", type="negative")
            except Exception:
                ui.notify("Export failed. Check data and size limits.", type="negative")
            finally:
                exporting = False

        return send

    if exports:
        with ui.row():
            for fmt in exports:
                ui.button(
                    f"{t('Export', 'Экспорт')} {fmt.upper()}", on_click=download(fmt)
                ).props("outline no-caps")

    def replace(value: Any) -> None:
        nonlocal source
        if searchable or sortable or exports or not isinstance(value, (list, tuple)):
            source = records(value)
        else:
            source = value
        refresh()

    rows.subscribe(replace)
