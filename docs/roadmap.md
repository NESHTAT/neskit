# Neskit roadmap to 1.0

**Turn a spreadsheet into an app you own.** An analyst assembles a report,
a developer extends it in Python, and the owner can move the app and data
to another machine without a hosted service.

[36 work items · CSV](downloads/roadmap.csv){ download="" .download }
&nbsp; [Work map](#plan) · [Русский](ru/roadmap.md) · [Builder](builder.md)

**Source preview · a79.** Build a multi-page app, connect actions, import
CSV or Excel, map a form to SQLite, and export Python and a visual draft.
[Conditional questionnaires](builder.md#conditional-fields) are separate
from SQLite forms. This is not a qualified Public Alpha.

## Next milestone: first run { #first-run }

**Sprint plan:** [Recent projects](workspace.md#recent) are available in a76.
In a77, [star projects and filter by status](workspace.md#favorites).
In a78, [check backups](workspace.md#backup) and test recovery in an isolated
wheel environment. In a79, [create a Python starter](workspace.md#starters)
with a suggested name. Next: review Alpha readiness, including outstanding
clean-machine trials.

1. [Try Workspace or install the package](quickstart.md). The same
   package serves visual users and Python developers. A PyPI release needs
   a separate name, licensing and release review. A desktop installer is an
   option to evaluate, not an available download.
2. Measure time from setup to a saved, running first app. Five minutes is a
   target, not a measured result. Record downloads, errors and help needed.
3. Before Alpha, verify installation on supported platforms, session isolation,
   resource limits, accessibility, licensing, upgrades and recovery. Run
   independent trials. Passing automated tests alone does not qualify a release.

## Product path

|Stage|User outcome|
|---|---|
|[a14](#D01) – [a15](#F01)|Upload sales, chart the actual rows, filter once and reconcile the export.|
|[a16](#W01)|Reopen a project and recover an old version without losing Python edits.|
|[Alpha](#Q09)|Install a qualified local build on a supported OS. Currently blocked.|
|[Beta](#B04)|Track leads, deals and payments in a multi-page app.|
|[1.0](#R03)|Use, upgrade and recover the same app over time.|
|[Experiments](#A02)|Evaluate grounded AI, team hosting and extensions separately from the local product.|

**Primary measure:** the share of independent users who can build an accurate
report from an unfamiliar CSV without help, run the exported Python and change
the project a week later. Record the denominator, time, errors and dropouts.

## Earlier milestones and regression examples

**a14 · One dataset for a table and a chart.** Use [regions.csv](downloads/regions.csv) to select `Region`
as category, `Units` as value and `Sum` as aggregation. Expect four bars
totaling **720**. Append `East,50`: East becomes **250**, total **770**.

1. D01: specify the schema and errors using valid, repeated-region and invalid-number fixtures.
2. D02 and D04: implement grouping in Python. Test empty input, invalid numbers, reordered rows and the 100-category boundary.
3. D03: use stable block IDs and explicit rebinding on deletion. Migrate v1/v2 drafts.
4. Demonstrate import, reorder, save, reload, Python export and clean-wheel launch. Check totals, two isolated tabs and no uploaded rows in the source.

**a15 · One filter for the report.** With [ledger.csv](downloads/ledger.csv)
select 1–7 February 2026 inclusive. Expect two rows, $3,150 income, $720
expenses and $2,430 net. Rent alone gives −$720. Verify reset and exports
across pages. Reproduce the [Finance](finance.md) starter with visual blocks.

**a16 · Reopen and recover.** In [Workspace](workspace.md), change a heading,
compare revisions and restore one. Show a diff and save a copy if `app.py`
was edited. `draft.json` remains the visual source; reverse engineering
arbitrary Python is outside this milestone.

## Work map { #plan }

**P0** next releases and mandatory checks · **P1** Alpha to 1.0 · **P2**
optional experiments. **S** bounded change · **M** multiple surfaces ·
**L** investigate and split first. Sizes are relative, not time estimates.
Expand a task for acceptance criteria and links to prerequisites.

<!-- roadmap -->

## Delivery model

* Prioritize first-run trials (Q01), installation checks (Q05), distribution rights (Q06) and session boundaries (Q02). The map lists acceptance criteria, not live completion status.
* Proposed effort until Alpha: 60% user workflows, 30% reliability and 10% documentation and trials. Stop feature work for data loss or isolation failures.
* Product owns outcomes and release decisions. SDK engineering owns Python and data semantics. UI engineering owns the editor and accessibility. A reviewer reproduces the result from a wheel. Roles can overlap; independent participants are still needed.
* Each release needs a synthetic example, an acceptance result, SDK and browser tests, draft compatibility, clean install, EN/RU instructions, archive checks and a changelog. Record the environment, evidence and limitations in `REPORT.md`.

## Decision criteria

* **Product:** five independent developers try comparable tasks in alternating order. Target four successful completions and at least 25% lower median time than direct NiceGUI at equal accuracy. If missed, fix the main barrier and retest. This is a pilot, not statistical proof.
* **Alpha:** every mandatory `REPORT.md` gate needs evidence. Test the actual NiceGUI transport. A protocol proposal alone cannot pass the gate; any scope change requires an explicit decision.
* **Beta:** after Alpha, B04 must survive a restart, stale writes and backup recovery with matching documents and totals.
* **1.0:** three pilots for four weeks, two passing release candidates, no unresolved critical defects, tested migration and rollback, and a named support owner.

Compare identical workloads, hardware and versions. Record median, p95,
peak memory and lost events. Investigate p95 or memory regressions above
20% against a reproducible baseline before release.

## Boundaries

Keep the Python API, builder, export, SQLite, documentation and local runner
in the free core. Later services could cover deployment, support or training.
Retain NiceGUI unless a measured limitation and a prototype justify the cost
of a new renderer. Team hosting needs a separate design: Workspace runs Python
with local user permissions. Publication, real data, external models and GPU
use require separate owner decisions. AI remains optional.
