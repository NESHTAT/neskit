"""Two local demo streams. No model or remote inference is involved."""

import asyncio

import neskit as nk


class CodeGuide:
    async def stream(self, prompt: str, history: nk.History):
        for token in (
            "**Python · local example**\n\n",
            "Count the words in a message:\n",
            "```python\nwords = message.split()\nprint(len(words))\n```\n",
            f"This message has **{len(prompt.split())}** words. Turn {len(history) + 1}.",
        ):
            await asyncio.sleep(0.2)
            yield token
        yield nk.Source(
            "Python · str.split",
            "https://docs.python.org/3/library/stdtypes.html#str.split",
        )


app = nk.App("Neskit × НЕШТАТ  /  Playground", theme=nk.Theme(gap=16))


@app.page("/")
def home():
    nk.title("Model playground")
    nk.text(
        "Demo mode · Local examples, no AI requests. Each model has its own history."
    )
    nk.chat({"Python guide": CodeGuide(), "Echo": nk.Demo()}, key="playground")


app.run()
