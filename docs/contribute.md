# Development and testing

From a checkout with Chrome installed:

```bash
uv venv --python 3.12
uv pip install -e '.[test,docs,data,xlsx]' --group dev
source .venv/bin/activate
ruff check src examples benchmarks tests research
mypy src examples --check-untyped-defs
python -m pytest -q
mkdocs build --strict
```

`CAPTURE=1` refreshes browser screenshots during tests. Use only synthetic
records and controlled provider fixtures. `tests/wheel_smoke.py` requires a
separate clean installation; see the checkout README.

## Session load and memory

Install `psutil` alongside the test extra, then run from the project root:

```bash
.venv/bin/python benchmarks/local.py
.venv/bin/python benchmarks/sessions.py
NESKIT_BENCH_GC=1 .venv/bin/python benchmarks/sessions.py
.venv/bin/python benchmarks/sessions.py --waves 12
```

The local baseline measures a single active counter. The session runner
launches its own synthetic loopback app. Each of three waves opens eight
browser contexts with two tabs each. Both tabs increment the shared count
for 12 rounds, then one tab makes 0–7 extra increments per context. Every
round waits for both DOM values. Reported latencies include Playwright and
browser work. Each context must finish with its own expected count (24–31).
The runner closes one tab, checks listener removal, reloads the other tab
and verifies the value. After closing all contexts it waits for the server
registry to drain, including reconnect grace and a two-second idle TTL.

The GC variant tracks weak references and explicitly collects garbage on
drain **only in the benchmark**. RSS is sampled at checkpoints, not a peak
or a count of retained Python objects. Results overwrite versioned JSON in
`benchmarks/`. These short runs do not establish sustainable capacity.

## Four-app Workspace exercise

With the same dependencies, run:

```bash
.venv/bin/python benchmarks/workspace_soak.py --rounds 40 --restart-every 10
```

The runner creates four temporary Order insights projects through the
Workspace manager and checks that a fifth cannot start. It uses two tabs
per app in one headless browser context. Each round writes a distinct
synthetic order in each project and refreshes both totals in the other tab.
Every tenth round it restarts one project in rotation and verifies its
stored orders and restored totals. After shutdown it checks the four
databases with SQLite `integrity_check` and compares every customer ID
with the expected sequence for that project.

Use up to 500 rounds (the linked chart window). A successful run writes
timings and per-process RSS samples to `dist/review/workspace-*.json`.
Round times include browser interaction and exclude restarts. RSS samples
across a restart refer to different processes. Run separately from other
benchmarks when comparing performance.

## Installed dependencies

Run `benchmarks/inventory.py` with the isolated wheel interpreter before
installing any test tools. Repeat with `--extras` after installing the
`ai,data,xlsx` extras. Each run records installed third-party versions and
license metadata under `dist/review/`, grouped by SDK, Python, OS and CPU.
`frontend*.json` records paths and SHA-256 hashes of installed NiceGUI assets,
including optional components. The text lists are audit inputs, not lockfiles.

```bash
.venv-wheel/bin/python -I benchmarks/inventory.py
# Set INVENTORY to the exact dependencies*.txt file printed for this environment.
uvx pip-audit -s osv --disable-pip --no-deps -r "$INVENTORY"
```

The audit queries OSV for the listed packages. It does not cover frontend
assets bundled inside wheels or make a claim about unpublished issues.

## Check a candidate

Run `uv build` followed by `.venv/bin/python tests/check_dist.py`. The check
compares the Python package in both archives with the checkout, checks the
CLI entry point and package metadata, and writes versioned SHA-256 sums
under `dist/`. Install the wheel into an empty environment for the browser
smoke check. See the checkout README for the full sequence.

## Roadmap

See the [roadmap to 1.0](roadmap.md) for milestones, dependencies, independent
trials and release criteria. Public distribution is a separate decision.
