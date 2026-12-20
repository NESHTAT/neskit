"""Small local collections. Each operation owns one SQLite connection."""

import asyncio
import json
import sqlite3
from collections.abc import Callable, Mapping
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TypeVar
from uuid import uuid4

from .formats import Cell, records

T = TypeVar("T")
PARENT = "__neskit_parent"
PRODUCT = "__neskit_product"
MOVEMENT = "__neskit_movement"
CREATE_RECORDS = """CREATE TABLE IF NOT EXISTS neskit_records (
    seq INTEGER PRIMARY KEY, bucket TEXT NOT NULL, id TEXT UNIQUE NOT NULL,
    revision INTEGER NOT NULL, payload TEXT NOT NULL)"""


class Conflict(Exception):
    """The record was changed or removed since the caller read it."""


class InUse(Exception):
    """A linked record still references this row."""


@dataclass(frozen=True)
class Record:
    id: str
    revision: int
    data: dict[str, Cell]


@dataclass(frozen=True)
class Sale:
    bucket: str
    customers: str
    data: dict[str, Cell]


def stock_change(item: Record, field: str, delta: int) -> tuple[Record, Record]:
    balance = item.data[field]
    if (
        type(balance) is not int
        or type(delta) is not int
        or not 0 < abs(delta) < 10**14
    ):
        raise ValueError("Enter a positive whole quantity.")
    after = balance + delta
    if after < 0:
        raise ValueError("Not enough stock.")
    if after >= 10**14:
        raise ValueError("Balance exceeds 14 digits.")
    updated = Record(item.id, item.revision + 1, {**item.data, field: after})
    movement = Record(
        uuid4().hex,
        1,
        {
            PARENT: item.id,
            "delta": delta,
            "balance": after,
            "utc": datetime.now(UTC).isoformat(timespec="seconds"),
        },
    )
    return updated, movement


class Collection:
    def __init__(self, path: str | Path, name: str):
        if not name.strip() or len(name) > 64 or str(path) in ("", ":memory:"):
            raise ValueError(
                "Provide a database file and a collection name (1–64 characters)"
            )
        self.path = Path(path).resolve()
        self.name = name

    def _run(self, operation: Callable[[sqlite3.Connection], T]) -> T:
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            db.execute(CREATE_RECORDS)
            return operation(db)

    async def latest(
        self, limit: int = 100, *, parent_id: str | None = None
    ) -> list[Record]:
        if type(limit) is not int or not 1 <= limit <= 500:
            raise ValueError("Expected 1–500 records")

        def query(db: sqlite3.Connection) -> list[Record]:
            sql = "SELECT id, revision, payload FROM neskit_records WHERE bucket=?"
            args: list[str | int] = [self.name]
            if parent_id:
                sql += f" AND json_extract(payload,'$.{PARENT}')=?"
                args.append(parent_id)
            rows = db.execute(sql + " ORDER BY seq DESC LIMIT ?", (*args, limit))
            return [
                Record(key, version, json.loads(data)) for key, version, data in rows
            ]

        return await asyncio.to_thread(self._run, query)

    async def by_ids(self, ids: set[str]) -> list[Record]:
        if not ids:
            return []
        if len(ids) > 500:
            raise ValueError("Expected at most 500 IDs")

        def query(db: sqlite3.Connection) -> list[Record]:
            params = ",".join("?" for _ in ids)
            rows = db.execute(
                f"SELECT id, revision, payload FROM neskit_records WHERE bucket=? AND id IN ({params})",
                (self.name, *ids),
            )
            return [
                Record(key, version, json.loads(data)) for key, version, data in rows
            ]

        return await asyncio.to_thread(self._run, query)

    async def _append_batch(self, rows: list[dict[str, Cell]]) -> None:
        """Insert a validated standalone table import in one transaction."""
        batch = records(rows)
        if not 1 <= len(batch) <= 500 or self.name.startswith("ref:"):
            raise ValueError("Invalid import batch")

        def write(db: sqlite3.Connection) -> None:
            db.execute("BEGIN IMMEDIATE")
            db.executemany(
                "INSERT INTO neskit_records(bucket,id,revision,payload) VALUES(?,?,1,?)",
                (
                    (self.name, uuid4().hex, json.dumps(row, ensure_ascii=False))
                    for row in batch
                ),
            )

        await asyncio.to_thread(self._run, write)

    async def save(
        self,
        data: Mapping[str, Cell],
        *,
        previous: Record | None = None,
        parent_bucket: str | None = None,
        preserve: str = "",
    ) -> Record:
        """Insert or replace a row, checking the previous revision atomically."""
        snapshot = records([data])[0]

        def write(db: sqlite3.Connection) -> Record:
            if parent_bucket or (previous and preserve):
                db.execute("BEGIN IMMEDIATE")
            if previous and preserve:
                row = db.execute(
                    "SELECT payload FROM neskit_records WHERE bucket=? AND id=? AND revision=?",
                    (self.name, previous.id, previous.revision),
                ).fetchone()
                if not row:
                    raise Conflict
                snapshot[preserve] = json.loads(row[0])[preserve]
            payload = json.dumps(snapshot, ensure_ascii=False)
            if parent_bucket:
                if not db.execute(
                    "SELECT 1 FROM neskit_records WHERE bucket=? AND id=?",
                    (parent_bucket, snapshot.get(PARENT)),
                ).fetchone():
                    raise Conflict
            if previous is None:
                key = uuid4().hex
                db.execute(
                    "INSERT INTO neskit_records(bucket,id,revision,payload) VALUES(?,?,1,?)",
                    (self.name, key, payload),
                )
                return Record(key, 1, snapshot)
            changed = db.execute(
                "UPDATE neskit_records SET payload=?,revision=revision+1 WHERE bucket=? AND id=? AND revision=?",
                (payload, self.name, previous.id, previous.revision),
            )
            if not changed.rowcount:
                raise Conflict
            return Record(previous.id, previous.revision + 1, snapshot)

        return await asyncio.to_thread(self._run, write)

    async def move_stock(
        self,
        previous: Record,
        field: str,
        delta: int,
        journal: str,
        *,
        sale: Sale | None = None,
    ) -> None:
        def move(db: sqlite3.Connection) -> None:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT payload FROM neskit_records WHERE bucket=? AND id=? AND revision=?",
                (self.name, previous.id, previous.revision),
            ).fetchone()
            if not row:
                raise Conflict
            current = Record(previous.id, previous.revision, json.loads(row[0]))
            updated, movement = stock_change(current, field, delta)
            db.execute(
                "UPDATE neskit_records SET payload=?,revision=? WHERE id=?",
                (
                    json.dumps(updated.data, ensure_ascii=False),
                    updated.revision,
                    current.id,
                ),
            )
            db.execute(
                "INSERT INTO neskit_records(bucket,id,revision,payload) VALUES(?,?,1,?)",
                (journal, movement.id, json.dumps(movement.data)),
            )
            if sale:
                if not db.execute(
                    "SELECT 1 FROM neskit_records WHERE bucket=? AND id=?",
                    (sale.customers, sale.data[PARENT]),
                ).fetchone():
                    raise Conflict
                payload = {**sale.data, PRODUCT: current.id, MOVEMENT: movement.id}
                db.execute(
                    "INSERT INTO neskit_records(bucket,id,revision,payload) VALUES(?,?,1,?)",
                    (sale.bucket, uuid4().hex, json.dumps(payload, ensure_ascii=False)),
                )

        await asyncio.to_thread(self._run, move)

    async def delete(self, previous: Record) -> None:
        def remove(db: sqlite3.Connection) -> None:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                f"SELECT 1 FROM neskit_records WHERE bucket GLOB 'ref:*' AND json_extract(payload,'$.{PARENT}')=? LIMIT 1",
                (previous.id,),
            ).fetchone():
                raise InUse
            changed = db.execute(
                "DELETE FROM neskit_records WHERE bucket=? AND id=? AND revision=?",
                (self.name, previous.id, previous.revision),
            )
            if not changed.rowcount:
                raise Conflict

        await asyncio.to_thread(self._run, remove)
