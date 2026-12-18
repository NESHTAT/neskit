import neskit as nk

app = nk.App("Neskit × НЕШТАТ  /  02")


@app.page("/")
def home():
    nk.title("Sales dashboard")
    nk.sales({"East": [3, 6, 9], "West": [5, 2, 1]}, ["Jan", "Feb", "Mar"])


app.run()
