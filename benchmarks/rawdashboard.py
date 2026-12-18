import os

from nicegui import ui


@ui.page("/")
def home():
    ui.label("Sales dashboard")
    data = {"East": [3, 6, 9], "West": [5, 2, 1]}

    def change(e):
        values = data[e.value]
        total.set_text(f"Units sold: {sum(values)}")
        chart.options["series"][0]["data"] = values
        chart.update()

    ui.toggle(list(data), value="East", on_change=change).props("no-caps")
    total = ui.label(f"Units sold: {sum(data['East'])}")
    chart = ui.echart(
        {
            "xAxis": {"type": "category", "data": ["Jan", "Feb", "Mar"]},
            "yAxis": {},
            "series": [{"type": "bar", "data": data["East"]}],
        },
        renderer="svg",
    )


ui.run(
    host="127.0.0.1",
    port=int(os.getenv("NESKIT_PORT", "8080")),
    show=False,
    reload=False,
)
