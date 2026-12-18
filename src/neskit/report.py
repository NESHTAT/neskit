"""Shared report configuration and exact totals, independent of the UI."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .formats import DataIssue, Records, check_columns


@dataclass(frozen=True)
class Report:
    category: str = ""
    day: str = ""
    amount: str = ""
    flow: str = ""
    sample: bool = False

    def __post_init__(self) -> None:
        fields = (self.category, self.day, self.amount, self.flow)
        if (
            not all(isinstance(name, str) for name in fields)
            or type(self.sample) is not bool
        ):
            raise ValueError("Invalid report settings")
        if self.flow and not self.amount:
            raise ValueError("Choose an amount column for cash flow")
        if self.sample and fields != ("Category", "Date", "USD", "Flow"):
            raise ValueError("The sample requires Category, Date, USD and Flow")

    def check(self, columns: list[str]) -> None:
        names = [
            name for name in (self.category, self.day, self.amount, self.flow) if name
        ]
        if names:
            check_columns(names)
        if not set(names) <= set(columns):
            raise ValueError("Choose report fields from the table columns")
        if self.sample and not set(columns) <= {
            "Category",
            "Date",
            "USD",
            "Flow",
            "Note",
        }:
            raise ValueError("Use the sample ledger columns or disable sample data")

    def validate(self, rows: Records) -> None:
        categories = set()
        for i, row in enumerate(rows, 1):
            if self.day:
                token = str(row[self.day])
                try:
                    if date.fromisoformat(token).isoformat() != token:
                        raise ValueError
                except ValueError:
                    raise DataIssue(f"Row {i}, {self.day}: use YYYY-MM-DD") from None
            if self.category:
                raw = row[self.category]
                key = "" if raw is None else str(raw).strip()
                if not key or not key.isprintable() or len(key) > 80:
                    raise DataIssue(
                        f"Row {i}, {self.category}: expected a category of 1–80 characters"
                    )
                row[self.category] = key
                categories.add(key)
                if len(categories) > 500:
                    raise DataIssue("Use at most 500 filter categories")
            if self.flow:
                if row[self.flow] not in ("Income", "Expense"):
                    raise DataIssue(f"Row {i}, {self.flow}: expected Income or Expense")
                amount = Decimal(str(row[self.amount]))
                if amount < 0 or amount * 100 != int(amount * 100):
                    raise DataIssue(
                        f"Row {i}, {self.amount}: use nonnegative USD with at most two decimals"
                    )
                row[self.amount] = f"{amount:.2f}"

    def metrics(self, rows: Records) -> dict[str, str]:
        values = {"Rows": str(len(rows))}
        if self.flow:
            cents = {"Income": 0, "Expense": 0}
            for row in rows:
                cents[str(row[self.flow])] += int(Decimal(str(row[self.amount])) * 100)
            cents["Net"] = cents["Income"] - cents["Expense"]
            for label, n in cents.items():
                values[label] = money(n) if rows else "—"
        elif self.amount:
            total = sum((Decimal(str(row[self.amount])) for row in rows), Decimal(0))
            values[f"Sum · {self.amount}"] = f"{total:,f}" if rows else "—"
        return values


def money(cents: int) -> str:
    return f"{'-' if cents < 0 else ''}${abs(cents) // 100:,}.{abs(cents) % 100:02d}"
