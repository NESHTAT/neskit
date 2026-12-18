import neskit as nk

app = nk.App("Neskit × НЕШТАТ  /  01")


@app.page("/")
def home():
    count = nk.State(0)
    nk.title("Interactive counter")
    nk.metric("Count", count)
    nk.button("Increment", lambda: count.update(lambda n: n + 1))


app.run()
