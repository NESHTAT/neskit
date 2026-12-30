import neskit as nk

app = nk.App("My application")


@app.page("/")
def home() -> None:
    count = nk.State(0)
    nk.title("Hello, Neskit")
    nk.metric("Count", count)
    nk.button("Increment", lambda: count.update(lambda n: n + 1))
    nk.button("Reset", count.reset)


if __name__ == "__main__":
    app.run()
