# Local deployment

The supported deployment target of this preview is a **trusted local machine**.
One process serves the app on `127.0.0.1`. Any local process can connect.
Do not expose the port through a tunnel, reverse proxy or shared container host.
There is no sign-in, durable session database or per-tenant authorization.

The browser and server use NiceGUI Socket.IO. Short interruptions can reconnect
to the mounted page. Reloading and navigating create fresh page-local values.
Explicit session cells survive within the same browser until idle expiry,
capacity eviction or a server restart. The default cache holds up to 128
idle sessions for up to 30 minutes after final client deletion. Set
`max_idle_sessions=0` to release them on deletion. This does not cap the
number of active clients or the size of user-defined state.
Session cookies are HttpOnly and SameSite=Strict, not
an authentication mechanism. Do not mix untrusted apps on the same host.
Tasks are not restored. The built-in Host, Origin, upload cookie, size and
frame-rate checks reduce accidental cross-site access; they do not establish identity.
See the [transport notes](PROTOCOL.md).

## Installing a local build

```bash
uv build
uv venv --python 3.12 .venv-demo
uv pip install --python .venv-demo/bin/python dist/neskit-0.1.0a60-py3-none-any.whl
.venv-demo/bin/neskit hello
```

The wheel declares its dependencies. Installing them needs an index or a local
wheelhouse. Serving an installed app does not require Node.js. Build the static
site with the SDK and `docs` extra installed. The generated site requires no
Python server; live component callbacks run in the local `gallery` command.

## Local pilot { #pilot }

Keyboard shortcuts: in Workspace, activate **Templates** and press Tab for
**Builder layouts**. In Builder, press Tab then Enter to **Skip to preview**.
From the canvas, Shift+Tab then Enter takes you back to the project actions.

Use a fresh folder and fictional data. Start `.venv-demo/bin/neskit workspace
--root ./pilot-apps --port 8090` and visit `http://127.0.0.1:8090/`.

1. Find **Order insights** in **Templates → Builder layouts**. Open it in
   Builder, create a project called `trial` and start it from Workspace.
2. In the running app, enter `Demo Finch`, `West`, `4`, `42.50` on **Orders**.
   Open **Insights** and check both totals: 4 units and 42.50 in sales.
3. Stop the app, restart it and check that the order is still present.
   Reopen the project in Builder and export a ZIP. It should contain the
   app, draft and project configuration, without the SQLite database.
4. Repeat navigation using the keyboard. Record the OS, Python and browser
   versions, time to first working chart, any step requiring help, and
   expected versus actual results. Report failures without private data.

This exercise checks the local workflow. Publishing an app on the internet
is outside this preview's scope.
