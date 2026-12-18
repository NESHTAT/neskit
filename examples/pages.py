import neskit as nk

app = nk.App("Neskit × НЕШТАТ  /  Pages")


@app.page("/")
def home():
    nk.title("Workspace")
    nk.text("Open the activity page to see the weekly trend.")


@app.page("/activity")
def activity():
    nk.title("Weekly activity")
    nk.chart(
        nk.State({"Mon": 4.0, "Tue": 8.0, "Wed": 6.0, "Thu": 11.0, "Fri": 9.0}),
        kind="line",
    )


app.run()
