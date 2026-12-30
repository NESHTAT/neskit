# Changelog

## 0.1.0a79 · Python starters

- Suggest available names in Workspace and template previews, preserve custom names across template changes and focus Start after creation.
- Submit from the name field with Enter and correct conflicts inline.
- Reset the starter counter with `State.reset()`.

## 0.1.0a78 · Backup verification

- Validate a backup without restoring it using `neskit check-backup FILE [--json]`.
- Exercise restore, launch and re-export of a project with history and SQLite in the installed-wheel smoke test.

## 0.1.0a77 · Workspace favorites

- Star projects across restarts and combine Favorites, Recent, search and live status filters.

## 0.1.0a76 · Recent projects

- Filter and search the five most recent successful launches and Builder opens. Store names in the Workspace folder across restarts.
- Keep the action sequence and step controls up to date when removing steps in Builder.

## 0.1.0a75 · From save to start

- Show project naming rules and inline save errors in Builder. Focus Start on the newly created Workspace card without starting a process automatically.

## 0.1.0a74 · First app shortcuts

- Jump from the reading tracker guide to the counter, back to the steps and into the generated Python on mobile or with a keyboard.

## 0.1.0a73 · Conditional form fields

- Show or require follow-up fields based on earlier answers in forms without SQLite storage.
- Export field conditions to Python and save `neskit/37` drafts.

## 0.1.0a72 · More form controls

- Add dropdowns, dates, checkboxes, switches and multiline text to visual forms and `nk.Field`.
- Preserve line breaks in SQLite text, charts and backups. New drafts use `neskit/36`.

## 0.1.0a71 · Save forms to SQLite

- Map form fields to a same-page SQLite table, preview with test records and reset to defaults after a successful insert.
- Save `neskit/35` drafts. Earlier forms stay validation-only unless explicitly linked.

## 0.1.0a70 · Visual forms

- Configure form fields, hints, defaults and built-in validation on the canvas and export to `nk.form`.
- Save `neskit/34` drafts while retaining support for older projects.

## 0.1.0a69 · Table relationships

- Inspect SQLite relationships across pages in Data manager and choose a parent display field without changing record IDs.
- Save `neskit/33` drafts and open earlier projects with their original display settings.

## 0.1.0a68 · Duplicate handling for SQLite imports

- Preview matches by key field when importing CSV or Excel. Skip existing records or update them in place. Appending all rows remains the default.

## 0.1.0a67 · Import SQLite records

- Map CSV and Excel columns to standalone table fields in Data manager.
- Check every row, preview the first five and append the batch in one transaction.

## 0.1.0a66 · Data manager

- Browse SQLite tables across pages, create a table on the active page and edit its fields.
- Open saved project records inside Builder. The canvas keeps its temporary test data separate.

## 0.1.0a65 · My themes

- Save up to 48 theme snapshots per Workspace, search the gallery and apply a copy across project pages.
- Download individual themes as JSON and preview validated imports from another Workspace or Studio.

## 0.1.0a64 · Builder theme designer

- Preview project colors, typography, spacing, corners and width on the canvas. Check text and button contrast before applying.
- Apply one theme across pages, undo changes and export `nk.Theme` in Python. Save `neskit/32` drafts and open older projects.

## 0.1.0a63 · Field change events

- Run a button's actions automatically when a field changes, with the same conditions and fallback as a manual click.
- Add `State.on_change()` for synchronous, detachable callbacks. Skip initial and repeated values.
- Reject circular or excessive event chains. Save `neskit/31` drafts and read earlier formats.

## 0.1.0a62 · Compound button conditions

- Combine up to four checks with AND or OR. Compare numbers, text and dropdown selections with constants or other fields.
- Preserve both operands in Python exports, copied components and `neskit/30` drafts. Earlier drafts still open.

## 0.1.0a61 · Conditional button actions

- Choose a text input, checkbox or switch and run one of two action sequences on click.
- Keep both branches in exported Python, copied components and `neskit/29` drafts. Earlier drafts still open.

## 0.1.0a60 · Button event editor

- Preview the click sequence as you edit a button, including targets, amounts and the final message.
- Duplicate and reorder additional steps without re-entering their settings.

## 0.1.0a59 · Component gallery

- Browse saved components as cards, search block labels and types, and filter by category.
- Share individual components as JSON and import single-page layouts under a new name.

## 0.1.0a58 · My components

- Save self-contained selections and cards in a shared local Workspace library.
- Insert independent copies with remapped references and undo each insertion in one step.

## 0.1.0a57 · Project layers

- Save layer preferences per page in Workspace, with conflict checks across tabs.
- Collapse containers in Layers and search by name, label or component type.

## 0.1.0a56 · Editor layers

- Name, hide and lock layers while editing a page. Container locks also protect their children.
- Keep editor-only controls out of saved drafts, Python exports and full-width previews.

## 0.1.0a55 · Canvas guides

- Enable optional resize guides with 5% width and 8 px height steps. Hold Alt to bypass snapping.
- Drop components into gaps using the nearest block edge as the insertion point.

## 0.1.0a54 · Container layout

- Preview and export grid gaps, card padding and phone/tablet column counts.
- Keep automatic stacking by default. Save drafts in `neskit/28` and read older layouts.

## 0.1.0a53 · Group in container

- Wrap selected page blocks in a card while preserving order and references.
- Ungroup a card and keep its contents selected. Each operation takes one Undo.

## 0.1.0a52 · Group clipboard

- Copy, paste or duplicate selected blocks on the same page, including container children.
- Remap internal references to the copies and keep external links attached to the original blocks.

## 0.1.0a51 · Multi-selection

- Select sibling blocks with Shift-click or the layout list. Drag or move them together without changing their relative order or links.
- Apply width and alignment to the selection for the active device. Each operation is a single undo step.

## 0.1.0a50 · Device layouts

- Customize block width and position in phone and tablet previews or inherit the desktop layout.
- Switch previews without resetting inputs. Export responsive styles in Python and save `neskit/27` drafts.

## 0.1.0a49 · Quick sizing

- Preview five common widths and switch back to automatic height in Properties.
- Keep pending style edits when resizing on the canvas. Apply or discard the changes together.

## 0.1.0a48 · Canvas sizing

- Resize minimum height with a bottom handle or the inspector. See dimensions while dragging and cancel with Escape.
- Preserve minimum height in Python and `neskit/26` drafts. Older styles retain their generated source.

## 0.1.0a47 · Pottery workshop

- Try a bilingual calculator on the documentation site and download its editable draft or Python app.
- Open the same layout in Builder under the new Formulas filter.

## 0.1.0a46 · Button sequences

- Run up to five ordered value and visibility actions on one click, with an optional confirmation message. Navigation remains a single action.
- Export a named Python callback. New draft format: `neskit/25`.

## 0.1.0a45 · Visual formulas

- Choose two numeric controls and an arithmetic operation in Builder. Division by zero shows `—` until the denominator changes.
- Export the calculation with `nk.bind_formula`. New draft format: `neskit/24`.

## 0.1.0a44 · Live text

- Insert values from several controls into one text block. Repeated placeholders share a field; empty values display an em dash.
- Export the same bindings with `nk.bind_text`. New draft format: `neskit/23`.

## 0.1.0a43 · Conditional visibility

- Show blocks and cards based on a switch, checkbox or trimmed text input. Conditions follow their controls through reordering and duplication.
- Reject cycles and competing visibility buttons. Export subscriptions as Python. New draft format: `neskit/22`.

## 0.1.0a42 · Button events

- Show, hide or toggle a block or container. Preview the initial hidden state and reset visibility independently of field values.
- Navigate between project pages with action buttons and `app.navigate(path)`. Route edits update buttons. New draft format: `neskit/21`.

## 0.1.0a41 · Builder containers

- Group components in responsive cards with one to three columns. Move blocks into and out of cards, duplicate connected groups or ungroup without losing children.
- Export as `nk.card` and `nk.grid`. Draft format `neskit/20` accepts earlier layouts.

## 0.1.0a40 · Live block styling

- Preview, discard, copy and paste styles in Builder. Choose block placement, text alignment, font weight, border color and corner radius.
- Draft format `neskit/19` preserves earlier generated Python for unchanged styles.

## 0.1.0a39 · First app

- Start with a guided reading counter, a blank canvas or a Builder layout.
- Preview the generated Python and continue in the full editor.
- Workspace children no longer inherit the launcher's internal NiceGUI address.

## 0.1.0a38 · Operating expenses

- Profit desk adds dated expenses, a category breakdown and daily net profit exports.
- Financial reports cover all customers and orders in the collection, including expense-only days. Restoring expenses requires a38 or later.

## 0.1.0a37 · Profit desk

- Capture unit cost at checkout and reverse the original cost on returns.
- Compare gross profit with net sales and export daily cost, margin and return on cost.
- Builder format `neskit/18` adds an optional cost field. Earlier carts keep their collections.

## 0.1.0a36 · Sales dashboard

- Order cart now shows daily net sales, discounts, refunds and top products by net units.
- Inclusive UTC dates filter activity for the latest 500 orders in the customer selection. Export daily totals as CSV or JSON.

## 0.1.0a35 · Discounts and returns

- Whole-order percentage discounts, partial stock returns, per-return amounts and customer-filtered sales totals.
- Preserve existing cart records. New discounted and partially returned records require a35 or later.

## 0.1.0a34 · Order cart

- Post up to 20 distinct products, snapshot unit prices and calculate totals in integer hundredths.
- Cancel a priced order once, returning all items in one transaction. Reconcile linked returns in backups.
- Draft `neskit/17` adds the optional product price field. Unpriced order tables retain their previous behavior.

## 0.1.0a33 · Sales desk

- Post single-product customer orders with an atomic stock deduction and journal entry.
- Configure **Deduct from stock** in Builder (`neskit/16`, `catalog_uid`). Posted orders are read-only.
- Verify linked movements when creating and restoring backups.

## 0.1.0a32 · Stock ledger

- Optional SQLite balance field (`neskit/15`), receipt and sale forms, movement history and stock chart.
- Atomic journal writes, stale revision checks, non-negative balances and backup reconciliation.

## 0.1.0a31 · Linked records

- Clients and orders layout, parent selection, filtering and deletion protection.
- Draft format `neskit/14` adds `parent_uid`. Existing independent tables retain their storage identity.
- Workspace template cards no longer show diagonal arrows.

## 0.1.0a30 · Russian Workspace

* Add browser language detection and RU / EN selection in Workspace and
  the layout gallery. Localize Builder controls, example designs and the
  layout assistant. Support `nk.App(..., language="ru")` for built-in table
  controls. Store the app language in `neskit/13`; older drafts default to English.

## 0.1.0a29 · Builder backups

* Back up a stopped Builder project's designs, revision dates, port and
  SQLite records to `.nkbackup`. Restore into a new project without
  importing executable files or replacing the original.

## 0.1.0a28 · Keyboard navigation

* Jump between Builder actions and preview. Preserve focus when switching
  preview pages and when Workspace updates project status.
* Focus section headings on Workspace navigation and the first field when
  opening Builder project creation and record forms.

## 0.1.0a27 · Local candidate checks

* Include third-party notices with the wheel. Exclude local benchmark outputs
  and research screenshots from source archives. Verify the bundled CSV fixture.
* Record installed package licenses and NiceGUI frontend file hashes in
  `dist/review/`. Add a reproducible local pilot exercise.

## 0.1.0a26 · Linked pages

* Connect bar charts to a SQLite table on another page. Refresh all linked
  charts for one source together in exported apps. Protect referenced sources.
* Add Order insights and a Linked pages gallery filter. Save designs in
  `neskit/12` and import drafts from versions 1–11.

## 0.1.0a25 · Builder layouts

* Search and filter eight editable layouts in Workspace. Open a preview
  or download the draft without creating a project.
* Add two-page Inventory desk, Client desk and Budget planner examples.

## 0.1.0a24 · Studio pulse

* Add `nk.pixel_banner` and `nk.animated_metric` to Python and Builder,
  with browser-local animation and reduced-motion support.
* Try Studio pulse from the editor or layout assistant. Export linked
  actions and charts to Python or `neskit/11`. Import versions 1–10.

## 0.1.0a23 · Builder design and motion

* Restyled the editor and put the live canvas first on small screens.
* Added per-block entrance effects, duration and replay. Respect reduced
  motion and preserve settings in Python exports and `neskit/10` drafts.
  Drafts from `neskit/1` through `neskit/9` can still be imported.

## 0.1.0a22 · Layout assistant

* Preview a proposed page in Builder, append its blocks or replace the active
  page. Keep linked controls and tables, undo changes and export Python.
* Choose local keyword templates or explicitly request a structured layout
  from a configured Chat Completions model. No model is required at runtime
  for exported pages.

## 0.1.0a21 · API tables

* Refresh tables and linked charts from named GET endpoints or the offline
  API sales example. Select a JSON array path and columns in Builder.
* Keep credentials on the server and preserve previous results on failed
  refresh. Draft v9 supports v1–v8 imports and exports runnable Python.

## 0.1.0a20 · Visual click actions

* Connect Action buttons to sliders, progress controls and counters. Add,
  subtract, set or reset a value and update linked charts in preview and Python.
* Load Sales actions in Builder. Draft v8 accepts v1–v7 projects.
* Try the interactive layout editor and download Python from the documentation homepage.

## 0.1.0a19 · SQLite in Builder

* Configure typed fields visually and try the Order book layout.
* Add, edit and delete records, check revisions and chart the latest 500 rows.
  Preview rows are temporary. Running apps use SQLite beside the script.
* Read v1–v6 designs and store field definitions in v7.

## 0.1.0a18 · Multi-page projects

* Add, rename, duplicate, reorder and remove pages. Preview navigation and
  export all routes in one app. Page layouts share a theme and project history.
* Set optional navigation labels with `@app.page("/plan", label="Sales plan")`.
* Read v1–v5 designs and save pages in v6.

## 0.1.0a17 · Canvas editing

* Insert, reorder and resize blocks directly on the preview. Select a block
  for properties, keyboard commands and context actions.
* Export width, padding, colors and text size in Python and v5 designs.
  Import v1–v4 drafts and retain the original in project history.

## 0.1.0a16 · Project history and editor layout

* Reopen saved Builder projects, compare Python, optionally autosave applied
  changes and restore prior designs as new revisions.
* Detect stale tabs and manual code edits. Save a separate copy or export
  the generated project as a portable ZIP.
* Search components and preview desktop, tablet and phone widths.

## 0.1.0a15 · Shared reports

* Filter a dataset by category, inclusive date range and search. KPI cards,
  linked charts and CSV/JSON exports use the same selection across all pages.
* Open **Finance dashboard** in Builder for an editable USD report with a
  synthetic ledger. Draft v4 stores report settings and accepts v1–v3.

## 0.1.0a14 · Connected data and motion

* Link a table and a chart with `neskit.dataset.Dataset` and `Sum`. Validate
  grouped imports, keep previous data on failure and explicitly opt into Top 100.
* Builder drafts use stable IDs and retain compatibility with v1 and v2.
* Shared short transitions for the docs, Workspace, Studio and SDK respect
  the operating system's reduced-motion preference.

## 0.1.0a13 · Connected layouts

* Drag blocks into place, choose one to three columns and apply Studio presets.
* Link a chart to a numeric control and add searchable CSV/JSON tables.
  Drafts retain layout, theme and links. The builder still reads v1 drafts.

## 0.1.0a12 · App builder

* Added a visual single-page app editor in Workspace and Studio with twelve
  block types, live previews, undo/redo, JSON drafts and Python export.
* Workspace can save the generated app and its draft as a new project.

## 0.1.0a11 · Live previews

* Try any starter in Workspace, inspect or download its source, then create
  a project from the preview.
* Added `App(navigation=False)` for apps with custom page links.

## 0.1.0a10 · Workspace

* Added `neskit workspace` with a searchable project list, ten starters,
  per-project ports, start/stop controls and live logs.

## 0.1.0a9 · Cash flow

* Added `date_input` and the `finance` starter with date and category filters,
  exact cent totals, a spending chart, CSV/JSON import and filtered export.

## 0.1.0a8 · Local data applications

* Added asynchronous `neskit.storage.Collection` for flat SQLite records with
  revision checks, `table(on_edit=...)` and the `crm` starter.
* Added the custom documentation theme, component playgrounds and API catalog.

## 0.1.0a7 · Theme studio and reactive controls

* Added `neskit studio`, four presets, live preview, contrast estimates,
  runnable Python downloads and validated theme JSON import/export.
* Added `text_input`, `select`, `slider`, `checkbox`, `switch`, `progress`,
  `badge` and `expander`.
* Added the `estimate` and `checklist` templates to the CLI and gallery.

## 0.1.0a6 · Neskit preview

* **Breaking rename:** `neshtat-openkit` (distribution and CLI) and
  `neshtat_openkit` (module) become `neskit`. Use `import neskit as nk`.
  Rename `OPENKIT_*` variables to `NESKIT_*` and the audit logger to
  `neskit.audit`. See [migration steps](docs/quickstart.md#migrate-from-the-earlier-preview).
* Added `neskit.__version__`, a `py.typed` marker and artifact consistency checks.
* Extended reconnection testing and added a configurable session load duration.

## 0.1.0a5 · Local security and performance preview

* Bound idle session retention to 128 by default, configurable with
  `max_idle_sessions`. Empty sessions are discarded on final client deletion.
* Added framing, resource and referrer policies, keyboard focus rings,
  reduced-motion styles and current-page navigation semantics.
* Added paired-tab load and memory checks plus reproducible dependency
  inventories for the base wheel and runtime extras.

## 0.1.0a4 · Developer experience and website preview

* Added `gallery`, `templates` and `create --template` with six single-file
  applications bundled in the wheel.
* Added syntax-only `check`, optional dependency reporting and `doctor --json`.
* Added a searchable static gallery with Python downloads generated from
  the same starter files, homepage previews and a Russian walkthrough.

## 0.1.0a3 · AI Native preview

* Added `@app.chat`, named model selection, session history, regeneration,
  clipboard copy, rendered Markdown, code highlighting, sources and token counts.
* Added Chat Completions presets, strict structured results and tool proposals.
* Added single-use, client-bound approvals with policy checks and audit events.
* Added offline examples and loopback HTTP/SSE integration tests.

## 0.1.0a2 · Framework Core preview

* Added browser-scoped `session_state` with client cleanup and idle expiry.
* Added `row`, `column`, `grid`, `card`, `sidebar`, `tabs` and `modal`;
  extended theme tokens for density, fonts, colors and content width.
* Added server-side table search and sorting, projected CSV/JSON/XLSX
  downloads, JSON and spreadsheet uploads, and optional DataFrame adapters.
* Added `examples/workspace.py` and `examples/imports.py`. For optional
  integrations install `.[data,xlsx]`. Existing `State` cells stay page-local.

## 0.1.0a1 · local preview

* Added explicit derived state, choice, forms, chart, server-paged table,
  bounded CSV uploads, async progress and cancellation, and theme settings.
* Added the `neshtat-openkit` CLI, including Python-file reload.
* Added browser isolation, reconnect, task, upload and CLI checks; published
  nothing externally. The source checkout includes Material documentation.
* Incoming WebSocket messages and HTTP POST bodies now have size limits.

## 0.1.0a0 · prototype

* NiceGUI-backed counter, sales dashboard and streaming chat; optional
  OpenAI-compatible adapter. Comparative research and initial benchmarks.
