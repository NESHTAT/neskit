"""Shared business rules, no UI dependencies."""

import asyncio
from collections import defaultdict
from collections.abc import Callable
from statistics import median

REGIONS = ["All", "North", "South"]
REDUCERS: dict[str, Callable[[list[int]], float]] = {
    "Sum": sum,
    "Median": median,
    "Maximum": max,
}
FIELDS = ["region", "day", "minutes"]
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def validate(records):
    if not records or len(records) > 5000:
        raise ValueError("Invalid row count")
    for row in records:
        if (
            set(row) != set(FIELDS)
            or row["region"] not in REGIONS[1:]
            or row["day"] not in DAYS
            or not row["minutes"]
            or not row["minutes"].isdecimal()
            or not 0 <= int(row["minutes"]) <= 1440
        ):
            raise ValueError("Invalid delivery")
    return records


def select(records, region):
    return [r for r in records if region == "All" or r["region"] == region]


def aggregate(records, method):
    groups = defaultdict(list)
    for row in records:
        groups[row["day"]].append(int(row["minutes"]))
    return {day: REDUCERS[method](groups[day]) for day in DAYS if day in groups}


async def summarize(points, progress):
    if not points:
        return "No deliveries"
    for step in range(1, 11):
        await asyncio.sleep(0.1)  # Simulated I/O; no model or external requests.
        progress(step / 10)
    peak = max(points, key=points.get)
    return f"Peak: {peak} · {points[peak]:g} min"
