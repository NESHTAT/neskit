import asyncio

from nicegui import ui


@ui.page("/")
def home():
    count = ui.label("Count: 0")
    n = 0

    def increment():
        nonlocal n
        n += 1
        count.set_text(f"Count: {n}")

    ui.button("Increment", on_click=increment)

    name = ui.input("Name")
    result = ui.label()

    def submit():
        result.set_text(
            "Hello " + name.value.strip() if name.value.strip() else "Required"
        )

    ui.button("Submit", on_click=submit)

    chart = ui.echart(
        {
            "xAxis": {"type": "category", "data": ["Jan", "Feb", "Mar"]},
            "yAxis": {},
            "series": [{"type": "bar", "data": [3, 6, 9]}],
        }
    )

    def change(e):
        chart.options["series"][0]["data"] = [5, 2, 1] if e.value else [3, 6, 9]
        chart.update()

    ui.checkbox("West", on_change=change)

    prompt = ui.input("Demo prompt")
    reply = ui.label()

    async def send():
        reply.set_text("")
        for token in ("Demo ", "reply: ", prompt.value):
            await asyncio.sleep(0.2)
            reply.set_text(reply.text + token)

    ui.button("Send", on_click=send)

    bar = ui.linear_progress(value=0)

    async def work():
        for i in range(10):
            await asyncio.sleep(0.1)
            bar.set_value((i + 1) / 10)

    ui.button("Run", on_click=work)

    output = ui.label()
    with ui.dialog() as dialog, ui.card():
        ui.label("Run sum([2, 3])?")
        ui.button("Approve", on_click=lambda: dialog.submit(True))
        ui.button("Cancel", on_click=lambda: dialog.submit(False))

    async def ask():
        output.set_text(str(sum([2, 3])) if await dialog else "Cancelled")

    ui.button("Tool", on_click=ask)


ui.run(host="127.0.0.1", port=8765, reload=False, show=False)
