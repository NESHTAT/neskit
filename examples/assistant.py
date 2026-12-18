import neskit as nk

app = nk.App("Demo assistant · local echo")


@app.chat
async def assistant(message, history):
    async for chunk in nk.Demo().stream(message, history):
        yield chunk


app.run()
