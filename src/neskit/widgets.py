from nicegui import ui

from .core import State, metric


def sales(series: dict[str, list[int]], labels: list[str]) -> None:
    if (
        not series
        or not 1 <= len(labels) <= 100
        or any(
            len(values) != len(labels) or not all(type(n) is int for n in values)
            for values in series.values()
        )
    ):
        raise ValueError(
            "Provide 1–100 categories and a matching integer series per group"
        )
    first = next(iter(series))
    total = State(sum(series[first]))

    def choose(e):
        if e.value in series:
            values = series[e.value]
            chart.options["series"][0]["data"] = values
            chart.update()
            total.set(sum(values))

    ui.toggle(list(series), value=first, on_change=choose).props("no-caps unelevated")
    metric("Units sold", total)
    chart = ui.echart(
        {
            "color": ["#434750"],
            "grid": {"left": 42, "right": 12, "bottom": 32, "top": 28},
            "xAxis": {"type": "category", "data": labels},
            "yAxis": {
                "type": "value",
                "splitLine": {"lineStyle": {"color": "#edf0f3"}},
            },
            "series": [
                {
                    "type": "bar",
                    "data": series[first],
                    "barMaxWidth": 52,
                    "itemStyle": {"borderRadius": [6, 6, 0, 0]},
                    "label": {"show": True, "position": "top"},
                }
            ],
        },
        renderer="svg",
    ).classes("w-full h-64")
