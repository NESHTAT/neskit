import neskit as nk

app = nk.App("Dispatch · Sample data")


@app.page("/")
def home() -> None:
    nk.title("Delivery queue")
    rows = nk.State(
        [
            {"Route": "North", "Day": "Mon", "Minutes": 21},
            {"Route": "West", "Day": "Tue", "Minutes": 38},
            {"Route": "North", "Day": "Wed", "Minutes": 16},
            {"Route": "East", "Day": "Thu", "Minutes": 25},
        ]
    )
    nk.table(
        rows,
        ["Route", "Day", "Minutes"],
        page_size=3,
        searchable=True,
        sortable=True,
        exports=("csv", "json"),
    )


if __name__ == "__main__":
    app.run()
