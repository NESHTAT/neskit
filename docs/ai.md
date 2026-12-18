# AI applications

To propose an editable page from a brief, try the [Builder layout assistant](builder.md#assistant).

## Start without an endpoint

Run `.venv/bin/neskit run examples/playground.py --open`.
Ask a question, switch to **Echo**, then return to **Python guide**.
Both streams are deterministic Python examples. Neither calls a model.

![A local response with a Python code block and source](screens/playground.png)

Use `@app.chat` instead of `@app.page("/")` for a single streaming page:

```python
import neskit as nk

app = nk.App("Local assistant")

@app.chat
async def respond(message: str, history: nk.History):
    yield f"**Turn {len(history) + 1}**\n\n"
    yield f"Your message has {len(message.split())} words."
    yield nk.Source("Python strings", "https://docs.python.org/3/library/stdtypes.html")

app.run()
```

In a page builder, use `nk.chat({"Guide": guide, "Echo": nk.Demo()}, key="desk")`.
Each provider implements `stream(prompt, history)` as an async iterator.
Yield strings, up to eight `Source(title, url)` references and optional
`Usage(input_tokens, output_tokens)` counts. Counts are provider reports,
not estimates. Partial text becomes sanitized Markdown on completion.
Code blocks are highlighted, not executed. Links are not verified citations.

Without a key, history belongs to this page. With a key, completed turns
are shared in memory by browser session, key and model label. Use distinct
keys for different destinations. **Copy** copies the last completed answer.
**Retry** resubmits a failed prompt or replaces the last successful turn
only after a successful response. **Clear** resets the selected history.
If another tab changes that history during generation, the stale reply is
discarded. A server restart clears all conversations.

## Connect a model

Install `uv pip install -e '.[ai]'`. For `examples/model.py`, set
`NESKIT_BASE_URL` including `/v1`, `NESKIT_MODEL` (one name or a comma-separated
list) and optionally `NESKIT_API_KEY` on the server. `NESKIT_USAGE=1`
requests stream usage when supported. Send and Retry transmit the prompt
and completed turns for the selected model. Stop closes the local stream;
remote computation or billing may continue.

```python
import os
from typing import Literal
from pydantic import BaseModel, ConfigDict
import neskit as nk

model = nk.Model(provider="openai-compatible", name=os.environ["NESKIT_MODEL"],
                 base_url=os.environ["NESKIT_BASE_URL"],
                 api_key=os.getenv("NESKIT_API_KEY", ""))

class Ticket(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: Literal["technical", "billing", "other"]
    summary: str

async def classify(message: str) -> Ticket:
    return await model.structured(message, Ticket)
```

`examples/structured.py` runs this pattern in a form with a single model.
The endpoint must support strict `json_schema`; invalid responses raise
validation errors. `await model.complete(prompt)` returns `Completion(text, usage)`.
`model.stream(prompt)` yields text; `stream_events` also yields reported usage.
All accept optional `history` as a tuple of `(question, answer)` pairs.

`provider="ollama"` and `"vllm"` select Chat Completions URLs on loopback
ports 11434 and 8000 respectively. They do not start a service or download
weights. Support for schemas, usage and tools depends on the endpoint.
HTTP timeout defaults to 30 seconds; response size is capped at 2 MB.
`retries=0` disables automatic retries. Up to three may be configured for
connection failures and HTTP 429/502/503/504 before streaming starts.

## Approve a tool

Run `examples/agent.py`, enter `12 18 42`, then choose **Propose**.
The local planner proposes one sum. Cancel it or approve once to see `72`.

![Review the arguments before running the tool](screens/agent.png)

```python
@nk.tool(permission="Calculate a sum", visible=("items",), show_result=True,
         authorize=lambda a: 1 <= len(a["items"]) <= 20)
def total(items: list[int]) -> int:
    """Add the supplied integers."""
    return sum(items)

@app.page("/")
def home():
    nk.agent(model, tools=[total], approval_ttl=90)
```

Use a separate app for this page. A planner implements async
`propose(prompt, tools) -> tuple[str, str]` returning a registered name
and JSON argument object as text. The model receives the request, function
names, docstrings and argument schemas. Never put secrets in these fields.
No result is sent back automatically.

Use strict typed arguments and a synchronous policy returning `True` only
for permitted values. `visible` selects fields for review; include every
field that affects the decision. Results are hidden unless `show_result=True`.
The server checks permission at proposal and execution. Approval is bound to
one mounted client and expires after 1–600 seconds. The action is consumed
before execution. Sync functions run in a thread: cancellation cannot stop
an already running thread or undo side effects.

Pass `audit=callback` to receive `Audit` events with the action ID, tool,
permission, argument digest, status and timestamp. The default logger is
`neskit.audit` at INFO. Configure a handler for retention. This
local widget provides neither user authentication nor a durable job queue.
