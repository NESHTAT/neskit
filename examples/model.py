import os

import neskit as nk

app = nk.App("Neskit × НЕШТАТ  /  Provider")
models = {
    name: nk.Model(
        provider="openai-compatible",
        base_url=os.environ["NESKIT_BASE_URL"],
        name=name,
        api_key=os.getenv("NESKIT_API_KEY", ""),
        include_usage=os.getenv("NESKIT_USAGE") == "1",
    )
    for name in (item.strip() for item in os.environ["NESKIT_MODEL"].split(","))
    if name
}


@app.page("/")
def home():
    nk.title("Streaming chat")
    nk.text(f"Messages go to {os.environ['NESKIT_BASE_URL']} · {', '.join(models)}")
    nk.chat(models, key="model-chat")


app.run()
