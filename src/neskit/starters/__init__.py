"""Single-file applications shared by the CLI, gallery and documentation."""

from pathlib import Path

CATALOG = {
    "counter": "Increment a live counter and reset it to zero",
    "dashboard": "Regional sales, a chart and a linked total",
    "table": "Search, sort and export a delivery queue",
    "form": "Validate a workshop booking before submission",
    "layout": "A responsive grid, cards, tabs and a dialog",
    "chat": "Stream local replies with session history",
    "estimate": "Plan a team budget with a slider, select and switch",
    "checklist": "Track progress with checkboxes, notes and reset",
    "crm": "Manage contacts and deals in a local SQLite database",
    "finance": "Analyze income and expenses by date and category with CSV or JSON",
}


def source(name: str) -> str:
    if name not in CATALOG:
        raise ValueError("Unknown template")
    return Path(__file__).with_name(f"{name}.py").read_text(encoding="utf-8")
