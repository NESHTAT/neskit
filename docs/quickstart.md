# First application

**Try the visual editor.** Install [uv](https://docs.astral.sh/uv/) and Git.
Use a trusted local machine. This is a source preview, not a PyPI release.
The first run may download Python 3.12 and dependencies.

```bash
git clone https://github.com/NESHTAT/neskit.git
cd neskit
uvx --python 3.12 --from . neskit workspace
```

Open the address printed in the terminal. Choose **Build your first app**,
change the heading to `Book club`, then choose **Go to counter**. Click
**Increment** or press Enter. Expect **Pages read: 1**. Choose **Back to steps**,
then **View Python** to inspect your app. [Save and run the project](workspace.md#build-your-first-app)
as `books`. Workspace stores it in `neskit-apps/books` under the current
directory. Stop the app on its card, then press Ctrl+C in the terminal.
Run the same `uvx` command from the same directory to reopen Workspace.
If the port is busy, append `--port 8090`.

## Choose an installation { #install }

One Python package provides the SDK, CLI, Workspace and Builder. Choose
one path below from the cloned `neskit` directory. Neither requires Node.js.

**Keep the CLI available** in an isolated tool environment:

```bash
uv tool install --python 3.12 .
neskit version
neskit workspace
```

If `neskit` is not found, follow the PATH instructions printed by uv or
use the `uvx` command above. `uv tool uninstall neskit` removes the tool,
not your project directory. This install does not make `import neskit`
available to other Python environments.

**Develop in Python** in a project environment (POSIX shell):

```bash
uv venv --python 3.12
uv pip install .
source .venv/bin/activate
neskit version
neskit doctor
neskit hello --open
```

For Excel import, use `uv pip install ".[xlsx]"` instead. `data` adds
pandas and Polars; `ai` adds HTTP clients, not a model or credentials.
An exported `app.py` runs without Builder but needs Neskit in the Python
environment that runs it. See [local wheel installation](local.md).

Stop with Ctrl+C. `doctor` checks package versions and the selected local port.
If another app is listening, pass `--port 8090` to both doctor and the server.

```bash
neskit create my-app
neskit dev my-app/app.py
```

Click **Increment**. Change the step in `app.py` from `n + 1` to `n + 5`.
Dev restarts the server when Python files in the script directory change;
reload the browser. A restart clears page state.

## Pick a starter

```bash
neskit templates
neskit gallery --open
```

In the gallery, select **dashboard**, then **West**. The total changes to 69.
Expand **Python source** or download `app.py`. Stop the gallery with Ctrl+C.
To create the same application in a new directory:

```bash
neskit create sales --template dashboard
neskit check sales/app.py
neskit dev sales/app.py --open
```

All ten [starters](gallery.md) use the base SDK. The gallery wraps each one
in the same navigation and source viewer. The downloaded app runs by itself.

![Interactive gallery filtered to North](screens/gallery.png)

## CLI reference

|Command|Use|
|---|---|
|`hello [--port N] [--open]`|Serve the built-in page.|
|`templates`|List installed starters and their purpose.|
|`gallery [--port N] [--open]`|Run all starter previews locally.|
|`workspace [--root DIR] [--port N] [--open]`|Create and manage local apps in [Workspace](workspace.md).|
|`studio [--port N] [--open]`|Open [Theme studio](studio.md) to design and export a theme.|
|`create DIRECTORY [-t NAME]`|Write `app.py` in a new directory; default `counter`. Refuses existing paths.|
|`check [FILE]`|Compile Python syntax without running the script. Does not verify imports or callbacks.|
|`run [FILE] [--port N] [--open] [--reload]`|Execute a trusted `.py` file, default `app.py`.|
|`dev [FILE] [--port N] [--open]`|Shortcut for `run --reload`.|
|`doctor [--port N] [--json]`|Report package versions and local port availability. Optional packages may be absent.|
|`version`|Print the installed SDK version.|

Use `python -m neskit` if the console script is not on PATH.
Port priority: CLI flag, `App.run(port=...)`, `NESKIT_PORT`, then 8080.
The CLI executes Python with your account's permissions.

`doctor --json` returns `python`, `packages`, `port`, `ready` and `error`.
An unavailable port sets `ready` to false and returns exit code 2.
This is a point-in-time bind check, not a reservation. Missing optional
packages have a null version. For spreadsheet, DataFrame or model support,
install the corresponding `xlsx`, `data` or `ai` extra.

## Migrate from the earlier preview

Starting with 0.1.0a6 the distribution, CLI and import are all `neskit`.
Use a fresh virtual environment. Replace `import neshtat_openkit as ok`
with `import neskit as nk` and change `ok.` calls to `nk.`. For a minimal
change, `import neskit as ok` also works. Update any submodule imports.
Replace `neshtat-openkit` in scripts with `neskit`, and the `OPENKIT_`
environment prefix with `NESKIT_`. The audit logger is `neskit.audit`.
Old environment variables are not read automatically.
