"""Synthetic load fixture. Only aggregate counts go to a temporary file."""

import gc
import json
import os
import weakref
from pathlib import Path

from nicegui import app as runtime
from nicegui import ui

import neskit as nk

app = nk.App("Session benchmark", session_ttl=2)
snapshot = Path(os.environ["NESKIT_BENCH_SNAPSHOT"])
collect = os.environ.get("NESKIT_BENCH_GC") == "1"
cells = weakref.WeakSet()
clients = weakref.WeakSet()


@app.page("/")
def home():
    count = nk.session_state("count", 0)
    if collect:
        cells.add(count)
        clients.add(ui.context.client)
    nk.metric("Count", count)
    nk.button("Increment", lambda: count.update(lambda value: value + 1))


def report():
    sessions = app._sessions.sessions.values()
    if collect and not sessions and (cells or clients):
        gc.collect()
    data = {
        "sessions": len(sessions),
        "clients": sum(s.clients for s in sessions),
        "listeners": sum(
            len(cell._listeners) for s in sessions for cell in s.cells.values()
        ),
    }
    if collect:
        data.update(live_cells=len(cells), live_clients=len(clients))
    temp = snapshot.with_suffix(".tmp")
    temp.write_text(json.dumps(data))
    temp.replace(snapshot)


runtime.timer(0.1, report)
app.run()
