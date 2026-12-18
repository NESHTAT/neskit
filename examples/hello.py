import neskit as nk

app = nk.App("Neskit × НЕШТАТ")


@app.page("/")
def home():
    nk.title("Hello, Neskit")
    nk.text("From Python to product.")


app.run()
