"""Use the packaged, tested starters as the site's downloadable examples."""

import csv
import inspect
from html import escape
from importlib.resources import files as resources
from pathlib import Path
from textwrap import indent

from mkdocs.structure.files import File

import neskit as nk
from neskit.builder import python_source, serialize
from neskit.layouts import local_example, workshop
from neskit.starters import CATALOG, source

GROUPS = {
    "Inputs": (
        "button slider switch text_input select checkbox date_input choice form Field",
        "API_SPEC.md#reactive-controls",
    ),
    "Display": (
        "metric animated_metric pixel_banner progress badge title text bind_text bind_formula",
        "API_SPEC.md",
    ),
    "Data": (
        "table chart sales records Records data_upload csv_upload read_csv read_json read_xlsx export_data",
        "API_SPEC.md#data",
    ),
    "Layout": (
        "card grid tabs row column expander modal sidebar Theme",
        "API_SPEC.md#layout-forms-and-appearance",
    ),
    "State": ("State session_state derived task App", "develop.md"),
    "AI": (
        "chat Demo Model Provider History Chunk Source Usage Completion agent tool Tool Planner Audit",
        "ai.md",
    ),
}

# Description, Russian search terms and optional body of a standalone app.
ENTRIES = {
    "button": (
        "Run a callback on click.",
        "кнопка нажатие",
        'count = nk.State(0)\nnk.metric("Clicks", count)\nnk.button("Add one", lambda: count.update(lambda n: n + 1))',
    ),
    "slider": (
        "Pick a number in a range.",
        "ползунок диапазон",
        'level = nk.slider("Volume", 0, 100, value=65)\nnk.progress("Level", level)',
    ),
    "switch": (
        "Turn a setting on or off.",
        "переключатель",
        'on = nk.switch("Notifications", True)\nnk.text(nk.derived(lambda: "On" if on.get() else "Off", on))',
    ),
    "date_input": (
        "Choose a calendar date.",
        "дата календарь период",
        'day = nk.date_input("Date", "2026-01-01")\nnk.text(day)\nnk.button("Reset", day.reset)',
    ),
    "text_input": (
        "Collect a line or block of text.",
        "ввод текст поле",
        'name = nk.text_input("Name")\nnk.text(nk.derived(lambda: f"Hello, {name.get()}!", name))',
    ),
    "select": (
        "Choose from a dropdown.",
        "выбор список",
        'city = nk.select("City", ["London", "Paris", "Rome"])\nnk.text(city)',
    ),
    "checkbox": (
        "Mark an independent option.",
        "флажок галочка",
        'done = nk.checkbox("Reviewed", True)\nnk.button("Reset", done.reset)',
    ),
    "choice": (
        "Show options side by side.",
        "выбор варианты",
        'period = nk.choice(["Day", "Week", "Month"])\nnk.text(period)',
    ),
    "form": (
        "Submit validated fields together.",
        "форма отправка",
        'result = nk.State("")\nnk.form({"name": nk.Field("Name")}, lambda data: result.set(data["name"]))\nnk.text(result)',
    ),
    "Field": (
        "Require or validate a form value.",
        "поле проверка",
        'name = nk.Field("Team", max_length=32)\nnk.form({"team": name}, lambda values: print(values["team"]))',
    ),
    "pixel_banner": (
        "Show an interactive pixel cover.",
        "пиксельная обложка",
        'nk.pixel_banner("Studio pulse", accent="#1745df")',
    ),
    "animated_metric": (
        "Animate changes to an integer state.",
        "анимированный показатель",
        'orders = nk.State(40)\nnk.animated_metric("Orders", orders)\nnk.button("Add ten", lambda: orders.update(lambda n: n + 10))',
    ),
    "metric": (
        "Display a changing integer.",
        "метрика число",
        'nk.metric("Orders", nk.State(128))',
    ),
    "progress": (
        "Show completion as a percentage.",
        "прогресс процент",
        'nk.progress("Complete", nk.State(72))',
    ),
    "badge": ("Highlight a short status.", "метка статус", 'nk.badge("Ready")'),
    "title": ("Add a page heading.", "заголовок", 'nk.title("Weekly report")'),
    "text": ("Render plain or reactive text.", "текст", 'nk.text("Updated today")'),
    "bind_formula": (
        "Display a calculation from two numeric controls.",
        "формула вычисление калькулятор",
        'people = nk.slider("People", 0, 30, value=8)\nitems = nk.slider("Items each", 0, 10, value=3)\ntotal = nk.State("")\nnk.bind_formula(total, "Materials", "*", people, items)\nnk.text(total)',
    ),
    "bind_text": (
        "Update text from several controls.",
        "живой текст подстановка значения",
        'name = nk.text_input("Name")\nseats = nk.slider("Seats", 1, 10, value=2)\nsummary = nk.State("")\nnk.bind_text(summary, "{1} · Seats: {2}", name, seats)\nnk.text(summary)',
    ),
    "table": (
        "Search, sort and export rows.",
        "таблица данные поиск",
        'rows = nk.State([{"City": "Rome", "Orders": 12}, {"City": "Paris", "Orders": 36}])\nnk.table(rows, ["City", "Orders"], searchable=True, sortable=True, exports=("csv",))',
    ),
    "chart": (
        "Plot bars or a line.",
        "график диаграмма",
        'points = nk.State({"Mon": 12, "Tue": 36, "Wed": 25})\nnk.chart(points, kind="bar")',
    ),
    "sales": (
        "Compare named series.",
        "продажи график",
        'nk.sales({"East": [3, 5], "West": [8, 4]}, ["Mon", "Tue"])',
    ),
    "records": (
        "Normalize rows or a DataFrame.",
        "данные строки pandas polars",
        'rows = nk.records({"Day": ["Mon", "Tue"]})\nnk.table(nk.State(rows), ["Day"])',
    ),
    "Records": (
        "Type a list of flat records.",
        "строки тип",
        'rows: nk.Records = [{"Day": "Mon"}]\nnk.table(nk.State(rows), ["Day"])',
    ),
    "data_upload": (
        "Import CSV, JSON or XLSX.",
        "загрузка файл",
        'rows = nk.State([])\nnk.data_upload(rows, required=("City",))\nnk.table(rows, ["City"])',
    ),
    "csv_upload": (
        "Parse an uploaded CSV.",
        "загрузка файл",
        'rows = nk.State([])\nnk.csv_upload(rows, lambda data: data)\nnk.text(nk.derived(lambda: f"{len(rows.get())} rows", rows))',
    ),
    "read_csv": (
        "Decode UTF-8 CSV bytes.",
        "чтение файл",
        'rows = nk.read_csv(b"Day\\nMon\\n")\nnk.table(nk.State(rows), ["Day"])',
    ),
    "read_json": (
        "Read flat JSON data.",
        "чтение файл",
        """rows = nk.read_json(b'[{"Day":"Mon"}]')\nnk.table(nk.State(rows), ["Day"])""",
    ),
    "read_xlsx": ("Read a single Excel worksheet.", "чтение файл excel"),
    "export_data": (
        "Encode rows for download.",
        "экспорт скачать",
        'data = nk.export_data([{"Day": "Mon"}], "json")\nnk.text(data.decode())',
    ),
    "card": (
        "Group related content.",
        "карточка",
        'with nk.card("Today"):\n    nk.text("No meetings")',
    ),
    "grid": (
        "Arrange responsive columns.",
        "сетка колонки",
        'with nk.grid(2):\n    nk.text("Left")\n    nk.text("Right")',
    ),
    "tabs": (
        "Switch between panels.",
        "вкладки",
        'with nk.tabs("Day", "Week") as view:\n    with view.panel("Day"):\n        nk.text("Today")\n    with view.panel("Week"):\n        nk.text("This week")',
    ),
    "row": (
        "Place items horizontally.",
        "ряд строка",
        'with nk.row():\n    nk.badge("One")\n    nk.badge("Two")',
    ),
    "column": (
        "Stack elements vertically.",
        "колонка столбец",
        'with nk.column():\n    nk.text("First")\n    nk.text("Second")',
    ),
    "expander": (
        "Collapse optional details.",
        "раскрыть блок",
        'with nk.expander("Details"):\n    nk.text("Extra information")',
    ),
    "modal": (
        "Open a dialog from a button.",
        "окно диалог",
        'with nk.modal("Information") as dialog:\n    nk.text("Saved locally")\nnk.button("Details", dialog.open)',
    ),
    "sidebar": (
        "Add a collapsible drawer.",
        "меню панель",
        'with nk.sidebar("Filters"):\n    nk.checkbox("Active only")',
    ),
    "Theme": (
        "Set colors, spacing and type.",
        "тема цвет шрифт",
        'nk.title("Custom theme")',
    ),
    "State": (
        "Keep a value on this page.",
        "состояние",
        'value = nk.State(3)\nnk.metric("Items", value)\nnk.button("Clear", lambda: value.set(0))',
    ),
    "session_state": (
        "Share state across browser tabs.",
        "сессия состояние",
        'value = nk.session_state("items", 0)\nnk.metric("Items", value)\nnk.button("Add", lambda: value.update(lambda n: n + 1))',
    ),
    "derived": (
        "Compute a value from state.",
        "вычисление",
        'n = nk.slider("Units", 1, 10)\nnk.metric("Total", nk.derived(lambda: n.get() * 5, n))',
    ),
    "task": (
        "Start cancellable async work.",
        "задача фон",
        'import asyncio\n\nasync def work(progress):\n    progress(0.5)\n    await asyncio.sleep(1)\n    return "Done"\n\nnk.task("Start", work)',
    ),
    "App": (
        "Register pages and run the server.",
        "приложение запуск",
        'nk.title("Hello, Neskit")',
    ),
    "chat": (
        "Stream replies in a chat panel.",
        "чат диалог",
        'nk.chat(nk.Demo(), key="guide")',
    ),
    "Demo": ("Try chat without a model.", "чат демо", "nk.chat(nk.Demo())"),
    "Model": ("Configure a model endpoint.", "модель"),
    "Provider": ("Implement a streaming backend.", "модель"),
    "History": ("Type completed chat turns.", "история"),
    "Chunk": ("Stream text, sources or usage.", "поток"),
    "Source": ("Attach a reference to a reply.", "источник"),
    "Usage": ("Report token counts.", "токены"),
    "Completion": ("Read a complete model response.", "ответ"),
    "agent": ("Review a proposed tool call.", "агент"),
    "tool": ("Declare a permission and policy.", "инструмент"),
    "Tool": ("Inspect a registered tool.", "инструмент"),
    "Planner": ("Propose a tool and arguments.", "планировщик"),
    "Audit": ("Observe tool decisions.", "аудит"),
}

PREVIEWS = {
    "date_input": '<input aria-label="Date" type="date" value="2026-01-01">',
    "button": '<button class="nk-add">＋ Add one</button><output>0</output>',
    "slider": '<input aria-label="Volume" type="range" value="65"><output>65</output>',
    "switch": '<label><input type="checkbox" role="switch" checked> Notifications</label>',
    "text_input": '<input aria-label="Name" placeholder="Your name" maxlength="64">',
    "select": '<select aria-label="City"><option>London</option><option>Paris</option><option>Rome</option></select>',
    "checkbox": '<label><input type="checkbox" checked> Reviewed</label>',
    "choice": '<div class="nk-choice"><button aria-pressed="true">Day</button><button aria-pressed="false">Week</button><button aria-pressed="false">Month</button></div>',
    "metric": "Orders <strong>128</strong>",
    "progress": '<progress value="72" max="100" aria-label="Complete"></progress>72%',
    "badge": '<span class="nk-ready">● Ready</span>',
    "title": "<strong>Weekly report</strong>",
    "text": "Updated today",
    "chart": '<div class="nk-bars"><i></i><i></i><i></i></div>',
}

PLAYGROUND = {
    "slider",
    "button",
    "switch",
    "checkbox",
    "choice",
    "select",
    "text_input",
}


def slug(name):
    return ("type-" if name[0].isupper() else "") + name.lower()


def target(name, guide):
    if len(ENTRIES[name]) == 3:
        return f"reference/{slug(name)}.md"
    if name in {"agent", "tool", "Tool", "Audit", "Planner"}:
        return "ai.md#approve-a-tool"
    if name in {"Model", "Completion"}:
        return "ai.md#connect-a-model"
    return guide


def example(name):
    theme = ', theme=nk.Theme(mode="dark", radius=12)' if name == "Theme" else ""
    return f'''import neskit as nk

app = nk.App("Example · {name}"{theme})

@app.page("/")
def home():
{indent(ENTRIES[name][2], "    ")}

app.run()
'''


def reference(name, group, guide):
    if name == "Records":
        signature = "nk.Records = list[dict[str, str | int | float | bool | None]]"
    else:
        params = inspect.signature(getattr(nk, name))
        clean = [
            p.replace(annotation=inspect.Parameter.empty)
            for p in params.parameters.values()
        ]
        signature = f"nk.{name}{params.replace(parameters=clean, return_annotation=inspect.Signature.empty)}"
    if name in {"choice", "Field", "form", "expander"}:
        guide = (
            "API_SPEC.md#layout-forms-and-appearance"
            if name != "expander"
            else "API_SPEC.md#reactive-controls"
        )
    preview = (
        f'<div class="nk-demo">{PREVIEWS[name]}</div>\n\nBrowser preview · Python runs locally.'
        if name in PREVIEWS
        else ""
    )
    if name in PLAYGROUND:
        preview = f"""<section class="lab" data-widget="{name}">
  <div class="lab-head" hidden><strong>Playground</strong><button type="button">Reset defaults</button></div>
  <div class="lab-grid">
    <div class="settings" hidden></div>
    <div class="sample">
      <div class="sample-label"></div>
      <div class="nk-demo">{PREVIEWS[name]}</div>
    </div>
  </div>
  <div class="lab-message" role="status"></div>
</section>

Browser preview · Download the example to run Python locally."""
    return f"""---
title: nk.{name}
---

[API reference](../index.md#api-reference) / {group}

# nk.{name}

{ENTRIES[name][0]}

```python
{signature}
```

{preview}

## Working example

```python
{example(name)}```

[Download app.py](../downloads/reference/{slug(name)}/app.py){{ download="" .download }}

Run `neskit run app.py --open` in your [environment](../quickstart.md).

[Usage and constraints](../{guide}) · [Starter gallery](../gallery.md)
"""


def catalog():
    parts = []
    for group, (names, guide) in GROUPS.items():
        parts.append(
            f'<section class="nk-section" markdown="1" data-group="{group}">\n\n## {group}\n\n<div class="nk-cards" markdown="1">'
        )
        for name in names.split():
            description, keywords = ENTRIES[name][:2]
            preview = (
                f'<div class="nk-demo">{PREVIEWS[name]}</div>'
                if name in PREVIEWS
                else ""
            )
            parts.append(f"""<div class="nk-entry" data-terms="{keywords}" markdown="1">
{preview}

[nk.{name}]({target(name, guide)})

{description}

</div>""")
        parts.append("</div>\n</section>")
    return "\n\n".join(parts)


def on_files(files, config):
    from neskit.starters.finance import SAMPLE

    files.append(
        File.generated(
            config,
            "assets/favicon.svg",
            content=resources("neskit").joinpath("favicon.svg").read_bytes(),
        )
    )
    files.append(
        File.generated(
            config,
            "motion.css",
            content=resources("neskit").joinpath("motion.css").read_bytes(),
        )
    )
    files.append(File.generated(config, "downloads/ledger.csv", content=SAMPLE))
    for language in ("en", "ru"):
        draft = local_example(workshop(), russian=language == "ru")
        for name, content in (
            ("app.py", python_source(draft)),
            ("draft.json", serialize(draft)),
        ):
            files.append(
                File.generated(
                    config, f"downloads/workshop/{language}/{name}", content=content
                )
            )
    config.extra["sdk_version"] = nk.__version__
    names = [name for group, _ in GROUPS.values() for name in group.split()]
    if sorted(names) != sorted(nk.__all__) or set(names) != set(ENTRIES):
        raise ValueError("Update the reference catalog to match the public SDK")
    for group, (items, guide) in GROUPS.items():
        for name in items.split():
            if len(ENTRIES[name]) == 3:
                code = example(name)
                compile(code, f"{name}/app.py", "exec")
                files.append(
                    File.generated(
                        config, f"downloads/reference/{slug(name)}/app.py", content=code
                    )
                )
                files.append(
                    File.generated(
                        config,
                        target(name, guide),
                        content=reference(name, group, guide),
                    )
                )
    for name in CATALOG:
        files.append(
            File.generated(config, f"downloads/{name}.py", content=source(name))
        )


def roadmap(ru: bool) -> str:
    stages = {
        "a14": ("a14 · Connected data", "a14 · Данные и графики"),
        "a15": ("a15 · Dashboards", "a15 · Дашборды"),
        "a16": ("a16 · Project history", "a16 · История проектов"),
        "alpha": ("Local Alpha", "Локальная Alpha"),
        "beta": ("Beta · Business apps", "Beta · Бизнес-приложения"),
        "labs": ("Optional experiments", "Эксперименты"),
        "stable": ("1.0 · Stable", "1.0 · Стабильная версия"),
    }
    with (
        Path(__file__)
        .with_name("docs")
        .joinpath("downloads/roadmap.csv")
        .open(encoding="utf-8", newline="") as stream
    ):
        rows = list(csv.DictReader(stream))
    seen = set()
    for row in rows:
        key = row["ID"]
        if (
            None in row
            or not key.isalnum()
            or key in seen
            or row["Stage"] not in stages
            or not set(row["Depends"].split()) <= seen
        ):
            raise ValueError(f"Invalid roadmap item or dependency order: {key}")
        seen.add(key)
    search = "Найти задачу" if ru else "Find a task"
    all_stages = "Все этапы" if ru else "All stages"
    expand = "Раскрыть" if ru else "Expand"
    collapse = "Свернуть" if ru else "Collapse"
    parts = [
        f"""<div class="roadmap">
<div class="map-tools" hidden>
<input type="search" placeholder="{search}" aria-label="{search}">
<select aria-label="{all_stages}"><option value="">{all_stages}</option>"""
    ]
    for key, labels in stages.items():
        parts.append(f'<option value="{key}">{labels[ru]}</option>')
    parts.append(f"""</select><button type="button" data-expand="{expand}" data-collapse="{collapse}">{expand}</button>
<output aria-live="polite"></output></div>""")
    for stage, labels in stages.items():
        parts.append(f'<section data-stage="{stage}"><h3>{labels[ru]}</h3>')
        for row in rows:
            if row["Stage"] != stage:
                continue
            key = row["ID"]
            title = escape(row["Результат" if ru else "Outcome"])
            check = escape(row["Приёмка" if ru else "Acceptance"])
            links = " ".join(
                f'<a href="#{ref}">{ref}</a>' for ref in row["Depends"].split()
            )
            after = (
                ("После" if ru else "After")
                if links
                else ("Без зависимостей" if ru else "No dependencies")
            )
            info = escape(" · ".join(row[k] for k in ("Priority", "Area", "Size")))
            parts.append(f"""<details id="{key}"{" open" if key == "D01" else ""}>
<summary><b>{key}</b><span>{title}</span><small>{info}</small></summary>
<p><strong>{"Приёмка" if ru else "Acceptance"}:</strong> {check}.</p>
<p>{after} {links} <a href="#{key}">#{key}</a></p></details>""")
        parts.append("</section>")
    return "\n".join(parts) + "</div>"


def workshop_demo(russian: bool) -> str:
    draft = local_example(workshop(), russian=russian)
    blocks = {b.uid: b for b in draft.blocks}
    group = blocks["group"]
    preset = {s.target: int(s.value.split(":")[1]) for s in group.steps}
    controls = ""
    for uid in ("people", "portions"):
        b = blocks[uid]
        controls += f"""<label for="workshop-{uid}">{escape(b.label)} <span aria-hidden="true">{b.value}</span></label>
<input id="workshop-{uid}" type="range" min="0" max="100" value="{b.value}" data-preset="{preset[uid]}">
"""
    total = int(blocks["people"].value) * int(blocks["portions"].value)
    download = "Скачать" if russian else "Download"
    return f"""<div class="workshop">
{controls}<div class="workshop-total">{escape(blocks["total"].label)} <output for="workshop-people workshop-portions">{total}</output></div>
<div class="workshop-actions">
<button type="button" data-group>{escape(group.label)}</button>
<button type="button" data-reset>{escape(blocks["reset"].label)}</button>
</div>
<div role="status" hidden data-note="{escape(blocks["note"].label)}"></div>
<div class="workshop-actions">
<a href="../downloads/workshop/{draft.language}/app.py" download>{download} app.py</a>
<a href="../downloads/workshop/{draft.language}/draft.json" download>{download} draft.json</a>
</div>
</div>"""


def on_page_markdown(markdown, page, **kwargs):
    if page.file.src_uri in ("builder.md", "ru.md"):
        return markdown.replace(
            "<!-- workshop -->", workshop_demo(page.file.src_uri == "ru.md")
        )
    if page.file.src_uri in ("roadmap.md", "ru/roadmap.md"):
        return markdown.replace(
            "<!-- roadmap -->", roadmap(page.file.src_uri.startswith("ru/"))
        )
    if page.file.src_uri == "index.md":
        return markdown.replace("<!-- catalog -->", catalog())
    if page.file.src_uri != "gallery.md":
        return markdown
    for name, description in CATALOG.items():
        markdown += f"""
<section class="ok-starter" markdown="1">

## {name.title()}

{description}

```bash
neskit create my-{name} -t {name}
neskit dev my-{name}/app.py --open
```

[Download {name}.py](downloads/{name}.py){{ download="" }}

<details markdown="1">
<summary>Python source</summary>

```python
{source(name).rstrip()}
```

</details>
</section>

"""
    return markdown
