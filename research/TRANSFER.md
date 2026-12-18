# Transfer experiment · protocol

Question: can an application change the metric, grouping and reduction without
changing the SDK or importing NiceGUI? This is a technical replication by the
same implementer, not independent user research.

Use synthetic delivery times (region, weekday, minutes). Accept a replacement
UTF-8 CSV, reject invalid values without losing the previous result, filter by
region, choose sum or median by weekday, update a bar chart and a paged table.
Compute a cancellable summary of the selected data. Changing the selection
must invalidate an old summary. No network calls. Share business rules and
input, not UI bindings. Run the same Chrome test against NiceGUI and the SDK.

Decision rule before implementation: continue the SDK path if both versions
pass, the SDK app uses only public SDK calls and standard Python, has fewer
nonblank application lines after formatting, and an alternative reduction can
be supplied without an SDK edit. Count shared logic separately. No inference
about speed of development, user preference or scalability from this test.

## Result (macOS arm64, CPython 3.12.16, local Chrome)

`CAPTURE=1 .venv/bin/python -m pytest -q tests/test_browser.py -k transfer`
passed both cases in 8.06 s. `examples/explorer.py`: 21 nonblank lines;
`benchmarks/rawcsv.py`: 113. Both use `examples/delivery.py` (37 lines)
and `examples/deliveries.csv` (7 records). Count after `ruff format` with
`awk 'NF {n++} END {print n}' FILE`. The reusable data and task modules
themselves cost 153 + 55 nonblank lines at the first trial, plus state and
middleware changes. Results measure reuse, not total code savings in one app.
The direct implementation does not have the SDK's additional upload limits.

Both reject NaN, load the fixture, show a second page, filter to four North
records, cancel, discard a running result after selection changes, and return
Tue 30 for median versus Mon 90 for maximum. The third reducer is a new
dictionary entry in the application. The summary uses a deterministic local
calculation with simulated I/O, not AI. [Screenshot](../docs/screens/explorer.png).
The technical criterion is met. Continue packaging the SDK; a dedicated
runtime is still unjustified. Independent developer trials remain open.
