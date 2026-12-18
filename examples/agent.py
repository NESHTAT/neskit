import json

import neskit as nk

app = nk.App("Neskit × НЕШТАТ  /  Agent")


class LocalPlanner:
    async def propose(self, prompt, tools):
        numbers = [int(item) for item in prompt.split()]
        return "calculate_total", json.dumps({"items": numbers})


@nk.tool(
    permission="Calculate a sum in memory",
    visible=("items",),
    show_result=True,
    authorize=lambda args: (
        1 <= len(args["items"]) <= 20 and all(abs(n) <= 100000 for n in args["items"])
    ),
)
def calculate_total(items: list[int]) -> int:
    """Add the listed integers. No data leaves this process."""
    return sum(items)


@app.page("/")
def home():
    nk.title("Tool approval")
    nk.text(
        "Demo mode · The local planner reads up to 20 integers separated by spaces. Try 12 18 42."
    )
    nk.agent(LocalPlanner(), tools=[calculate_total])


app.run()
