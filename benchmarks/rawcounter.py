import os

from nicegui import ui


@ui.page("/")
def home():
    ui.label("Interactive counter")
    count = 0
    metric = ui.label("Count: 0")

    def increment():
        nonlocal count
        count += 1
        metric.set_text(f"Count: {count}")

    ui.button("Increment", on_click=increment)


ui.run(
    host="127.0.0.1",
    port=int(os.getenv("NESKIT_PORT", "8080")),
    show=False,
    reload=False,
)
