import neskit as nk

app = nk.App("Sales · Sample data")


@app.page("/")
def home() -> None:
    nk.title("Quarterly sales")
    nk.sales({"East": [12, 19, 16], "West": [24, 16, 29]}, ["Jan", "Feb", "Mar"])


if __name__ == "__main__":
    app.run()
