# ADR 001 · Local SDK pilot

Status: accepted for local SDK experiments. See `research/EXPERIMENT.md` and
`research/TRANSFER.md` in the checkout for measurements.

TAKE NiceGUI 4.2 with FastAPI/Starlette/Uvicorn, Socket.IO, Vue/Quasar and
ECharts. Python wheel dependencies deliver the browser assets. One renderer
and one event channel. BUILD a thin typed page API, explicit observable cells,
safe text streaming and a per-page task owner. No AI dependency, hosted service
or build step. REJECT a parallel React renderer, rerun loop, automatic graph,
durable agent engine and extra SSE browser channel in this experiment.

The app registers a `ui.page` route with one `Client` per document. The page function
creates local State cells and elements. The client resolves a listener ID and
runs a callback or awaits a coroutine. Explicit subscribers change specific
elements. The Outbox coalesces updates by element ID. Renderer, component IDs, registry,
router, dispatch and reconnect belong to NiceGUI; the SDK does not implement
parallel versions. IDs stable for a mounted page only. A reload is a new page.
Keep handlers short. Run blocking I/O via `asyncio.to_thread` with timeouts
and CPU work in an explicitly bounded process pool outside the UI.

One event loop, one worker. A synchronous read/modify/write without await is
indivisible with respect to other callbacks on that loop. No transaction across
await, no rollback if a subscriber fails. Prefer update(fn) after awaited I/O.
Element state belongs to the widget, page state to the document. Application
services are explicitly injected by Python closure. A per-App session store
uses opaque random cookie keys, client-owned subscriptions and an idle timer
after final client deletion. `session_state` is explicit and shared by tabs
with that cookie. There is no implicit global user store or persistence.
On final client deletion cancel owned generation, release page references.
No retry of side effects on reconnect. No guarantees across restarts.

Future ports v1: provider(stream), storage(load/CAS/delete), auth(principal),
dataset(page), chart(spec), component(schema/renderer), agent(events). Explicit
registration only; Python extensions have process privileges. Agent approval
must bind principal + run + tool + canonical validated arguments + nonce +
expiry, consume once on backend after rechecking permissions, audit decision
and outcome. Treat model/tool text as data. The local [tool widget](ai.md)
binds one proposal to a mounted client, not an authenticated principal.
It has no durable job queue or cross-process replay protection.
