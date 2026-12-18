import asyncio

import neskit as nk

app = nk.App("Neskit × НЕШТАТ  /  Tasks")


async def calculate(progress):
    total = 0
    for i in range(1, 21):
        await asyncio.sleep(0.15)
        total += i
        progress(i / 20)
    return f"Total: {total}"


@app.page("/")
def home():
    nk.title("Background task")
    nk.text("Demo: sum 20 values with simulated I/O.")
    nk.task("Calculate", calculate)


app.run()
