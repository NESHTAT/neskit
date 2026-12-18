import asyncio
import os

from nicegui import ui


@ui.page("/")
def home():
    ui.label("Streaming chat")
    ui.label("Demo mode · Local echo, no AI requests")
    log = ui.column()
    history = []
    status = ui.label("Ready")
    prompt = ui.input("Message")
    task = None

    async def send():
        nonlocal task
        message = prompt.value.strip()
        if not message or task:
            return
        prompt.set_value("")
        with log:
            ui.label(message)
            reply = ui.label()
        status.set_text("Streaming…")
        task = asyncio.current_task()
        try:
            for token in ("Demo ", "reply: ", message):
                await asyncio.sleep(0.2)
                reply.set_text(reply.text + token)
            history.append((message, reply.text))
            status.set_text("Complete")
        except asyncio.CancelledError:
            status.set_text("Stopped")
        except Exception:
            status.set_text("Provider error")
        finally:
            task = None

    def stop():
        if task:
            task.cancel()

    ui.button("Send", on_click=send)
    ui.button("Stop", on_click=stop)
    prompt.on("keydown.enter", send)
    ui.context.client.on_delete(stop)


ui.run(
    host="127.0.0.1",
    port=int(os.getenv("NESKIT_PORT", "8080")),
    show=False,
    reload=False,
)
