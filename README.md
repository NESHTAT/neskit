<div align="center">

**English** · [Русский](README.ru.md)

# Neskit

### Build web apps visually or in Python

**[Explore the API](https://neskit.neshtat.ru/)** · [Quick start](#try-the-visual-builder) · [Visual builder](https://neskit.neshtat.ru/builder/) · [Русская документация](https://neskit.neshtat.ru/ru/) · [Apache 2.0](LICENSE)

</div>

Neskit is an open-source Python toolkit by [НЕШТАТ](https://github.com/NESHTAT).
Arrange components, connect buttons and preview changes in your browser.
Export a readable Python file or start with code using `import neskit as nk`.
Apps run locally without a Node.js server or an AI account.

**Предварительная версия 0.1.0a79.** Собирайте веб-приложения на холсте
или пишите их на Python. [Первое приложение](https://neskit.neshtat.ru/ru/#local-builder) · [Новости](docs/ru/news.md).

[![Neskit Builder with a conditional project form](docs/screens/builder-rules.png)](https://neskit.neshtat.ru/builder/)

**Source preview · 0.1.0a79.** For trusted local use. The API can change.
Install from source; this is not a qualified Public Alpha or a PyPI release.

## Try the visual builder

With [uv](https://docs.astral.sh/uv/) installed:

```bash
git clone https://github.com/NESHTAT/neskit.git
cd neskit
uvx --python 3.12 --from . neskit workspace
```

Open the address printed in the terminal. Choose **Build your first app**,
change the heading and select **Go to counter**. Press Enter to increment.
Choose **Back to steps**, then **View Python** to inspect the generated code
before downloading `app.py`. Choose **Save to Workspace** and name the project
`books`. If the name is taken, try `books-2`. After saving, press Enter on
**Start**, then choose **Open app**. Stop the app on its card and press Ctrl+C
in the terminal to stop Workspace.

Next time, select **Recent** to find the last five projects you launched
or opened in Builder. Search within the list or select **Recent** again
to return to all projects.
Star a project to keep it in **Favorites**. Combine **Favorites** with
**Project status → Running** to see just your active favorites.

For a Python starter, select **New project** and press Enter to accept the
[suggested name](docs/workspace.md#starters). Press Enter again on **Start**,
then select **Open app** to try **Increment** and **Reset**.

Before moving a project, [check its backup](docs/workspace.md#backup)
without restoring it: `uvx --python 3.12 --from . neskit check-backup orders.nkbackup`.

[Roadmap to 1.0](docs/roadmap.md) · [Карта развития](docs/ru/roadmap.md) · [Backlog CSV](docs/downloads/roadmap.csv)

## Run from this checkout

Tested with Python 3.12 on macOS arm64. From `neskit/`:

```bash
uv venv --python 3.12
uv pip install -e .
.venv/bin/neskit run examples/counter.py
```

Open http://127.0.0.1:8080/ and click Increment. Stop with Ctrl+C.
Run `.venv/bin/python examples/dashboard.py` or `.venv/bin/python examples/chat.py`
the same way. To change port: `NESKIT_PORT=8090 .venv/bin/python examples/chat.py`.
No model, Node.js or service account required. The chat is explicitly a demo.

### Start from a working application

Run `.venv/bin/neskit gallery --open` to try ten templates and
download their Python source. Stop with Ctrl+C. To customize a dashboard:

```bash
.venv/bin/neskit templates
.venv/bin/neskit create sales -t dashboard
.venv/bin/neskit check sales/app.py
.venv/bin/neskit dev sales/app.py --open
```

[Gallery screenshot](docs/screens/gallery.png) · [CLI reference](docs/quickstart.md)

### Explore cash flow

```bash
.venv/bin/neskit create budget -t finance
.venv/bin/neskit run budget/app.py --open
```

Filter the example ledger by date and category or import your own CSV or JSON.
[Finance dashboard](docs/finance.md)

### Track contacts and deals

```bash
.venv/bin/neskit create pipeline -t crm
.venv/bin/neskit run pipeline/app.py --open
```

The generated project keeps deals in `pipeline/contacts.sqlite3` across
restarts. The gallery uses disposable data. [CRM and local storage](docs/storage.md).

### Build a form

Use the [visual form editor](https://neskit.neshtat.ru/builder/#visual-forms) to set required
fields, hints, defaults and validation rules. Test on the canvas and export
the form to Python. Optionally [save submissions to SQLite](https://neskit.neshtat.ru/builder/#form-records)
by mapping each field to a table column. Add [dropdowns, dates, checkboxes,
switches and notes](https://neskit.neshtat.ru/builder/#form-fields) without writing code.
Use [conditional fields](https://neskit.neshtat.ru/builder/#conditional-fields) to ask follow-up questions.

### Manage project data

Open [Data manager](https://neskit.neshtat.ru/builder/#data-manager) in Builder to design SQLite
tables across pages. Save the project in Workspace to edit its persistent
records without starting the app. Canvas test rows stay separate.
[Import CSV or Excel](https://neskit.neshtat.ru/builder/#import-records) into a standalone table
after matching columns and checking a preview.
Choose a [key field](https://neskit.neshtat.ru/builder/#import-duplicates) to skip or update
matching records instead of appending duplicates.
Inspect [table relationships](https://neskit.neshtat.ru/builder/#table-relationships) across
pages and choose which field identifies a parent record in the interface.

### Design a theme

In Builder, open [Design theme](https://neskit.neshtat.ru/builder/#theme-designer) to preview
changes on the canvas and save one theme across all pages.
Use [My themes](https://neskit.neshtat.ru/builder/#my-themes) in Workspace to reuse designs
across projects and exchange theme JSON with Studio.

Run `.venv/bin/neskit studio --open`. Pick a preset, change the palette
and try the interactive preview. **Download Python** gives you a runnable
`theme.py` with an importable `THEME`. **Download JSON** saves just the tokens.
[Studio and controls](docs/studio.md) · [Screenshot](docs/screens/studio.png)

### Build a multi-page app visually

Browse nine [editable layouts](https://neskit.neshtat.ru/workspace/#layouts) from Workspace.
Start with inventory, client management or a budget planner and edit both pages.

Use [Backup and restore](https://neskit.neshtat.ru/workspace/#backup) to move a stopped Builder
project with its SQLite records, revision history and port to another Workspace.

Try [Order insights](https://neskit.neshtat.ru/builder/#linked-pages) to enter orders on one
page and group them by region and customer on another.

Try [Studio pulse](https://neskit.neshtat.ru/builder/#studio-pulse) for a pixel cover and
an animated metric driving two charts. Both are also available directly
in Python as `nk.pixel_banner` and `nk.animated_metric`.

Select a block, choose **Entrance** in Properties, and replay a fade,
rise or zoom. [Motion settings and Python example](https://neskit.neshtat.ru/builder/#motion)

Open **AI assistant** in Builder. Try `Sales plan at 75%, 2 columns` offline
or use a configured model. Test the proposal before you add it to a page.
[Layout assistant](https://neskit.neshtat.ru/builder/#assistant)

Try **API sales** to refresh a table and linked chart from two offline
snapshots or a [server-configured JSON endpoint](https://neskit.neshtat.ru/builder/#api-table).

Use [If, Then and Else](https://neskit.neshtat.ru/builder/#conditional-actions) to show a confirmation
when a name is filled in or prompt for a missing name. Combine checks with
[AND or OR](https://neskit.neshtat.ru/builder/#compound-conditions) to check availability too.
Run the same actions [when a field changes](https://neskit.neshtat.ru/builder/#field-events).

Try **Sales actions** in Builder to connect buttons to a numeric control
and recalculate a chart. [Action walkthrough](https://neskit.neshtat.ru/builder/#actions)

Try **Order book** in Builder for a typed form, SQLite records and a live
sales chart. Test rows in the editor are temporary. Running the generated
app saves records beside the script. [SQLite walkthrough](https://neskit.neshtat.ru/builder/#sqlite)

Run `.venv/bin/neskit workspace --open` and select **Builder**. Try
**Pages → +** to add a named route such as `/finance`. Choose **Finance
dashboard** for a filtered ledger and KPI cards on that page.
Link a chart to a CSV/JSON table, group by category and sum a column. Drag to arrange
components onto the canvas, resize and style them, then export a standalone `app.py` or
save a local project with an editable JSON draft. Choose **Edit project** to
compare, restore and save revisions or export a portable ZIP. [App builder](docs/builder.md)

### Manage local apps

Run `.venv/bin/neskit workspace --open` to try ten live previews, download Python source,
create projects,
start or stop apps and inspect their logs. [Workspace guide](docs/workspace.md)

### Try the multi-page workspace

```bash
.venv/bin/neskit run examples/workspace.py --open
```

Click **Review next**, then open **history** in another tab. The count is
shared for this browser. In the table, search for North and sort by Minutes.
Export JSON to download all three matches in order, even with a two-row page.
[Screenshot](docs/screens/workspace.png) · [Layout and sessions](docs/develop.md)

For Pandas/Polars adapters and Excel import/export:

```bash
uv pip install -e '.[data,xlsx]'
.venv/bin/neskit run examples/imports.py
```

Load `examples/deliveries.csv` and export an XLSX workbook. The same app
can load it again. [Supported fields and limits](docs/API_SPEC.md#data).

### Try the CSV explorer

```bash
.venv/bin/neskit run examples/explorer.py --open
```

Upload `examples/deliveries.csv`, choose North → Median → Summarize.
Expect `Peak: Tue · 30 min`. Switch to Maximum to invalidate the result.
See the [examples](docs/examples.md) and [CLI](docs/quickstart.md).

```bash
.venv/bin/neskit create my-app
.venv/bin/neskit dev my-app/app.py
```

```python
import neskit as nk

app = nk.App("Example")

@app.page("/")
def home():
    count = nk.State(0)
    nk.metric("Count", count)
    nk.button("Add", lambda: count.update(lambda n: n + 1))

app.run()
```

### Try the AI components offline

Run `.venv/bin/neskit run examples/playground.py --open` to switch
between two local demo streams. Stop it, then run `examples/agent.py` the
same way and propose `12 18 42`. Only **Approve once** calculates the sum.
[AI guide](docs/ai.md) · [Screenshots](docs/screens/playground.png)

For an existing OpenAI-compatible endpoint, `uv pip install -e '.[ai]'`,
set `NESKIT_BASE_URL` (including `/v1`), `NESKIT_MODEL` and optionally
`NESKIT_API_KEY` **on the server**, then `.venv/bin/python examples/model.py`.
Send and Retry transmit the prompt and completed history to that endpoint.
Qualification used a local HTTP fixture, not a live model.

## Verify

```bash
uv pip install -e '.[test,docs,data,xlsx]' --group dev
.venv/bin/python -m pytest -q
.venv/bin/mypy src --check-untyped-defs
.venv/bin/ruff check research src examples tests benchmarks
.venv/bin/mkdocs build --strict
.venv/bin/python tests/site_smoke.py
uv build
.venv/bin/python tests/check_dist.py
uv venv --python 3.12 .venv-wheel
uv pip install --python .venv-wheel/bin/python dist/neskit-0.1.0a79-py3-none-any.whl
uv pip check --python .venv-wheel/bin/python
.venv-wheel/bin/python -I benchmarks/inventory.py
.venv/bin/python tests/wheel_smoke.py
```

Tests use installed Chrome via Playwright. For benchmarks install
`uv pip install -r benchmarks/requirements.txt` in the same environment,
then `.venv/bin/python benchmarks/local.py`. The comparative runner
`benchmarks/run.py` needs a free TCP port 8765 and rewrites its JSON reports.

For session concurrency with the test dependencies and `psutil` installed,
run `.venv/bin/python benchmarks/sessions.py`. See [methodology](docs/contribute.md)
before interpreting process memory or response times.

## Evidence

* [Pilot instructions](https://neskit.neshtat.ru/local/#pilot) · [Research](research/MATRIX.md) · [Experiments](research/EXPERIMENT.md) · [CSV trial](research/TRANSFER.md)
* [Development status](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)
* [Architecture](docs/ARCHITECTURE.md) · [API](docs/API_SPEC.md) · [Protocol decision](docs/PROTOCOL.md)
* Browser screenshots: [Counter](docs/screens/counter.png) · [Dashboard](docs/screens/dashboard.png) · [Chat](docs/screens/chat.png) · [Explorer](docs/screens/explorer.png) · [Forms](docs/screens/forms.png) · [Theme](docs/screens/theme.png)

Serve documentation locally with `.venv/bin/mkdocs serve -a 127.0.0.1:8000`.

Single-process, trusted local use only. Reload and navigation create new
page state. Explicit `session_state` cells survive page changes but not a
server restart. See [limitations](SECURITY.md).

## Key terms

- **Builder** — the visual editor for arranging components and defining interactions.
- **Workspace** — the local dashboard for saving, running and managing projects.
- **State** — a value that can change while the app runs, such as a counter.
