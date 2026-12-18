# Dependencies

No upstream source is vendored in the SDK. Installed separately:
NiceGUI (MIT; includes its frontend dependencies, including Vue, Quasar
and Apache ECharts), Starlette (BSD-3-Clause), watchfiles (MIT). Documentation
tooling: MkDocs (BSD-2-Clause), PyMdown Extensions (MIT). Response rendering
and validation: markdown-it-py (MIT), Pygments (BSD-2-Clause), Pydantic (MIT).
API tables use aiohttp (Apache-2.0 AND MIT). Optional HTTPX (BSD-3-Clause)
and httpx-sse (MIT). Optional table adapters: Pandas (BSD-3-Clause), Polars
(MIT), OpenPyXL (MIT), defusedxml (PSFL). Consult the respective distributions for copyright and
license text. The research cache is ignored and excluded from packaging.
Benchmark-only dependencies are separate from the SDK. A complete transitive
and bundled-asset notice inventory is pending before release.

From a clean wheel installation, run `python -I benchmarks/inventory.py`
in the source tree. Use `--extras` for an installation with ai, data and xlsx.
Review files under `dist/review/` record installed versions, declared licenses,
license-related paths and hashes of NiceGUI frontend assets. Classifiers can
refer to individual files or alternative licenses. These inventories do not
replace upstream license texts or review of bundled components.
