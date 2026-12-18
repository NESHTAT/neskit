"""Bounded interchange between Python tables, JSON and spreadsheet formats."""

import csv
import io
import json
import math
import re
import zipfile
from collections.abc import Mapping, Sequence
from datetime import date, time
from decimal import Decimal
from typing import Any, Literal

Cell = str | int | float | bool | None
Records = list[dict[str, Cell]]
Format = Literal["csv", "json", "xlsx"]
MAX_INPUT = 512_000
MAX_ROWS = 5000
MAX_COLUMNS = 32
MAX_EXPORT = 1_000_000
MAX_TEXT = 2_000_000


class DataIssue(ValueError):
    """A bounded validation message suitable for an upload status label."""


def check_columns(names: Sequence[str]) -> None:
    if isinstance(names, str):
        raise ValueError("Supply column names as a sequence")
    if (
        not 1 <= len(names) <= MAX_COLUMNS
        or any(
            not isinstance(k, str) or not k.strip() or len(k) > 64 or "\0" in k
            for k in names
        )
        or len(set(names)) != len(names)
    ):
        raise ValueError("Expected 1–32 unique text columns")
    for name in names:
        name.encode("utf-8")


def _cell(value: Any) -> Cell:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        if abs(value) > 10**100:
            raise ValueError("Integer out of range")
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Expected finite values")
        return value
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, Decimal) and value.is_finite():
        value = str(value)
    if isinstance(value, str) and len(value) <= 256 and "\0" not in value:
        value.encode("utf-8")
        return value
    raise ValueError("Expected scalar cells; text limit 256 characters")


def _size(rows: int, cols: int) -> None:
    if rows > MAX_ROWS or cols > MAX_COLUMNS:
        raise ValueError("Table exceeds 5,000 rows or 32 columns")


def _append(result: Records, row: dict[str, Cell], remaining: int) -> int:
    remaining -= sum(len(v.encode()) for v in row.values() if isinstance(v, str))
    if remaining < 0:
        raise ValueError("Table text exceeds 2 MB")
    result.append(row)
    return remaining


def records(source: Any) -> Records:
    """Make a bounded snapshot. Never convert an oversized frame to Python rows."""
    module = type(source).__module__.split(".")[0]
    if module == "pandas":
        import pandas as pd

        if not isinstance(source, pd.DataFrame):
            raise TypeError("Expected a Pandas DataFrame")
        _size(*source.shape)
        check_columns(list(source.columns))
        source = (
            source.astype(object).where(source.notna(), None).to_dict(orient="records")
        )
    elif module == "polars":
        import polars as pl

        if not isinstance(source, pl.DataFrame):
            raise TypeError("Expected a Polars DataFrame")
        _size(*source.shape)
        check_columns(source.columns)
        source = source.to_dicts()
    if isinstance(source, Mapping):
        check_columns(list(source))
        if not all(isinstance(v, (list, tuple)) for v in source.values()):
            raise ValueError("Supply a mapping of column names to lists")
        lengths = {len(v) for v in source.values()}
        if len(lengths) != 1:
            raise ValueError("Columns must have equal length")
        _size(lengths.pop(), len(source))
        source = [
            dict(zip(source, row, strict=True))
            for row in zip(*source.values(), strict=True)
        ]
    if not isinstance(source, (list, tuple)):
        raise TypeError("Expected rows, column lists or a DataFrame")
    _size(len(source), 0)
    result: Records = []
    remaining = MAX_TEXT
    keys: set[str] = set()
    for row in source:
        if not isinstance(row, Mapping):
            raise ValueError("Expected a row object")
        if not keys:
            check_columns(list(row))
            keys = set(row)
        if keys != row.keys():
            raise ValueError("Inconsistent row keys")
        remaining = _append(result, {k: _cell(v) for k, v in row.items()}, remaining)
    return result


def decode_json(data: bytes) -> Any:
    if len(data) > MAX_INPUT:
        raise ValueError("JSON too large")

    row_number = 0

    def unique(pairs: list[tuple[str, Any]]) -> dict:
        nonlocal row_number
        row_number += 1
        row = dict(pairs)
        if len(row) != len(pairs):
            seen: set[str] = set()
            for name, _ in pairs:
                if name in seen:
                    raise DataIssue(
                        f"Row {row_number}: duplicate JSON field {name[:64]!r}"
                    )
                seen.add(name)
        return row

    try:
        return json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique)
    except (RecursionError, TypeError) as exc:
        raise ValueError("Expected flat tabular JSON") from exc


def read_json(data: bytes) -> Records:
    try:
        return records(decode_json(data))
    except TypeError as exc:
        raise ValueError("Expected flat tabular JSON") from exc


def _excel() -> Any:
    try:
        import defusedxml  # noqa: F401
        import openpyxl
    except ImportError as exc:
        raise ImportError("Install neskit[xlsx] to use spreadsheets") from exc
    return openpyxl


def read_xlsx(data: bytes) -> Records:
    """First and only sheet, no formulas, external links or active content."""
    if not 0 < len(data) <= MAX_INPUT:
        raise ValueError("Invalid XLSX size")
    excel = _excel()
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            if (
                len(members) > 100
                or sum(m.file_size for m in members) > 8_000_000
                or len(set(archive.namelist())) != len(members)
                or any(
                    m.filename.lower().endswith(".bin")
                    or "externallinks/" in m.filename.lower()
                    or m.flag_bits & 1
                    for m in members
                )
            ):
                raise ValueError("Unsupported workbook")
        book = excel.load_workbook(
            io.BytesIO(data), read_only=True, data_only=False, keep_links=False
        )
        try:
            if len(book.worksheets) != 1:
                raise ValueError("Expected a single sheet")
            sheet = book.worksheets[0]
            sheet.reset_dimensions()
            names: list[str] = []
            result: Records = []
            remaining = MAX_TEXT
            for i, row in enumerate(sheet.iter_rows()):
                _size(i, len(row))
                if any(c.data_type in ("f", "e") for c in row):
                    raise ValueError("Formula or error cell")
                if i == 0:
                    names = [c.value for c in row]
                    check_columns(names)
                else:
                    if len(row) > len(names):
                        raise ValueError("Missing header")
                    remaining = _append(
                        result,
                        {
                            k: _cell(row[j].value) if j < len(row) else None
                            for j, k in enumerate(names)
                        },
                        remaining,
                    )
            if not names:
                raise ValueError("Missing header")
            return result
        finally:
            book.close()
    except Exception as exc:
        raise ValueError("Invalid or unsupported XLSX") from exc


def _spreadsheet_text(value: Cell) -> Cell:
    # A signed fixed-point amount contains no formula operators or suffix.
    if isinstance(value, str) and re.fullmatch(r"-[0-9]+\.[0-9]{2}", value):
        return value
    if isinstance(value, str) and (
        value.startswith(("\t", "\r", "\n"))
        or value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠"))
    ):
        return "'" + value
    return value


def export_data(
    source: Any, format: Format = "csv", *, columns: Sequence[str] | None = None
) -> bytes:
    rows = records(source)
    names = list(columns) if columns is not None else list(rows[0]) if rows else []
    check_columns(names)
    if rows and not set(names) <= rows[0].keys():
        raise ValueError("Unknown export column")
    if format == "json":
        data = json.dumps(
            [{k: r[k] for k in names} for r in rows],
            ensure_ascii=False,
            allow_nan=False,
        ).encode()
    elif format == "csv":
        text = io.StringIO(newline="")
        writer = csv.writer(text, quoting=csv.QUOTE_ALL)
        writer.writerow([_spreadsheet_text(k) for k in names])
        for r in rows:
            writer.writerow([_spreadsheet_text(r[k]) for k in names])
        data = text.getvalue().encode("utf-8-sig")
    elif format == "xlsx":
        excel = _excel()
        book = excel.Workbook()
        sheet = book.active
        for i, values in enumerate(
            [names] + [[r[k] for k in names] for r in rows], start=1
        ):
            for j, value in enumerate(values, start=1):
                cell = sheet.cell(i, j, value)
                if isinstance(value, str):
                    cell.data_type = "s"
        stream = io.BytesIO()
        book.save(stream)
        book.close()
        data = stream.getvalue()
    else:
        raise ValueError("Unsupported export format")
    if len(data) > MAX_EXPORT:
        raise ValueError("Export exceeds 1 MB")
    return data
