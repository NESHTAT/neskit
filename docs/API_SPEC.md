# Python API · 0.1.0a75

`app.navigate(path)` opens a registered page in the current tab. Use
`nk.button("Next", lambda: app.navigate("/plan"))` with an `@app.page("/plan")`
route. Navigation creates a new document and resets page-local state.

`import neskit as nk`. Synchronous `App(title: str, *, theme: Theme = Theme(), session_ttl: int = 1800, max_idle_sessions: int = 128, navigation: bool = True)` registers
`@app.page(path: str, *, label: str | None = None)` builders before `app.run(port: int | None = None)`
(defaults to `NESKIT_PORT` or 8080). Build
inside a client context; duplicate paths are errors.
Use `@app.page("/plan", label="Sales plan")` to customize the navigation
link without changing its URL. The default is the path without outer slashes
or `Home` for `/`.
Set `navigation=False` to provide your own links instead of the default
multi-page navigation. Registered routes remain directly accessible.

* `pixel_banner(label: str, accent: str = "#1745df")` draws a responsive
  heading with an interactive pixel pattern. Use a six-digit hex color.
* `animated_metric(label: str, value: State[int], *, duration: int = 480)`
  animates integer changes over 100–1500 ms. The displayed value catches up
  from the current frame on rapid updates. Assistive technology receives
  the target directly. Integers outside JavaScript's safe range update
  immediately as exact text. Both components respect reduced motion.
  [Studio pulse walkthrough](builder.md#studio-pulse).
* `State[T](default: T)` allocates one observable cell. `get() -> T`,
  `set(value: T) -> None`, `update(fn: Callable[[T], T]) -> None`, `reset()`,
  `subscribe(fn, *, immediate=True) -> Callable[[], None]` (synchronous
  notification with the value; returned callable unsubscribes).
  `on_change(fn: Callable[[], None]) -> Callable[[], None]` calls a synchronous
  action without arguments only after a different value is set. It skips the
  initial value and compares subsequent values using `!=`. Read the new value
  with `get()`. The returned function unsubscribes. Use immutable values.
  Replace mutable values instead of changing them in place. Every `set` notifies.
* `session_state(key: str, default: T) -> State[T]` keeps a named cell in
  server memory across pages, reloads and tabs with the same browser cookie.
  The first default is copied; subsequent defaults must have the same Python
  type. Keys are nonblank and at most 128 characters. Use immutable values
  or replace whole collections. Subscribers detach on client deletion.
  After the last page client is deleted, idle expiry is `session_ttl` seconds
  (1–86,400). Empty sessions are discarded immediately. If more than
  `max_idle_sessions` nonempty sessions go idle, the oldest idle session
  is evicted. Zero disables idle retention. Reopening a retained session
  cancels its timer. Active sessions are excluded from this cap. `reset()` restores
  the initial value for all open subscribers. Restart loses all sessions.
* `title(text: str)`, `text(value: str | State[str])`, `metric(label: str, value: State[int])`,
  `button(label: str, on_click: Callable[[], None | Awaitable[None]])`.
  Callback errors become a generic visible error, never a browser traceback.
* `sales(series: dict[str, list[int]], labels: list[str])`: numeric bar
  series of equal nonzero length; first key selected initially. Invalid input
  raises ValueError during build. This is intentionally a small composite.
* `chat(provider: Provider | Mapping[str, Provider], *, key=None, timeout=60)`
  mounts input, send/stop, retry, copy, clear and an optional model selector.
  Supply a stable `key` to share committed history per model label and browser session.
  `Provider.stream(prompt: str, history: tuple[tuple[str,str], ...]) ->
  AsyncIterator[Chunk]` receives completed turns only, no current prompt in
  history. One active stream per widget; Stop cancels cooperatively. Failed
  or cancelled partial text remains visible and is excluded from history.
  `Demo()` is a local deterministic provider. No request on page load.
* `neskit.ai.OpenAICompatible(base_url: str, model: str, api_key: str = "")`
  uses the `ai` extra. Chat Completions via POST to the base URL plus
  `/chat/completions`, SSE from provider to Python only. Requires HTTPS
  outside loopback. Missing `[DONE]`, HTTP and parse errors fail the turn.
  Chat limits: 20 completed turns per conversation, 2,000 prompt and 16,000
  response characters, 60 s default cooperative timeout. Retries default to zero.
* See [AI applications](ai.md) for `@app.chat`, `Model`, `structured`,
  source and usage events, `@tool`, permission checks and `agent`.

## Reactive controls

`nk.bind_formula(output, label, operation, left, right)` writes a labeled
result to a `State[str]` whenever either integer state changes. Operations
are `+`, `-`, `*` and `/`. Division displays up to two decimal places or
`—` for a zero denominator. Call the returned function to unsubscribe.

```python
people = nk.slider("People", 0, 30, value=8)
portions = nk.slider("Portions each", 0, 10, value=3)
total = nk.State("")
detach = nk.bind_formula(total, "Total portions", "*", people, portions)
nk.text(total)
```

`nk.bind_text(output, template, *sources)` updates a `State[str]` immediately
and whenever a source changes. Use `{1}` for the first source, `{2}` for the
second, and so on. Include every source at least once. Substitutions are
literal, trimmed and never evaluated. Blank values display `—`. Call the
returned function to unsubscribe.

```python
name = nk.text_input("Name")
seats = nk.slider("Seats", 1, 10, value=2)
summary = nk.State("")
detach = nk.bind_text(summary, "{1} · Seats: {2}", name, seats)
nk.text(summary)
```

The six input helpers return a `State` with two-way updates. Call `get()`,
`set(value)` or `reset()` on it. Invalid Python values raise `ValueError`
before the state changes. Use nonblank labels. See the [examples](studio.md).

* `date_input(label, value="") -> State[str]` uses a browser calendar and
  returns a date in `YYYY-MM-DD` form or `""` when cleared. No timezone conversion.
  See the [cash flow example](finance.md).
* `text_input(label, value="", *, max_length=256, multiline=False) -> State[str]`
  accepts 1–4096 as the maximum length. Preserves whitespace.
* `checkbox(label, value=False)` and `switch(label, value=False)` return
  `State[bool]`. The initial value must be a boolean.
* `select(label, options, *, value=None) -> State[str]`: 1–200 unique,
  nonblank strings. Defaults to the first option.
* `slider(label, minimum, maximum, *, value=None, step=1) -> State[int]`
  uses inclusive integer bounds. The positive step must divide the range
  evenly. Defaults to the minimum. Set only values aligned with the step.
* `progress(label, percent: State[int])` displays a labeled bar. Supply an
  integer from 0 to 100. It does not start a background task.
* `badge(value: str | State[str])` displays a compact plain-text label.
* `with expander(label, opened=False):` groups collapsible content. Children
  mount once and keep their values while the section is closed.

## Layout, forms and appearance

* Context managers `row()`, `column()`, `grid(columns=2)` and `card(label="", *, responsive=False)`
  compose nested containers. Grids have 1–6 columns, one at ≤700 px.
  With `responsive=True`, a grid directly inside the card also stacks when
  the card's content width is 420 px or less, even on a wide screen.
  Builder exports can override this automatic stacking with `BlockStyle`
  fields `phone_columns` and `tablet_columns` (0 for auto, 1–3 explicit).
  `card_gap` and `card_padding` accept 0–48 px, or -1 for theme defaults.
* `sidebar(label="Menu")` adds a page drawer with a toggle; use once per page.
* `with tabs("A", "B") as view:` expects exactly one `with view.panel(name):`
  per distinct name. All panels are built on mount.
* `with modal(label) as dialog:` creates a closed dialog. Pass `dialog.open`
  or `dialog.close` to a button. A Close button is provided automatically.

* `Theme(mode="light", primary="#24262b", radius=20, gap=22)` accepts
  light, dark or system; a six-digit hex color; 0–40 px radius and 4–48 px gap.
  Invalid settings raise `ValueError`. Choose a primary color with white-text contrast.
  Additional keywords: `width` (320–1600 px), `font` (`system`, `sans`,
  `serif`, `mono`), `density` (`compact`, `regular`, `spacious`),
  `background`, `surface`, `ink` (optional `#RRGGBB` overrides for both modes).
  `theme.to_json()` returns a string. `Theme.from_json(data: str)` validates
  an object up to 4096 characters long, applies defaults for omitted keys,
  and rejects unknown or duplicate keys and invalid values with `ValueError`.
* `choice(options: list[str]) -> State[str]` selects the first option.
  Provide a non-empty list of unique labels.
* `Field(label, required=True, max_length=256, validate=None, *, hint="", default="", min_length=0, kind="text", options=(), visible_when=None, required_when=None)`
  accepts `text`, `email`, `number`, `select`, `date`, `checkbox`, `switch`
  or `textarea`. Maximum length 1–4096; minimum
  length 0 through the maximum. A custom synchronous validator returns
  a message or `None` and runs after the built-in checks on non-empty input,
  including a non-empty default at construction. Lengths count Unicode code
  points. Hints allow 120 printable characters, defaults 160.
  Only `select` takes a non-empty `options` tuple (1–24 distinct labels,
  at most 80 characters each). Use an exact option for a non-empty default.
  Dates use `YYYY-MM-DD`. Both boolean controls return `"true"` or `"false"`;
  an empty default means off. A required boolean accepts either state.
  Text areas normalize CRLF and CR to LF.
  Each condition is a pair `(position, value)` referencing an earlier field
  in insertion order, starting at 1. Match an exact option or `"true"` / `"false"`.
  `required_when` overrides `required`. A hidden source never matches.
  Hidden fields retain their local values but are not validated or passed to
  `on_submit`. Visibility is not an access control mechanism.
* `form(fields: dict[str, Field], on_submit, *, label="Submit", clear_on_success=False)` delivers
  trimmed string values keyed by field name to a sync or async callback.
  An invalid submission shows the first error. Enter submits from single-line
  text, email and number inputs. In a text area it inserts a line break.
  With `clear_on_success=True`, controls return to their defaults after the
  callback completes successfully. Edit a field to enable the next submission.
  A failed submission preserves the input.

## Data

* `neskit.dataset.Dataset(columns, sums=(), *, report=None)` holds a page-local snapshot.
  Declare each `Sum(group, value, top=False)` at construction. Use
  `dataset.table()` for CSV/JSON import, search, sorting and export;
  `dataset.chart(spec)` displays a declared projection. `dataset.load(rows)`
  validates the entire snapshot before changing the displayed results.
  [Linked chart example](builder.md#linked).
* `neskit.dataset.Report(category="", day="", amount="", flow="", sample=False)`
  maps optional columns to shared filters and metrics. `dataset.rows` holds
  the import; `dataset.view` holds all matches. `dataset.filter(category="",
  start="", end="", search="")` replaces the selection. Dates are inclusive
  ISO strings. [Financial report](builder.md#report).

* `derived(compute: Callable[[], T], *sources: State) -> State[T]` evaluates
  now and when any listed source changes. No change tracking across `await`.
* `read_csv(data: bytes) -> list[dict[str, str]]` accepts UTF-8 with optional
  BOM, comma separators, a unique header and 1–5,000 rectangular data rows.
  Limit: 512,000 bytes, 32 columns, 64 characters per header, 256 per cell.
  Invalid input raises `ValueError`.
* `csv_upload(target: State[T], parse: Callable[[Rows], T])` offloads CSV
  decoding to a thread, then runs the short application parser on the UI
  loop. Reject with `ValueError`. Files are not saved under user-supplied names.
* `records(source) -> Records` normalizes mapping rows, a mapping of equal-length
  column lists, or a Pandas/Polars DataFrame. Frame shapes are checked before
  conversion. Nested values, inconsistent keys and nonfinite numbers are rejected.
  Dates become ISO strings. Pandas missing values become `None`. Limits: 5,000
  rows, 32 columns, 256 characters per text value and 2 MB of cell text.
* `read_json(data: bytes)` accepts flat records or lists by column; duplicate
  JSON keys are errors. `read_xlsx(data: bytes)` needs the `xlsx` extra.
  Provide one worksheet, text headers and no formulas or error cells. ZIP limits
  are 100 entries and 8 MB total uncompressed. Both readers accept ≤512,000 bytes.
* `data_upload(target: State[Records], *, xlsx=False, required=())` selects
  the parser by extension, validates data and required headers, and replaces
  the target only on successful non-empty input. CSV cells remain strings.
* `table(rows, columns, *, page_size=10, searchable=False, sortable=False, exports=(), on_edit=None)`
  takes a `State` containing tabular data. Only the current 1–50 row slice
  and 1–32 requested columns are rendered. Search matches case-insensitive
  substrings across visible fields. Sort handles numeric strings numerically
  and puts missing values last. Advanced options use a bounded `records`
  snapshot. Plain list pagination can slice a larger server-side list directly.
  Supply a synchronous `on_edit(row)` callback to add an Edit button per row.
  It receives a shallow copy of the full server-side row, including undisplayed
  keys. Old button events are ignored after a redraw. See the [CRM example](storage.md).
* `neskit.storage.Collection` provides [persistent local records](storage.md#collection-api).
* `export_data(source, format="csv", *, columns=None) -> bytes` supports `csv`,
  `json` and optional `xlsx`. Output limit: 1 MB. CSV quotes all fields and
  prefixes potential formula strings with an apostrophe. XLSX writes strings
  as text. Use JSON for exact text interchange. Table export buttons download
  all matching rows in current sort order, restricted to configured columns.
* `chart(data, *, kind="bar")` expects a `State` of up to 100 category/value
  pairs. Pass `"line"` for a line chart. Labels are at most 80 characters,
  numeric values must be finite and within ±1e100. Other input raises `ValueError`.

## Background work

`task(label, work, *, invalidate_on=())` starts one asynchronous operation
per instance. `await work(progress)` returns a display string. Call
`progress(fraction)` on the UI loop with a number in [0, 1]. Errors show
`Task failed`. Cancellation resets progress. Changes to any `State` in
`invalidate_on` invalidate a previous result and request cancellation.
Final client deletion cancels active work. No persistence or retries.
