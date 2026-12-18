import neskit as nk

app = nk.App("Errors")


def fail():
    raise ValueError("private-key")


class Broken:
    async def stream(self, prompt, history):
        yield prompt
        fail()


@app.page("/")
def home():
    nk.button("Fail", fail)
    nk.chat(Broken())
    nk.task("Fail work", lambda progress: fail())


@app.page("/next")
def next_page():
    nk.title("Next page")


app.run()
