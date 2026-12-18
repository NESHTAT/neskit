# Develop an event-driven application

Build widgets inside a page function. The function runs once per mounted
document. A button can update a `State` without rebuilding the page. Put
each user's values inside the builder; module globals are shared Python data.

## Share a value across pages

Use the same session key in each page builder. A `State` created directly
inside a builder is local to that document. This example shares only the
named counter, not the layout, across the browser's tabs.

```python
@app.page("/")
def overview():
    count = nk.session_state("count", 0)
    with nk.grid(2):
        with nk.card("Today's queue"):
            nk.metric("Reviewed", count)
        with nk.card("Actions"):
            nk.button("Review", lambda: count.update(lambda n: n + 1))

@app.page("/history")
def history():
    count = nk.session_state("count", 0)
    nk.metric("Reviewed", count)
    nk.button("Reset", count.reset)
```

An update without `await` is synchronous on the UI loop. An async operation
should re-read the current value after waiting. Session cells are not a
database, and an in-place mutation won't notify other tabs.

## DataFrames and exports

Install `uv pip install -e '.[data,xlsx]'` for Pandas, Polars and spreadsheets.
Plain JSON, CSV and Python records work without extras. Inside a page:

```python
import polars as pl

frame = pl.DataFrame({"team": ["East", "West"], "units": [18, 8]})
rows = nk.State(nk.records(frame))
nk.table(rows, ["team", "units"], searchable=True, sortable=True,
         exports=("csv", "json", "xlsx"))
```

Choose the columns to expose explicitly. Filtered results are exported on
request, not sent to the browser on initial load. Use server-side queries
or pre-aggregation for large datasets. See [limits](API_SPEC.md#data).

## Transforming data

Inside a page, the following binds the chart to an explicit selection. Add a
new reducer to the mapping to change the business rule. The SDK has no
knowledge of these functions.

```python
from statistics import median

reducers = {"Sum": sum, "Median": median}
method = nk.choice(list(reducers))
samples = {"Mon": [10, 20, 90], "Tue": [30]}
points = nk.derived(
    lambda: {day: float(reducers[method.get()](values))
             for day, values in samples.items()},
    method,
)
nk.chart(points)
```

Derived expressions are synchronous, not a transactional graph. Keep them
pure. List dependencies explicitly and avoid cycles. For expensive work use
an asynchronous task and invalidate its result when the input changes.

## Forms and files

`nk.form` validates the trimmed fields on the server before dispatch.
`nk.csv_upload` parses a bounded text file, then calls your validator.
Reject missing columns or invalid numbers with `ValueError`. The previous
state survives invalid input. The [example](examples.md) uses this schema:

```csv
region,day,minutes
North,Mon,10
North,Mon,20
South,Tue,30
```

Use `nk.table` for a server-side slice. Every change to its source resets the
offset to zero. The complete dataset still consumes server memory.

## Cancellation

`nk.task` accepts an asynchronous function that takes a progress callback
and returns a string. Progress is between 0 and 1. The Cancel button requests
cooperative cancellation; release resources in `finally`. A task cannot
interrupt a blocking Python function. Offload blocking I/O with
`asyncio.to_thread`; use a controlled process pool for CPU work.

See the [Python API](API_SPEC.md) for signatures, chat providers and limits.
