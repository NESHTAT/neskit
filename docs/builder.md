# App builder

Build a Python app with up to eight pages and export it as one `app.py`.
Run `neskit workspace --open` and choose **Builder**. You can also open
**App builder** from `neskit studio --open` for a file-only workflow.

## Pottery workshop { #workshop }

How much clay does the group need? Move either slider or choose **Large group**
to change both values and reveal a live checklist.

<!-- workshop -->

Download the original 8 × 3 example. Open `draft.json` with **Load draft**
in Builder or run `neskit dev app.py`. The same example is available in
**Builder layouts → Formulas**.

## Group components in a container

1. Choose **Blank canvas → Container**. Name the card `Weekly plan`, set
   **Inner columns** to `2` and click **Add block**.
2. Drag **Counter** into the empty card. To add a block without dragging,
   click **Action button**, choose `Weekly plan` under **Place in** and
   select the counter as the target. Click **Add block** and try the button.
3. Select the card heading and choose **Edit container** to change its
   label or column count. Select a child and choose **Move to page** to
   take it out of the card. The action stays connected to its target.

Containers occupy one page grid cell. Their own one to three columns
collapse to one on narrow screens and in cards with 420 px or less of
content width. Each container and child counts toward the 24-block limit.
Containers cannot contain other containers.

**Duplicate** copies the entire group and reconnects internal actions and
charts to the new blocks. It copies layout, not stored records. Removing
a container keeps its children on the page. Exported Python uses `nk.card`
and `nk.grid`. Drafts saved in `neskit/37` require a73 or later. Older drafts still open.

```python
with nk.card("Weekly plan", responsive=True):
    with nk.grid(2):
        nk.text_input("Project")
        nk.checkbox("Approved")
```

## Visual forms { #visual-forms }

Add **Form** and name it “Workshop registration”. Configure up to eight
fields with distinct labels. For example, require a name of at least two
characters, add an optional email address, then add a number called Seats
with a default of `2`. Give each field a hint if needed. Set the button
and confirmation text, then apply the changes.

Try submitting a blank name on the canvas. The first invalid field receives
focus. Correct it and press Enter. Empty optional fields skip validation.
Number checks accept signed decimal numbers without exponents, not just
whole numbers. Email validation checks the format, not delivery.

With **Do not save** selected, the local Python server validates the values and shows a confirmation.
It does not save submissions or forward them to another service. Defaults
are part of the project and exported code; use example values only.
To process submissions yourself, edit the `submit_…` callback in a separate
copy of the exported Python app. `nk.form` passes trimmed strings keyed
by position (`field_1`, `field_2`, …).

## More form fields { #form-fields }

In **Form**, choose **Field type** for each field. For a workshop booking,
try these five controls:

| Field | Example | SQLite column type |
|---|---|---|
| Select | One option per line: Clay, then Glaze | `text` |
| Date | A real calendar date such as `2028-02-29` | `date` |
| Checkbox | Bring tools | `boolean` |
| Switch | Send a reminder | `boolean` |
| Multiline text | Notes with line breaks | `text` |

Use 1–24 distinct options of up to 80 characters each. A comma inside an
option is part of the label. An unchecked box or switch saves `false`, even
when required. Do not use this as a mandatory consent check. In notes, Enter
starts a new line. Outer whitespace is trimmed; internal line breaks remain.
Submit with the form button. The SQLite text limit is
80 characters including line breaks.

## Conditional fields { #conditional-fields }

Use **Do not save** for a questionnaire. Add a switch called “Reply requested”
and an email input called “Address”. Under **Show if** select
`1 · Reply requested = true`. Leave the address required: submitting with the switch off now skips
the field, while switching it on requires a valid address.

To keep an input visible but make it mandatory only for some answers,
use **Require if** instead. This replaces the static Required setting.
Both rules can reference an earlier
select, checkbox or switch. A hidden field cannot activate another rule.
Hiding an answer keeps it in the current form but excludes it from submission.
SQLite forms still need a value for every column and cannot use these rules.

## Save forms to SQLite { #form-records }

1. Add a **SQLite table** named Bookings with `Name:text` and `Seats:integer`.
   Use an independent table on the same page, without a parent, stock tracking
   or a catalog.
2. Add a **Form** with two required fields, Guest and Places. Set Places to
   Number with a default of `2`. Under **Save to table**, select Bookings.
   Check **Table column** for each field: Guest maps to Name, Places to Seats.
   Map every column once. The exported callback now receives column names
   as keys instead of `field_1`, `field_2`.
3. Try `1.5` for Places. The integer column rejects it without clearing
   the form. Enter `3` instead. A new row appears and the fields return
   to their defaults. **On the canvas these are test rows only.**
4. Save the project and run the app. Each successful submission appends
   one row to `app.sqlite3`. Open the table in **Data manager** to check it.
   Edit a field to enable the next submission. There is no deduplication
   across separate submissions.

Table rules still apply: text is limited to 80 characters including line breaks,
integers to 14 digits, dates use `YYYY-MM-DD`. Boolean columns also accept
a text field with `true`/`false`, `1`/`0` or `да`/`нет`. To remove the
table or rename a mapped column, first switch the form to **Do not save**.

## Visual formulas

Add two sliders: **People** (8) and **Portions each** (3). Add **Formula**,
label it **Total portions** and choose **× Multiply**. The result starts at
24 and updates as you move either slider. Use the same input twice to square it.

Choose sliders, progress controls or counters on the current page. For
subtraction and division, the first field is the left operand. Division
by zero shows `—` until the second field becomes nonzero.

## Live text

Add a text input for a name and a slider for seats. Add **Text**, then
choose both controls in order under **Insert value**. Edit the label to
`{1} · Seats: {2}`. Change either control in the preview to see the summary
update. A blank name appears as `—`.

Repeat a placeholder to display a value twice. Remove all occurrences to
unlink a field when you save the block. Only controls on this page are
available. Exported apps use `nk.bind_text`.

## Conditional visibility

1. On a blank canvas add **Text input** with the label `Project name`.
2. Add **Text** with the label `Enter a name`. In **Show when**, choose
   `1 · Project name — empty`. Add another block for the `filled` case.
3. Type a name in the preview. The hint disappears and the second block
   appears. Clearing the field or typing only spaces restores the hint.

To reveal a group, add a **Switch** or **Checkbox** outside the container.
Edit the container and choose the control's `on` or `off` condition.
Hidden blocks remain in the outline. Edit one there and select **Always**
to clear its condition. Hiding a field keeps its value, so other rules
still use that value. Each block accepts one condition on the same page.
A visibility button and a condition cannot control the same target.

Export uses `State.subscribe` to apply the initial value and subsequent
changes. Visibility is a display rule, not validation or access control.

## Conditional actions

1. Add a **Text input** named `Name` and a **Text** block saying `Booking confirmed`.
2. Add an **Action button**. Under **If**, choose `Name — filled`. Under **Then**,
   select **Show block**, target the confirmation and enable **Start with target hidden**.
3. Under **Else**, click **Add else step**, choose **Hide block** and target
   the same confirmation. Enter `Please enter your name` as the **Else message**.
4. Click the button with an empty field, then with a name. Clear it and click
   again to hide the previous confirmation. Spaces alone count as empty.

The button checks the selected fields on the same page once per
click. Only the matching branch runs. **Else** accepts up to four steps and
an optional message. Leave it empty to do nothing. Selecting **Always** and
applying removes the condition and fallback. Navigation is unconditional.

## Compound conditions

Try a booking counter that only advances when a name is present and a place is available.

1. Add a **Text input** `Name`, a **Slider** `Places` starting at 2 and a **Counter** `Booked` starting at 0.
2. Add an **Action button**. Under **If**, choose `Name — filled`. Click **Add condition** and keep **AND**.
3. Choose `Booked — compare`, **Comparison** `<` and **Compare with** `Places`.
4. Under **Then**, add 1 to `Booked`. Set **Else message** to `Check the name and available places`.
5. Enter a name and click three times. The counter stops at 2. Increase `Places` and try again.

Use **AND** to require all checks or **OR** to accept any one. One group holds
up to four checks. Numbers support `==`, `!=`, `<`, `<=`, `>` and `>=`.
Compare against another numeric field or a whole number from 0 to 999999999.
Text inputs and dropdowns support exact `==` and `!=` comparisons with another
text field, dropdown or a constant of up to 160 characters. Case and spaces
matter. Only the filled/empty checks ignore surrounding whitespace.

## Field events { #field-events }

To check a name as someone types, edit the button from
[Conditional actions](#conditional-actions). Under **Also run on change**
choose `Name`. Clear the **Else message** to keep the feedback inline.
Typing a name now shows the confirmation. Clearing it hides the confirmation.
The button still works. Choose **Click only** to disable automatic actions.

Each button can watch one text field, date, dropdown, checkbox, switch,
slider, progress bar, counter or animated metric on its page. Each distinct
value, including each text edit or a change made by another action, runs the
same conditions and steps as a click. Opening the page does not run them.
Navigation remains click-only. Builder rejects cycles in either branch
and chains that could cause more than 128 automatic runs per field change.

The exported Python uses `State.on_change()`:

```python
name = nk.text_input("Name")
status = nk.State("Enter a name")
nk.text(status)
detach = name.on_change(lambda: status.set("Ready" if name.get().strip() else "Enter a name"))
```

## Button events

**Click sequence** shows the actions, targets, amounts and final message
as you edit. The main action stays first. Use **Move step up**, **Move step
down** or **Duplicate step** on any additional step. A copy appears directly
after the original. For example, setting a counter to 5 and then adding 3
gives 8. Swap those two steps and the result is 5.

To prepare a workshop in one click, add two sliders and a text reminder.
Add an **Action button**, choose **Show block**, select the reminder and
enable **Start with target hidden**. Click **Add step** twice. Set the first
slider to 8 and the second to 3 using **Set value**. Enter `Workshop ready`
under **Message after actions**. The steps run from top to bottom before
the confirmation appears.

Each button supports one main action and up to four additional steps.
Navigation is a separate single action. Use **Remove step** to delete
an extra action before removing its target.

Add a text input and choose **Action button → On click → Toggle visibility**.
Choose the input under **Target block**, enable **Start with target hidden**
and click **Add block**. Click the button, enter a name, hide the field and
show it again. Its value stays intact. To control a whole group, target its
container and keep the button outside it.

Use **Show block** and **Hide block** for separate controls. If any button
requests a hidden start, the target starts hidden. **Reset visibility** in
the editor restores that starting state without clearing inputs.

Add another page to enable **Open page**. Choose a **Destination page**.
Changing its path updates existing buttons. Reassign or remove those buttons
before deleting the page. Navigating away and back rebuilds local controls.
Hiding a block changes presentation only; it does not restrict access to data.

## Profit desk

Add a client and receive 10 units of a product priced at `10.00` with
unit cost `6.00`. Sell three at 10% off and return one. Open **Orders →
Sales dashboard**. Net sales are `18.00`, cost of sales `12.00` and gross
profit `6.00`. Gross margin divides profit by net sales (`33.33%`).
Return on cost divides profit by cost of sales (`50.00%`). A non-positive
denominator displays `—`. Period ratios use totals, not daily averages.

The order stores the unit cost at checkout. Returns reverse that cost on
their UTC posting date. This is gross profit before overhead and taxes.
To configure an Order cart, set **Unit cost field (optional)** to a separate
decimal product field. Use non-negative amounts with up to two decimal
places. Changing this setting opens a separate order collection.

### Operating expenses and financial report

In **Profit desk → Orders → Expenses**, add a UTC date, category and positive
amount (up to two decimal places). For the example above, record `2.50` for
delivery. Open **Financial report**: gross profit stays at `6.00`, while net
profit is `3.50`. Enter overheads once; product costs are already included.
Taxes and other charges are deducted only if entered as expenses.

The report reads all orders, returns and expenses for this order table in
one snapshot, regardless of customer selection or table search. Apply inclusive
dates to compare daily net sales and profit, see the ten largest expense
categories and export daily CSV or JSON. Expense-only days count. Choose a
shorter range if it contains over 5,000 active days. Reopen to refresh.

The expense editor shows the latest 500 entries. Editing or deleting an
entry changes the historical report. Backups with expenses require a38 or
later. A new order collection has its own expense ledger.

## Order cart

Open **Order cart** for multi-item orders. Add a client, then create two
products priced at `0.10` and `12.34` and receive 10 of each. Under **Orders**
choose **New order**, select the customer and three units of the first product.
Choose **Add item** and select two units of the second. The total is `24.98`.
**Post order** saves the names and prices and deducts all lines together.
If any product is stale or short of stock, nothing is posted.

Set **Discount (%)** to 10 before posting. The total becomes `22.48`.
Discounts apply to the entire order in whole percentages from 0 to 100.
Open **Details → Partial return**, enter 1 for the second product and
check the refund of `11.10` before confirming. Net sales are now `11.38`.
Each refund is the difference between the discounted totals before and
after the return, rounded half up to hundredths. Repeated returns use the
original prices and discount. **Return history** lists the amounts.
**Cancel order → Return all to stock** returns only the remaining units.
These are accounting entries; no payment is transferred.

The summary covers the latest 500 orders matching the selected customer,
before table search. Gross sales minus discounts and refunds equals net
sales. In CSV and JSON exports use **Net sales** rather than **Order total**
for revenue: the latter retains the original discounted total even after
cancellation. Existing a34 orders open with a zero discount. Use a35 or
later to reopen projects after posting discounts or partial returns.

To configure this on a Sales desk project, add a decimal price field
to the product schema and specify its name in **Product price field** on
the order table. Keep only the integer quantity field in the order schema.
Schema changes and enabling prices open separate collections. Use 1–20
distinct products and non-negative prices with up to two decimal places.
The picker omits invalid prices. Amounts use integer hundredths; use one
currency throughout the project.

### Sales dashboard

On **Orders**, optionally select a customer. Click **Refresh records** after
changes in another tab, then **Sales dashboard**. Set either or both inclusive
UTC dates and click **Apply dates**. **All dates** resets the range.
Dates filter activity within the latest 500 orders for that customer,
before text search. Older orders and their returns are outside this snapshot.

Sales and discounts are dated by the first stock movement of each order.
Returns count on the day they were posted, so a refund-only day can have
negative net sales and zero orders. The line chart shows active days only.
The top ten rank products by positive units sold minus units returned
within the period, grouped by product ID. Export the daily breakdown as
CSV or JSON for exact amounts. Manual stock movements do not count as orders.

## Sales desk

Open **Sales desk** in Builder layouts to connect clients, stock and orders.

1. On **Clients**, add a customer. On **Stock**, add a product and receive 10 units.
2. On **Orders**, choose **New order**, select the customer and product,
   enter 7 units and **Post order**. The customer filter narrows the order list.
3. Return to **Stock**. The balance is 3 and **Movements** shows a change
   of −7. Do not record a second sale with **Sell**.

In this unpriced layout each order covers one product. Posted orders are
read-only. Run the saved project to persist orders.
SQLite commits the order, movement and balance together. A stale product
revision or insufficient stock rejects the entire operation. Cancel and
refresh after a conflict. Backups check each order against a distinct
movement for the same product and quantity.

To configure your own SQLite order table, select an independent customer
table as **Parent table** and a stock-enabled table under **Deduct from stock**.
Both must be outside the orders page. Use exactly one integer field for
quantity. Changing either link opens a separate collection. Existing
orders are not replayed. Each picker offers the latest 500 records.

## Stock ledger

Open **Stock ledger** in Builder layouts. Add a product and SKU, receive
10 units, then sell 7. The table and chart now show 3. A sale of 4 fails
without changing the balance. **Movements** shows the last 500 changes,
resulting balances and UTC timestamps, with CSV and JSON export.

For your own independent SQLite table, enter an integer field name under
**Balance field**. Include at least one other field for the product label.
Enabling tracking or changing the balance field opens a separate collection.
Products start at zero. Use positive whole quantities of up to 14 digits.
Use **Sell** for standalone sales. Only order tables configured with
**Deduct from stock** post sales automatically. The chart and picker use the latest 500 products.

Run the saved project for persistent records. Each movement updates the
product and appends its journal entry in one SQLite transaction. If another
tab posts first, cancel and refresh before retrying. Correct mistakes with
an opposite movement. Products with history cannot be deleted. Backups
include movements in the record limit and check balances against the journal.

## Clients and orders

Open **Clients and orders** in Builder layouts. Add two clients, open **Orders**
and choose a client in **Add record**. Use **Filter by: Customer** to see
that client's latest 500 orders. The form shows the selected field and a short
ID; a rename keeps the full ID intact. Refresh records after edits in another tab.

To build this yourself, create SQLite tables on two pages. In the child
table choose **Parent table**. Each child requires one independent parent;
chains are unsupported. The picker offers the latest 500 parents plus those
referenced by displayed rows. Changing the link or either schema opens
a separate collection. Old orders still protect their client from deletion:
restore the old layout and reassign or delete those orders first.
Preview rows are temporary. Run the saved project to persist data in SQLite.

## Charts across pages { #linked-pages }

Open **Workspace → Templates → Builder layouts**, filter by **Linked pages**
and open **Order insights**. Alternatively, [download the design](downloads/order-insights.json)
and import it via **Load draft**.

1. On **Orders**, click **Add record**. Try `Demo Finch`, `West`, `4` and
   `42.50`, then **Save record**.
2. Switch to **Insights**. The first chart totals units by region; the
   second totals order amounts by customer. Edit or delete the record on
   **Orders** and revisit **Insights** to see the new totals.
3. To add a third chart, choose **Bar chart → Data source → Orders / 2 · Sales ledger**.
   Set **Group by** to `Region` and **Sum column** to `Amount`. Select
   **Add block**. The number in the menu is the block position, not its ID.

![Order insights with three fictional orders](screens/order-insights.png)

In the exported app, opening `/insights` reads the latest 500 records.
If another tab changes an order, click **Refresh linked charts**. All charts
on this page using that source update from one read. There is no background
polling. Builder uses temporary rows; exports contain the design only.

Only **SQLite table** can supply a chart on a different page. Select a
non-boolean category and a separate integer or decimal measure. The table
ID keeps the link stable if you rename the page or move the table. Rebind
or remove dependent charts before removing the source page, deleting the
table or changing required fields. Changing the schema opens a separate
collection as described in [SQLite](#sqlite).

## Studio pulse { #studio-pulse }

Choose **Studio pulse** in Builder or [download the draft](downloads/studio-pulse.json).
Move across the dark tiles in **Pixel banner** or tap to send a wave.
Edit **Accent** to change the highlight. Each banner has its own canvas.

![Interactive cover, order count and two linked charts](screens/studio-pulse.png)

**Animated metric** starts at 40 orders. Select **Add 10 orders**: Delivery
changes from 48 to 60 hours and from $1,920 to $2,400. The chart settings
represent 100 orders; the metric scales both charts by `orders / 100`.
**Reset orders** restores the starting value. Download `app.py` to run it
outside Builder. These are illustrative estimates, not saved transactions.

## Entrance effects { #motion }

Open **Sales actions**, select the **Sales plan** heading on the canvas
and choose **Rise** under **Properties → Entrance**. Set **Time (ms)**
to `600`, then click **Apply style**. **Replay** animates the selected
block again without resetting the slider. **None** removes the effect.

![Sales plan with the entrance controls in the right panel](screens/builder-motion.png)

**Fade** changes opacity, **Rise** also moves up 12 px and **Zoom** grows
from 96% to full size. Choose 100–1500 ms. Effects run when a block appears,
not on every value change. Reduced motion in the operating system disables
these effects. Both the draft and the Python export keep the settings.
In Python, wrap the components that should enter together:

```python
from neskit.block_style import BlockStyle

with BlockStyle(motion="rise", duration=600).frame():
    nk.title("Sales plan")
```

## Layout assistant { #assistant }

Open **AI assistant** in Builder, or visit `/builder?assistant=1` in your
local Workspace. Offline mode uses English and Russian keywords to choose
from six templates: Studio pulse, sales plan, SQLite orders, tasks, finance and API sales.

![Sales plan proposed by the layout assistant](screens/builder-assistant.png)

1. Enter `Sales plan at 75%, 2 columns` and select **Generate layout**.
2. Click **Add 10** in the preview. Target becomes 85 and East becomes 170.
   The design still starts at 75. Changing the brief discards the preview.
3. **Add to page** appends the blocks using your existing columns.
   **Replace page** uses the proposed blocks and columns on this page only.
   Both choices keep the project theme, other pages and routes. Applied
   changes follow the project's autosave setting and support **Undo**.
4. Edit the blocks and download `app.py` or `draft.json` as usual. **Close**
   discards an unapplied proposal. A page can contain up to 24 blocks.

### Connect a model

Install the `ai` extra and set `NESKIT_BASE_URL` (including `/v1`),
`NESKIT_MODEL` and optionally `NESKIT_API_KEY` on the server before starting
Workspace. The first model name is used. It must support Chat Completions
with strict `json_schema` output. See [AI configuration](ai.md).

Enable **Use configured model** and click **Generate layout**. Only the
brief (up to 1,500 characters), layout instructions and schema are sent.
Use fictional examples. The assistant does not attach existing pages or rows.
Model responses describe components, never executable code or API connections.
Builder checks settings, references and table bindings before preview. Invalid
responses leave the page unchanged. The brief is not stored separately in
the draft, but text repeated in generated labels or values is part of the app.

## Load an API table { #api-table }

Open **API sales** or `/builder?example=api-sales` in Workspace. Click
**Refresh data** twice. The offline `DEMO` source alternates between two
fictional snapshots. The first totals 230 units, including 150 in East.
The second totals 310. The chart and table update together.

![API table and chart after the second refresh](screens/builder-api.png)

[Download api-sales.json](downloads/api-sales.json){ download="" .download }

### Try a real HTTP request locally

1. Download [regional-sales.json](downloads/regional-sales.json) into an empty
   directory. In that directory run `python -m http.server 8766 --bind 127.0.0.1`.
2. In a second terminal, start Workspace with a named source:

   ```bash
   export NESKIT_API_SALES_URL=http://127.0.0.1:8766/regional-sales.json
   neskit workspace --open
   ```

3. In **Builder**, load **API sales**. Edit **Regional sales**, set
   **Source name** to `SALES`, **Array path** to `data.items`, and keep
   **JSON columns** as `Region, Units`. Select **Apply**, then **Refresh data**.
4. Change West from 80 to 90 in the served file and save it. Refresh again:
   the total changes from 230 to 240. Stop the file server and refresh once
   more. The error appears beside the table and the last good rows remain.

For your own layout, add **API table** and **Bar chart**. Select the table
in **Data source**, then set **Group by** and **Sum column**. Leave the path
blank for a top-level array. For nested arrays, use up to eight dot-separated
object keys. Column names are case-sensitive; only selected scalar fields
are imported. An empty array clears the table and chart.

### Server settings

Set `NESKIT_API_<NAME>_URL` before starting Workspace or the exported app.
Use an uppercase source name (letters, digits and underscores, starting with
a letter, up to 32 characters). `DEMO` is reserved for offline data. Set
`NESKIT_API_<NAME>_TOKEN` on the server for optional Bearer authentication.
The draft, ZIP and Python source include the name and field mapping, not
the configured URL, token or fetched rows.

Each refresh sends one server-side GET, without redirects. Use HTTPS, or
HTTP on `127.0.0.1` or `[::1]` for local tests. Return uncompressed UTF-8
JSON (`application/json` or a `+json` media type) with HTTP 200. Limits:
10 seconds, 512,000 bytes, 5,000 rows, 32 selected columns, 256 characters
per text cell. Tables and charts are local to the current page.

## Click actions { #actions }

Select **Sales actions** or open `/builder?example=sales-actions` in your local
Workspace. **Add 10** changes Target from 60 to 70 and East from 120 to 140.
**Full plan** sets the target to 100. **Reset plan** returns it to 60.

![Sales plan with four action buttons and a linked chart](screens/builder-actions.png)

[Download sales-actions.json](downloads/sales-actions.json){ download="" .download }

1. Select **Action button**. In **Target block**, choose a slider, progress
   control or counter on this page.
2. Name the button `Half plan`, select **Set value** in **On click**, enter
   `50` in **Amount** and click **Add block**. Try it in Live preview.
3. Move the button above its target and download `app.py`. Run
   `neskit run app.py --open` and click **Half plan**. East now shows 100.

Add and Subtract take whole amounts from 0 to 9999. Percentages stop at 0
and 100. A counter cannot go below zero; its **Set value** accepts 0–9999.
Reset uses the configured initial value. Each click changes one control in
the current tab. The draft saves the rule, not the result of a test click.
Reassign or remove dependent buttons before deleting their target.

## Data manager

1. In Builder, open **Data manager → Create table** on the page where the
   form should appear. Name the fields, choose types and click **Add block**.
   The manager lists SQLite tables from every page. **Edit fields** opens
   the owning page. Changing a field name or type starts a separate collection;
   previous rows stay on disk.
2. Save your project in Workspace and open **Edit project**. Save any pending
   design changes. Select **Data manager → Open records** on the table card.
3. Use **Add record → Save record**, or **Edit** an existing row. Return to
   **All tables** to open a related table. Use **Refresh records** to see
   changes made by another tab or the running app.

The manager writes directly to the project's `app.sqlite3`. Layout undo
does not undo record changes. Canvas test rows stay separate. Project ZIP
contains the design and code; use a stopped project's backup to include data.

## Table relationships

In **Data manager**, open **Relationships** to inspect SQLite tables across
pages. An order can reference a customer and use a separate stock catalog.
The diagram shows the layout without loading any records.

1. Choose **Edit relationship** for the child table, such as Orders.
2. Select an independent **Parent table** on another page. Under
   **Parent display field**, choose a name instead of a code.
   Click **Apply**, then save the project.
3. Open the child records. The picker, filter and table show the chosen
   value and a short ID. Two people with the same name remain distinct.

The link always stores the full record ID. Changing just the display field
keeps the same collection. By default the first field other than the stock
balance is used. Before renaming or removing an explicitly selected field,
change that selection in each dependent table. Changing the parent or the
schema opens a separate collection; it does not migrate existing rows.
If an imported design uses one collection for multiple tables, **Shared records**
on each card warns that edits affect all those tables.

## Import records

In a saved Workspace project, choose **Data manager → Open records → Import
CSV / Excel** on an independent SQLite table. For tables with a parent or
stock tracking, use the record forms instead.

1. Select a UTF-8 comma-separated CSV or a single-sheet `.xlsx` without
   formulas. Excel requires the `neskit[xlsx]` extra. Use a header with
   1–32 unique names, 1–500 data rows and at most 512,000 bytes.
2. Match each field to a distinct column. Matching names are selected
   automatically; extra columns are ignored. Use `YYYY-MM-DD` dates, a
   decimal point and `yes`/`no`, `true`/`false` or `1`/`0` for booleans.
3. Check the first five rows. All rows must pass validation. Errors show
   the row number (header is row 1), field and expected type. Cancel and
   reopen to choose a corrected file.
4. By default, **Append records** adds every row in one transaction.
   Importing the same file again adds duplicates. To avoid this, choose
   a key before confirming.

## Import duplicates

Suppose `MK-01` has five seats in the database and eight in the file.
Under **Duplicates**, select a mode and set **Key field** to the class
code. Matching looks through the entire table, not just the latest 500 rows.

- **Skip matches** keeps the five seats and adds only new codes.
- **Update matches** changes the seat count to eight and writes the other
  mapped fields to the same record. Its ID and links are preserved.
  New codes are added. Unchanged records keep their revision.

Check the counts and the first five actions before selecting **Apply changes**.
Text keys are case-sensitive; decimal keys such as `1.0` and `1.00` match.
If a key repeats in the file, correct it or choose another field. If several
stored records match one key, updates are blocked; skipping is still possible.
If a match changes after preview, select **Refresh preview** and check again.
Layout undo cannot reverse a data import. Back up the stopped project
before a bulk update.

## SQLite records { #sqlite }

![Order book with three test records and a linked chart](screens/builder-orders.png)

[Download the empty order book](downloads/order-book.json){ download="" .download }

1. Select **Order book**. Choose **Add record** and enter `Finch`, `North`,
   `4`, `150.25` and `2026-12-20`. Check **Paid**, then **Save record**.
   The sales chart updates. **Edit** opens the same form for changes or
   **Delete record**, then **Confirm deletion**.
2. The canvas uses temporary test records. For persistent data select **Create
   project**, **Start**, then **Open app** and enter the order in the running app.
   Stop and restart it. The order lives in `app.sqlite3` beside `app.py`.
   Renaming the script changes the database filename.
3. Use **Refresh records** to see changes from another tab. If someone
   changed the same record, cancel the stale edit, refresh and try again.

To design your own form, select **SQLite table** and add up to eight fields.
Choose Text (1–80 characters), Integer (up to 14 digits), Decimal (up to
eight fractional digits, stored as decimal text), Date or Yes / No. All
fields are required. For a **Bar chart**, select the table as **Data source**,
then choose a category and a numeric field. The table and chart use the latest
500 inserted records. Search narrows the table and exports, not the chart.
The chart shows the top 100 categories and totals all loaded rows.

Each block uses a separate SQLite collection keyed by its ID and field
definitions. Renaming a field, changing its type or adding/removing fields
opens a new collection. Restoring the original layout reconnects to the old
records; project history does not reverse data edits. ZIP exports contain the
design and generated application, not the database.

## Pages and navigation { #pages }

![Finance page in a three-page project](screens/builder-pages.png)

[Download a three-page design](downloads/business-pages.json){ download="" .download }

Select **Load draft**, upload the JSON and click **Restore draft**. Follow **Sales plan**
to adjust the forecast or **Finance** to filter cash flow. The same links
work in **Full width**. In the exported application the addresses are `/`,
`/plan` and `/finance`. Each address works on a direct visit or reload.

1. Select **+** beside **Pages**. Enter `Team notes` and `/team`. Use a unique
   lowercase path starting with a letter after `/`, then letters, numbers
   or hyphens. **Create page** adds a heading you can edit.
2. Select a page in the library. Use the pencil to rename it, the copy icon
   to duplicate the layout, or **Up** and **Down** to change navigation order.
   The first page always stays at `/`. **Undo** also reverses page deletion.
3. Each page has its own columns and blocks. Charts can also read a
   [SQLite table on another page](#linked-pages). Theme,
   revision history and the 32 KiB design limit apply to the whole project.
   Switching pages rebuilds preview controls. Uploaded rows stay local to
   their page during navigation and are excluded from copies and exports.

Search the component library, then select a block in **Layout** to edit it.
On wide screens the library and settings sit on either side of the canvas.
Use **Phone**, **Tablet** and **Desktop** to limit the canvas to 390 px,
768 px or the available width. These are width previews, not device emulators.

## Device layouts { #responsive }

Select a block and set **Width** to `50%` in Desktop preview. Switch to
Tablet preview and choose `75%` with **Block position → Center**. Switch
to Phone preview and choose `100%`. Click **Apply style** to save all
three layouts together. Switching previews keeps live input values.

Tablet and phone inherit the desktop layout until you customize the width
or position for that device. **Use desktop layout** restores inheritance
for both settings on the selected device. Minimum height and other styles
are shared. Exported apps select the layout by viewport width: phone up to
600 px, tablet above 600 through 1024 px, desktop above 1024 px.

## Select several blocks { #selection }

Click a block, then Shift-click another block on the same level. For
interactive controls or touch screens, use the selection buttons in
**Layout**. Select blocks on the page or inside one container.

Drag a selected handle or use **Move selection up** and **Move selection
down**. The blocks move together in their original order, even when selected
out of order. In **Properties**, choose a shared width or align the blocks
for the active device. Each change takes one **Undo**. Press **Esc** or
choose **Deselect all** to finish. Selection itself is not exported.

## My components { #my-components }

Reuse a block, a selection or a whole container across Workspace projects.

1. In the pottery workshop, select both sliders and the formula in **Layout**.
2. Open **My components**, enter “Materials calculator” and choose **Save selection**.
3. Open another project in the same Workspace, choose **My components**
   and click **Insert**. The copy appears at the end of the page. One **Undo**
   removes the entire insertion.

Containers include their children. Select all inputs and targets used by
formulas and actions. Cross-page links are not supported. Each insertion is
independent. Removing an entry from the library leaves existing copies intact.
Components store applied settings and initial values, not live preview inputs.

The Workspace root stores up to 48 components in `.neskit-components.json`.
Project archives exclude the shared library.

## Share components { #share-components }

Each card in **My components** shows the first three blocks, the total
count and categories. Search by component name, block label or type.
Filter by **Logic** to find formulas and action buttons. A component can
match several categories.

1. Choose **Download component** on a card and share the JSON file.
2. In another Workspace, open **My components → Import JSON**. Select
   the file, check the block count and choose a name.
3. Click **Add to library**, then **Insert** on the new card. If the name
   is taken, change it without uploading the file again.

A non-empty, single-page Neskit `draft.json` up to 32 KiB works too.
Review labels, initial values, styles and bindings before sharing.
Import adds an entry to the library without replacing the open project.

## Layers { #layers }

Expand **Layers** above Properties. Give a block a short name to find it
in **Layout** without changing the app text. Clear the name to restore
the original label.

Use the crossed-out eye to hide a block on the canvas. **Full width**
still shows the app's normal visibility rules. The lock prevents edits,
moves and deletion. Locking a container protects its children too.
Press either toggle again to reverse it. Undo and Redo remain available.

Use **Find a layer** to search by layer name, block label or component type.
**Collapse group** folds a container's children in the layer list. Search
reveals matches with their parent even inside collapsed groups. Clear the
query to restore the previous view.

In Workspace, choose **Create project** or **Save changes**. Layer names,
visibility, locks and collapsed groups are stored per page in
`.neskit-history/layers.json`. For layer-only changes, click **Save changes**
even with Autosave enabled. This does not create an app revision. These local
preferences are excluded from `draft.json`, `app.py`, ZIP and `.nkbackup`.

## Snap to the grid { #snap }

Turn on **Snap** above the canvas. Drag the side handle to see guides
at five percentage point intervals, or the bottom handle to adjust minimum
height in 8 px steps. Hold **Alt** (**Option** on Mac) while dragging for
fine adjustments. Press **Esc** to cancel. Snapping starts off. Only the
resulting size is exported.

To insert a component between two blocks, drag it into the gap and release
when the blue line marks the desired position.

## Group blocks in a container { #grouping }

In the pottery workshop, select both sliders and the formula in **Layout**.
Choose **Group in container**. A card replaces the first selected block.
The blocks keep their order and button links. Use **Edit container** to
rename the card or change its column count.

Select the card and choose **Ungroup** to return its contents to the page
together at the card's position. To restore gaps between nonadjacent blocks,
undo the original grouping instead. The card takes one extra slot out of
24. Containers cannot be nested.

## Container spacing and columns { #container-layout }

Select the card. **Grid gap (px)** sets the space between child blocks.
**Card padding (px)** sets the space inside the card border. Use whole
numbers from 0 to 48. Zero removes the space; clear a field to use the theme.

Try three columns under **Edit container**, two under **Tablet columns**
and one under **Phone columns**. Switch previews and choose **Apply style**.
**Auto** stacks blocks when space is limited. An explicit column count
overrides automatic stacking even in a narrow card.

## Copy a group { #clipboard }

Select several blocks and choose **Duplicate selection** to insert copies
right after them. To place them elsewhere, choose **Copy selection**, select
a block on the same level and choose **Paste blocks**. Deselect everything
to paste at the end of that level.

Containers include their children. Copy a formula with its inputs to
calculate from the new inputs. References outside the selection still
point to the originals. One **Undo** reverses the entire paste.

With the canvas focused, use **Ctrl+C**, **Ctrl+V** and **Ctrl+D** (on Mac,
use **⌘** instead of **Ctrl**). The Builder clipboard is local to the
current page and clears when you switch pages.

## Design on the canvas { #canvas }

![Selected heading with resize handles and style properties](screens/builder-canvas.png)

Drag **Heading** from the library. The blue line shows whether it will land
before or after a block. Use the dotted handle to move it again. Clicking a
library button instead lets you configure the block before adding it.

Select the heading and drag its side handle, or set **Width** to `80` in
**Properties**. Width is 25–100% of the column. Try padding `16`, text size
`34`, text `#2443B7` and background `#EAF0FF`. Choose **Block position →
Right** and **Text alignment → Center** to center the heading inside a
right-aligned block. Its resize handle moves to the left. Choose **Bold**,
set **Border** to `#B6C7FF` and **Radius** to `18` (0–48 px, blank for default).

Drag the bottom handle to adjust minimum height. A size label follows the
change. Press **Esc** during either resize to cancel. In **Properties**, set
**Min height (px)** to 0–1200 or clear it for automatic sizing. Content can
grow beyond the minimum when text wraps on a phone.

Choose **25%**, **33%**, **50%**, **75%** or **100%** for a quick width
preview. **Auto height** clears the minimum. If you have pending style edits,
dragging a handle updates the same preview. Choose **Apply style** to save
everything as one undo step, or **Discard** to return to the saved style.

Valid edits appear immediately on the canvas. **Apply style** commits the
changes to the draft and generated Python in a single undo step. **Discard**
or selecting another block abandons the preview. **Copy style** copies the
current valid settings, including preview changes. Select another block and
choose **Paste style** to apply them without replacing its content. This
clipboard belongs to the current editor tab.
Padding accepts 0–48 px and text size accepts 12–64 px or a blank default.
Styles go into the draft and Python export. Styling preserves preview inputs.

Right-click a block to edit, duplicate or delete it. With the block focused,
press Enter to edit, Delete to remove or Escape to deselect. On the canvas,
use Ctrl+D to duplicate, Ctrl+Z to undo and Ctrl+Shift+Z to redo
(Command on macOS).

## Filter a dashboard { #report }

Choose **Finance dashboard** to edit a sample report. Set **From** to
`2026-02-01` and **Through** to `2026-02-07`. Two transactions give $3,150
income, $720 expenses and $2,430 net. Select **Rent** for −$720.
**Clear filters** restores all nine transactions.

Select **Full width** next to **Live preview** to hide the editor and read
the report. **Show editor** brings it back without resetting your filters.

![Filtered cash flow and matching transactions](screens/builder-report.png)

[Editable draft](downloads/finance-dashboard.json){ download="" .download }
[Sample ledger](downloads/ledger.csv){ download="" .download }

For your own data, enable **Shared filters & KPIs** on a **Data table**.
Choose optional category (up to 500 choices), date (`YYYY-MM-DD`) and sum
columns. Leave **USD flow column** empty for ordinary sums. For cash flow,
use `Income` or `Expense` with nonnegative USD amounts in whole cents.
Expenses appear as negative bars. Search, dates and category apply together
to every chart linked to this table. Export includes all matching pages.
An em dash means no matches; zero is a measured value.

```python
from neskit.dataset import Dataset, Report, Sum

# Inside a page function:
net = Sum("Category", "USD")
ledger = Dataset(
    ["Date", "Category", "Flow", "USD", "Note"], [net],
    report=Report("Category", "Date", "USD", "Flow", sample=True),
)
ledger.chart(net)
ledger.table()
```

Successful imports replace the sample and clear filters. Drafts and Python
exports store configuration only. Disable the sample to start empty.

## Chart an uploaded file { #linked }

[Linked sales draft](downloads/linked-sales.json){ download="" .download }
[Sample CSV](downloads/regions.csv){ download="" .download }

Select **Load draft**, upload `linked-sales.json` and click **Restore draft**.
Upload `regions.csv` under **Orders**. Four regions total 720 units. Append
`East,50` to the file and upload again: East becomes 250 and the total is 770.

![Builder showing the uploaded regional sales](screens/builder-data.png)

To build it yourself, add a **Data table** with `Region, Units`. Add a **Bar chart**
and choose the table under **Data source**, `Region` under **Group by** and
`Units` under **Sum column**. With shared filters off, sorting and searching affect the table
and export only. The chart uses every uploaded row.

```python
import neskit as nk
from neskit.dataset import Dataset, Sum

app = nk.App("Regional sales")

@app.page("/")
def home():
    units = Sum("Region", "Units")
    orders = Dataset(["Region", "Units"], [units])
    orders.chart(units)
    orders.table()

app.run()
```

Use distinct column names, printable categories up to 80 characters and
decimal numbers with up to 14 integer and 8 fractional digits. Prefer strings
for precise decimals in JSON. Invalid imports preserve the previous snapshot.
Over 100 categories? Filter the input file or select **Show Top 100 if needed**.
The chart then shows the largest sums and reports the total for all categories.

## Try the sales plan

![Two-column sales plan with a linked chart](screens/builder-linked.png)

[Sales plan draft](downloads/sales-plan.json){ download="" .download }
[Sample CSV](downloads/regions.csv){ download="" .download }

Select **Load draft**, upload `sales-plan.json` and click **Restore draft**.
Change **Target reached** from 75 to 100. The East projection rises from
150 to 200 units. Drag a dotted handle to reorder the blocks, or use **Up** and **Down**.
Links survive reordering. Removing a source restores the chart's fixed values.

**Columns** lays out one to three blocks per row, collapsing to one on small
screens. **Theme** applies Monochrome, Ocean, Paper or Ink to both the preview
and exported app. The editor accepts earlier single-column drafts.

## Theme designer

In **Page settings**, choose a **Theme** and click **Design theme**. The canvas
and sample update as you edit. Try **Serif**, accent `#8b442a`, surface
`#fffaf2`, radius `14` and gap `18`. Block-specific colors still take priority.

Choose light, dark or system mode, font and density. Set the maximum width
(320–1600 px), radius (0–40 px) and gap (4–48 px). Use the color pickers
or enter `#RRGGBB`. Clear the background, surface or text color to follow
the mode. The contrast hints compare white button text with the accent and
body text with the surface. System mode reports the lower of the two ratios.

**Apply theme** changes all pages in one undo step. Save the project or
download the draft to keep the theme. **Cancel** or Escape discards the
preview. To remove overrides, choose **Edit custom theme → Reset to preset**
and apply, or select a different preset. Python export uses `nk.Theme(...)`;
the draft keeps the starting preset and optional `custom_theme` values.

## My themes

1. In Workspace, open a project in Builder. Apply your design, then choose
   **My themes** under **Page settings**. Enter a name such as `Clay` and
   click **Save current theme**.
2. Open another project in the same Workspace. Use **Search themes** to
   find the card. **Apply theme** copies the settings to all pages. You can
   undo the change in one step. Save the project to keep it.
3. Use **Download theme** to share a single JSON file. In another Workspace
   choose **Import theme JSON**, select the file, check the preview and
   **Import as** name, then click **Add to library**. Applying it is separate.

The gallery accepts non-empty Neskit theme JSON up to 4 KiB, including
Studio downloads. Names are unique ignoring case and can contain 1–48
printable characters. Each Workspace stores up to 48 themes in
`.neskit-themes.json` at its root. **Remove theme** deletes only the saved
copy. Projects retain their own settings in `draft.json` and `app.py`.

## Build a release planner

1. In **Layout**, select **Release planner**, change the heading and click **Apply**.
2. Select **Priority** and enter `Low, Normal, High` as the options.
3. Add a **Bar chart** with `Jan:12, Feb:19, Mar:16`. Set **Scale by (%)**
   to **4 · Capacity**, then select **Add block**.
4. Select **Up** to move the chart one position. Use **Undo** and **Redo**
   to try different arrangements. **Clear all** can also be undone.
5. In **Live preview**, change **Capacity**. The progress bar and chart follow it.
   **Reset** returns to the configured value.

## Choose components

|Block|Settings and behavior|
|---|---|
|Heading, Text, Badge|Display a line of text. The first heading also names the app.|
|Text input, Date|Label and optional starting text or `YYYY-MM-DD` date.|
|Dropdown|Unique comma-separated choices. The first is selected initially.|
|Checkbox, Switch|Start on or off.|
|Slider|Integer from 0 to 100.|
|Progress|Slider linked to a progress bar and a reset button.|
|Counter|Initial count from 0 to 9999 and an increment button.|
|Action button|Change a number, show or hide a block, or open another project page.|
|Bar chart|Sum a table column by category, or supply `name:number` pairs and optionally scale them with a numeric control.|
|Data table|Comma-separated column names. Upload a CSV or JSON array of records with those columns, search, sort and export the results.|
|API table|Refresh a JSON array from a named GET endpoint and chart selected columns.|
|SQLite table|Define typed fields, edit records in a generated form and link a chart to a numeric field.|

Moving or renaming a table retains its data and chart links. Rebind a linked
chart before removing its source. Uploaded rows belong to the current page
and are excluded from drafts and Python exports. Reload the file after
restoring a draft. Draft format v9 stores API names and array paths and accepts v1–v8 imports.

Use up to 24 blocks per page. Editing a layout resets preview interactions. The exported
app starts from the configured defaults. Add custom logic to the Python file
to connect independent controls or persist user input.

## Save and resume

* **Save draft** downloads `draft.json`. Use **Load draft** to upload it or
  paste its contents, then **Restore draft**. Drafts are limited to 32 KiB.
  Unsaved changes and the 40-step undo history belong to the current editor tab.
* **Download app.py** exports a standalone script. In an environment with
  Neskit installed, run `neskit run app.py --port 8081 --open`.
* In [Workspace](workspace.md), **Create project** saves both files in a new
  folder. Select **Start** and **Open app** to run it. Use **Edit project**
  to [compare or restore revisions](workspace.md#history).
