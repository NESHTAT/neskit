# Finance dashboard

Explore income, expenses and net cash flow with nine fictional transactions.
From an [activated environment](quickstart.md):

```bash
neskit create budget -t finance
neskit run budget/app.py --open
```

[Download app.py](downloads/finance.py){ download="app.py" .download }
[Sample CSV](downloads/ledger.csv){ download="" .download }

![Sample ledger showing income, expenses and the category chart](screens/finance.png)

## Check a period

Set **From** to February 1, 2026 and **Through** to February 7, 2026.
Both dates count. The two transactions give $3,150 income, $720 expenses
and $2,430 net cash flow. Select **Rent** for a net of −$720.
Clear either date for an open-ended range. **Clear filters** shows all rows.

The chart shows the eight largest expense categories. Totals and CSV/JSON
exports include every matching row, not just the current page or chart.
Net cash flow is income minus expenses, without an opening balance.

## Import a file

Open **Import transactions**. Use a UTF-8 CSV with a header or a JSON array
of objects. Keep column names and flow values as shown:

```json
[{"Date":"2026-02-01","Category":"Sales","Flow":"Income","USD":"49.90","Note":"Order"}]
```

* **Date**: calendar date in `YYYY-MM-DD` form, as returned by [date_input](reference/date_input.md).
* **Category**: 1–60 characters; up to 200 distinct categories.
* **Flow**: `Income` or `Expense`. **USD**: unsigned amount with up to nine
  integer digits and two fractional digits. Prefer decimal strings in JSON.
  Totals use integer cents.
* **Note**: optional text. Other columns are ignored. The standard
  [file limits](API_SPEC.md#data) apply: 512,000 bytes and 5,000 rows.

An invalid transaction leaves the previous ledger in place. A successful
import replaces the current data and clears filters. Reloading the page or
choosing **Restore sample** returns to the demo. Export before leaving.
