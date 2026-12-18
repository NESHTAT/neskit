"""Portable Builder snapshots. Only typed data crosses the restore boundary."""

import hashlib
import json
import os
import re
import sqlite3
import zlib
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

from . import analytics, cart
from .builder import python_source, restore
from .records_table import RecordsTable, parse
from .revisions import History, _read
from .storage import CREATE_RECORDS, MOVEMENT, PARENT, PRODUCT

MAGIC = b"neskit-backup/1\n"
LIMIT = 512_000
RAW_LIMIT = 8_000_000
MAX_ROWS = 20_000
MAX_VERSIONS = 256


def _validate(data: dict[str, Any]) -> str:
    if not isinstance(data, dict) or set(data) != {"port", "history", "rows"}:
        raise ValueError("Invalid backup fields.")
    port, versions, rows = data["port"], data["history"], data["rows"]
    if type(port) is not int or (port != 0 and not 1024 <= port <= 65535):
        raise ValueError("Invalid port.")
    if not isinstance(versions, list) or not 1 <= len(versions) <= MAX_VERSIONS:
        raise ValueError("Expected 1–256 revisions.")
    schemas = {}
    parents = {}
    balances = {}
    journals = set()
    sales = {}
    carts = {}
    returns = []
    movements: dict[str, tuple[str, str, int]] = {}
    for version in versions:
        if not isinstance(version, (tuple, list)):
            raise ValueError("Invalid revision.")
        raw, stamp = version
        if (
            not isinstance(raw, str)
            or type(stamp) is not int
            or not 0 <= stamp <= 4102444800
        ):
            raise ValueError("Invalid revision.")
        draft = restore(raw)
        links = draft.links()
        for page in draft.screens():
            for block in page.blocks:
                if block.kind == "sqlite":
                    table = RecordsTable(
                        block.uid,
                        block.value,
                        parent=block.parent_spec(links),
                        stock=block.stock,
                        catalog=block.catalog_spec(links),
                        price=block.price,
                        cost=block.cost,
                    )
                    if table.price:
                        carts[table.bucket] = bool(table.cost)
                    if table.cost:
                        ledger = table.expense_table()
                        schemas[ledger.bucket] = ledger.schema
                    if table.catalog:
                        sales[table.bucket] = (table.catalog.journal, table.quantity)
                    if table.stock:
                        balances[table.bucket] = table.stock
                        journals.add(table.journal)
                        parents[table.journal] = table.bucket
                        schemas[table.journal] = {
                            "delta": "integer",
                            "balance": "integer",
                            "utc": "text",
                        }
                    if table.parent:
                        parents[table.bucket] = table.parent.bucket
                    schemas[table.bucket] = table.schema
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise ValueError("Backup exceeds 20,000 records.")
    ids = {}
    references = []
    expected = {}
    totals: dict[str, int] = {}
    last = 0
    for row in rows:
        if not isinstance(row, (tuple, list)):
            raise ValueError("Invalid record.")
        seq, bucket, key, revision, payload = row
        if (
            type(seq) is not int
            or not last < seq < 2**63 - 1
            or type(revision) is not int
            or not 1 <= revision < 2**63 - 1
            or not isinstance(bucket, str)
            or not isinstance(key, str)
            or not re.fullmatch("[0-9a-f]{32}", key)
            or key in ids
            or bucket not in schemas
            or not isinstance(payload, str)
        ):
            raise ValueError("Invalid record or missing table history.")
        last = seq
        ids[key] = bucket
        values = json.loads(payload)
        if bucket in parents and isinstance(values, dict):
            ref = values.pop(PARENT, None)
            if not isinstance(ref, str):
                raise ValueError("Missing linked record.")
            references.append((ref, parents[bucket]))
        if bucket in carts and isinstance(values, dict):
            journal, quantity = sales[bucket]
            lines = cart.decode(values.pop(cart.LINES, None), revision)
            if (lines[0].cost is not None) != carts[bucket]:
                raise ValueError("Invalid unit cost.")
            if sum(item.units for item in lines) != values.get(quantity):
                raise ValueError("Invalid order quantity.")
            for item in lines:
                if movements.pop(item.movement, None) != (
                    journal,
                    item.product,
                    -item.units,
                ):
                    raise ValueError("Invalid order movement.")
                for _, qty, mid in item.returns:
                    if mid in ids:
                        raise ValueError("Return predates order.")
                    returns.append((mid, journal, item.product, qty))
        elif bucket in sales and isinstance(values, dict):
            journal, quantity = sales[bucket]
            pid = values.pop(PRODUCT, None)
            mid = values.pop(MOVEMENT, None)
            units = values.get(quantity)
            if (
                revision != 1
                or not isinstance(mid, str)
                or not isinstance(pid, str)
                or type(units) is not int
                or units <= 0
                or movements.pop(mid, None) != (journal, pid, -units)
            ):
                raise ValueError("Invalid order movement.")
        if not isinstance(values, dict) or values.keys() != schemas[bucket].keys():
            raise ValueError("Record fields do not match table.")
        if bucket.startswith("exp:"):
            analytics.expense_cents(values["Amount"])
        for name, kind in schemas[bucket].items():
            value = values[name]
            parsed = parse(kind, str(value) if type(value) is int else value)
            if type(parsed) is not type(value) or parsed != value:
                raise ValueError("Invalid record value.")
        if bucket in balances:
            expected[key] = values[balances[bucket]]
        if bucket in journals:
            delta = values["delta"]
            total = totals.get(ref, 0) + delta
            if (
                revision != 1
                or ref not in expected
                or not delta
                or total < 0
                or total != values["balance"]
                or not values["utc"].endswith("+00:00")
                or datetime.fromisoformat(values["utc"]).isoformat(timespec="seconds")
                != values["utc"]
            ):
                raise ValueError("Invalid stock movement.")
            totals[ref] = total
            movements[key] = (bucket, ref, delta)
    for reversal, journal, pid, units in returns:
        if movements.pop(reversal, None) != (journal, pid, units):
            raise ValueError("Invalid return movement.")
    if any(totals.get(key, 0) != value for key, value in expected.items()):
        raise ValueError("Stock balance does not match history.")
    if any(ids.get(ref) != expected for ref, expected in references):
        raise ValueError("Invalid linked record.")
    return python_source(draft)


def snapshot(folder: Path, port: int) -> bytes:
    history = History(folder)
    if history.pending.exists() or history.pending.is_symlink():
        raise ValueError("Reopen in Builder to finish the pending save first.")
    numbers = sorted(history.versions())
    if (
        not numbers
        or len(numbers) > MAX_VERSIONS
        or numbers != list(range(1, len(numbers) + 1))
    ):
        raise ValueError("Expected a complete history of 1–256 revisions.")
    versions = [
        (history.get(n).raw, int(history._file(n).stat().st_mtime)) for n in numbers
    ]
    if versions[-1][0] != _read(history.design):
        raise ValueError("Design changed. Reopen in Builder first.")
    path = folder / "app.sqlite3"
    rows: list[tuple[int, str, str, int, str]] = []
    if any(
        (folder / f"app.sqlite3{suffix}").is_symlink()
        for suffix in ("", "-wal", "-shm", "-journal")
    ):
        raise ValueError("Cannot back up linked database files.")
    if path.exists():
        if not path.is_file():
            raise ValueError("Expected a regular database file.")
        with closing(
            sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=3)
        ) as db:
            db.execute("BEGIN")
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Database integrity check failed.")
            size = 0
            for row in db.execute(
                "SELECT seq,bucket,id,revision,payload FROM neskit_records ORDER BY seq"
            ):
                size += len(row[-1]) + 100
                if len(rows) >= MAX_ROWS or size > RAW_LIMIT:
                    raise ValueError("Too many records for a portable backup.")
                rows.append(row)
    data = {"port": port, "history": versions, "rows": rows}
    if _validate(data) != _read(history.script, 262144):
        raise ValueError(
            "Manual Python edits detected. Copy the project folder instead."
        )
    if versions[-1][0] != _read(history.design) or history.pending.exists():
        raise ValueError("Design changed during backup. Try again.")
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    packed = MAGIC + hashlib.sha256(raw).digest() + zlib.compress(raw)
    if len(raw) > RAW_LIMIT or len(packed) > LIMIT:
        raise ValueError("Backup too large. Copy the stopped project folder instead.")
    return packed


def unpack(blob: bytes) -> tuple[dict[str, Any], str]:
    try:
        if len(blob) > LIMIT or not blob.startswith(MAGIC):
            raise ValueError
        offset = len(MAGIC) + 32
        stream = zlib.decompressobj()
        raw = stream.decompress(blob[offset:], RAW_LIMIT + 1)
        if (
            not stream.eof
            or stream.unused_data
            or len(raw) > RAW_LIMIT
            or hashlib.sha256(raw).digest() != blob[len(MAGIC) : offset]
        ):
            raise ValueError
        data = json.loads(raw.decode())
        return data, _validate(data)
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        RecursionError,
        OverflowError,
        zlib.error,
    ) as exc:
        raise ValueError("Invalid, damaged or incompatible Neskit backup.") from exc


def materialize(folder: Path, blob: bytes) -> int:
    """Write into a private, empty staging directory, never an existing project."""
    data, script = unpack(blob)
    history = History(folder)
    history.folder.mkdir()
    for n, (raw, stamp) in enumerate(data["history"], 1):
        path = history._file(n)
        path.write_bytes(raw.encode())
        os.utime(path, (stamp, stamp))
    history.design.write_bytes(data["history"][-1][0].encode())
    history.script.write_bytes(script.encode())
    if data["rows"]:
        with closing(sqlite3.connect(folder / "app.sqlite3")) as db, db:
            db.execute(CREATE_RECORDS)
            db.executemany(
                "INSERT INTO neskit_records(seq,bucket,id,revision,payload) VALUES(?,?,?,?,?)",
                data["rows"],
            )
    return data["port"]
