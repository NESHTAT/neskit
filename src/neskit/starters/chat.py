import neskit as nk

app = nk.App("Assistant · Demo")


@app.page("/")
def home() -> None:
    nk.title("Local assistant")
    nk.text("Local echo · No model or API key required.")
    nk.chat(nk.Demo(), key="assistant")


if __name__ == "__main__":
    app.run()
