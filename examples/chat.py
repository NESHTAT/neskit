import neskit as nk

app = nk.App("Neskit × НЕШТАТ  /  03")


@app.page("/")
def home():
    nk.title("Streaming chat")
    nk.text("Demo mode · Local echo, no AI requests")
    nk.chat(nk.Demo())


app.run()
