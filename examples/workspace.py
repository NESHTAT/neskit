from typing import TypedDict

import neskit as nk


class Delivery(TypedDict):
    Route: str
    Day: str
    Minutes: int


app = nk.App(
    "Neskit × НЕШТАТ  /  Operations",
    theme=nk.Theme(primary="#334c58", gap=16, radius=14, width=1020, density="compact"),
)


@app.page("/")
def overview():
    reviewed = nk.session_state("reviewed", 0)
    with nk.sidebar("Workspace"):
        nk.title("Dispatch")
        nk.text("Local workspace · Sample data")
        nk.text(
            "Sort by Minutes to compare routes. Export a filtered view to keep all matching rows."
        )
    nk.title("Delivery review")
    with nk.grid(2):
        with nk.card("Review queue"):
            nk.metric("Reviewed", reviewed)
            nk.button("Review next", lambda: reviewed.update(lambda n: n + 1))
        with nk.card("About this workspace"):
            with nk.column():
                nk.text("Open the history page to see the same review count.")
                with nk.modal("Session details") as details:
                    nk.text(
                        "Shared across tabs in this browser. Stored in server memory."
                    )
                nk.button("Session details", details.open)
    with nk.tabs("Deliveries", "Trend") as view:
        with view.panel("Deliveries"):
            nk.text("Sample deliveries · minutes in transit")
            deliveries: nk.State[list[Delivery]] = nk.session_state(
                "deliveries",
                [
                    {"Route": "North", "Day": "Mon", "Minutes": 35},
                    {"Route": "South", "Day": "Tue", "Minutes": 8},
                    {"Route": "North", "Day": "Wed", "Minutes": 12},
                    {"Route": "West", "Day": "Thu", "Minutes": 25},
                    {"Route": "North", "Day": "Fri", "Minutes": 9},
                    {"Route": "South", "Day": "Sat", "Minutes": 15},
                ],
            )
            nk.table(
                deliveries,
                ["Route", "Day", "Minutes"],
                page_size=2,
                searchable=True,
                sortable=True,
                exports=("csv", "json"),
            )
        with view.panel("Trend"):
            points = nk.derived(
                lambda: {d["Day"]: float(d["Minutes"]) for d in deliveries.get()},
                deliveries,
            )
            nk.chart(points, kind="line")


@app.page("/history")
def history():
    reviewed = nk.session_state("reviewed", 0)
    nk.title("Review history")
    nk.metric("Reviewed", reviewed)
    with nk.row():
        nk.button("Review next", lambda: reviewed.update(lambda n: n + 1))
        nk.button("Reset", reviewed.reset)


app.run()
