import neskit as nk

app = nk.App(
    "Evening studio", theme=nk.Theme(mode="dark", primary="#5546b4", radius=12, gap=16)
)


@app.page("/")
def home():
    nk.title("Reading list")
    pages = nk.State(0)
    nk.metric("Pages", pages)
    nk.button("Add ten", lambda: pages.update(lambda n: n + 10))


app.run()
