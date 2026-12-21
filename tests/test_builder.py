import ast
import asyncio
import json
from dataclasses import replace

import pytest

from neskit.block_style import BlockStyle
from neskit.builder import (
    FORMAT,
    TOOLS,
    Block,
    Draft,
    Page,
    Step,
    actions_draft,
    finance_draft,
    python_source,
    restore,
    serialize,
)
from neskit.components import Library, MissingBlock, component, read_component
from neskit.conditions import Rule
from neskit.forms import Field, FormSpec
from neskit.layouts import order_insights, workshop
from neskit.records_table import RecordsTable
from neskit.storage import PARENT
from neskit.theme import Theme
from neskit.theme_library import ThemeLibrary, read_theme
from neskit.workspace import Workspace


@pytest.mark.parametrize("stock", ["", "Balance"])
def test_parent_display_contract_and_storage(stock, tmp_path):
    parent = Block(
        "sqlite", "Customers", "Code:text,Name:text,Balance:integer", stock=stock
    )
    child = Block("sqlite", "Orders", "Note:text", parent_uid=parent.uid)

    def project(block):
        return Draft((parent,), pages=(Page("Orders", "/orders", (block,), 1),))

    old = project(child)
    legacy = (parent.uid, parent.value, parent.label)
    if stock:
        legacy += (stock,)
    assert child.parent_spec(old.links()) == legacy
    raw = serialize(old)
    assert "parent_display" not in raw
    assert restore(raw.replace(FORMAT, "neskit/32")) == old
    selected = replace(child, parent_display="Name")
    draft = project(selected)
    spec = (parent.uid, parent.value, parent.label, stock, "Name")
    assert selected.parent_spec(draft.links()) == spec
    raw = serialize(draft)
    assert json.loads(raw)["format"] == FORMAT
    assert restore(raw) == draft
    source = python_source(draft)
    assert f"parent={spec!r}" in source
    compile(source, "app.py", "exec")
    for field in ("Name", ""):
        data = json.loads(raw)
        data["format"] = "neskit/32"
        data["pages"][0]["blocks"][0]["parent_display"] = field
        with pytest.raises(ValueError):
            restore(json.dumps(data))

    async def check():
        path = tmp_path / "records.sqlite3"
        before = RecordsTable(child.uid, child.value, parent=legacy, path=path)
        await before.parent.write({"Code": "C1", "Name": "Ada", "Balance": "4"})
        await before.reload()
        key = before.parent.entries[0].id
        assert before.options == {key: f"C1 · {key[:8]}"}
        await before.write({"Note": "Example", PARENT: key})
        await before.reload()
        after = RecordsTable(child.uid, child.value, parent=spec, path=path)
        await after.reload()
        assert after.bucket == before.bucket
        assert after.parent.bucket == before.parent.bucket
        assert after.options == {key: f"Ada · {key[:8]}"}
        assert after.entries == before.entries
        assert after.entries[0].data[PARENT] == key

    asyncio.run(check())


def test_parent_display_rejects_invalid_fields():
    parent = Block("sqlite", "Items", "Name:text,Qty:integer", stock="Qty")
    child = Block("sqlite", "Notes", "Note:text", parent_uid=parent.uid)
    error = r"^Choose a valid parent display field\.$"
    for field in ("Missing", "Qty"):
        invalid = replace(child, parent_display=field)
        page = Page("Notes", "/notes", (invalid,), 1)
        with pytest.raises(ValueError, match=error):
            Draft((parent,), pages=(page,)).links()
    with pytest.raises(ValueError, match=error):
        replace(child, parent_uid="", parent_display="Name")
    with pytest.raises(ValueError, match=error):
        replace(child, parent_display=None)


def test_linked_charts_require_one_compatible_external_sqlite_source():
    project = order_insights()
    moved = project.with_screen(0, project.screen(0).reorder(1, 0))
    assert restore(serialize(moved)) == moved
    raw = json.loads(serialize(moved))
    raw["home"] = "Sales"
    assert "Sales / Sales ledger" in python_source(restore(json.dumps(raw)))
    for edit in ("missing", "ambiguous", "column", "legacy", "local"):
        broken = json.loads(serialize(moved))
        table = broken["blocks"][0]
        if edit == "missing":
            broken["blocks"].clear()
        elif edit == "ambiguous":
            broken["pages"].append(dict(name="Copy", path="/copy", blocks=[table]))
        elif edit == "column":
            table["value"] = table["value"].replace("Units:integer", "Units:text")
        elif edit == "legacy":
            broken["format"] = "neskit/11"
        else:
            broken["pages"][0]["blocks"].append(broken["blocks"].pop(0))
        with pytest.raises(ValueError):
            restore(json.dumps(broken))


def test_page_local_sources_and_routes():
    report = finance_draft()
    extra = Page("Отчёт", "/sales", report.blocks, 2)
    project = Draft(report.blocks, pages=(extra,), home="Today's overview")
    raw = serialize(project)
    assert restore(raw) == project
    code = python_source(project)
    compile(code, "app.py", "exec")
    assert code.count("data_3 = Dataset(") == 2
    assert code.count("with nk.grid(2)") == 1
    damaged = json.loads(raw)
    del damaged["pages"][0]["blocks"][2]
    with pytest.raises(ValueError):
        restore(json.dumps(damaged))
    for path in ["/", "/sales", "/docs", "/../file", "/a?x", "//host", "/{param}"]:
        with pytest.raises(ValueError):
            Draft((), pages=(extra, Page("Other", path, ())))
    with pytest.raises(ValueError):
        Draft((), pages=(Page("HOME", "/other", ()),))


def test_styled_grid_export_and_legacy_source():
    style = BlockStyle(80, 16, 34, "#2443B7", "#EAF0FF")
    title = Block("title", "Report", style=style)
    draft = Draft((title, Block("text", "Caption")), columns=2)
    restored = restore(serialize(draft))
    assert restored == draft
    code = python_source(restored)
    assert (
        "with BlockStyle(width=80, padding=16, size=34, color='#2443B7', background='#EAF0FF').frame():"
        in code
    )
    compile(code, "app.py", "exec")
    assert "BlockStyle" not in python_source(Draft((Block("title", "Old"),)))
    raw = json.loads(serialize(draft))
    for key, value in [
        ("background", "url(bad)"),
        ("color", "#abcd"),
        ("size", True),
        ("width", 24),
        ("motion", "rise;display:none"),
        ("duration", True),
        ("padding", 49),
        ("weight", True),
        ("weight", 900),
        ("radius", 49),
        ("position", "fixed"),
        ("align", "left;display:none"),
        ("border", "red"),
    ]:
        raw["blocks"][0]["style"] = {key: value}
        with pytest.raises(ValueError):
            restore(json.dumps(raw))


def test_design_export_and_old_motion():
    legacy = BlockStyle(motion="rise", duration=420)
    assert (
        legacy.source()
        == "BlockStyle(width=100, padding=0, size=0, color='', background='', motion='rise', duration=420)"
    )
    style = BlockStyle(
        width=75,
        position="right",
        align="center",
        weight=700,
        radius=18,
        border="#123ABC",
    )
    draft = Draft((Block("title", "Welcome", style=style),))
    assert restore(serialize(draft)) == draft
    with pytest.raises(ValueError):
        restore(serialize(draft).replace(FORMAT, "neskit/18"))
    assert (
        "position='right', align='center', weight=700, radius=18, border='#123ABC'"
        in python_source(draft)
    )


def test_container_bindings_and_export():
    group = Block("container", "Reading", "2", uid="card")
    count = Block("counter", "Books", "0", container_uid="card")
    action = Block("action", "Add five", "add:5", source=2, container_uid="card")
    draft = Draft((group, count, action, Block("text", "Outside")), columns=2)
    assert restore(serialize(draft)) == draft
    with pytest.raises(ValueError):
        restore(serialize(draft).replace(FORMAT, "neskit/19"))
    with pytest.raises(ValueError):
        draft.place(0, "card")
    with pytest.raises(ValueError):
        draft.place(1, "unknown")
    with pytest.raises(ValueError):
        Block("container", "Bad", "4")
    copies = draft.copies([0, 1, 2], 4)
    assert copies[1].container_uid == copies[0].uid != group.uid
    assert copies[2].source == 6
    moved = draft.reorder(0, 3)
    assert moved.blocks[1].source == 1
    code = python_source(moved)
    assert "with nk.card('Reading', responsive=True):" in code
    assert code.index("Outside") < code.index("Books")
    compile(code, "app.py", "exec")
    ungrouped = moved.reorder(3, None)
    assert ungrouped.children() == [0, 1, 2]
    assert ungrouped.blocks[0].label == "Outside"
    assert ungrouped.blocks[2].source == 2


def test_linked_chart_moves_and_legacy_drafts():
    old = restore(
        '{"format":"neskit/1","blocks":[{"kind":"slider","label":"Rate","value":"75"}]}'
    )
    assert old.columns == 1 and old.theme == "Monochrome"
    linked = Draft((*old.blocks, Block("chart", "Plan", "A:20", source=1)), 3, "Ink")
    moved = linked.reorder(0, 1)
    assert moved.blocks[0].source == 2
    assert restore(serialize(moved)) == moved
    assert moved.reorder(1, None).blocks[0].source == 0
    with pytest.raises(ValueError):
        Draft((Block("chart", "Plan", "A:20", source=1),))


def test_component_import_boundaries():
    for draft in (Draft(()), order_insights()):
        with pytest.raises(ValueError, match="single-page"):
            read_component(serialize(draft))
    with pytest.raises(ValueError, match="32 KiB"):
        read_component(serialize(workshop()) + " " * 32768)


def test_component_library(tmp_path):
    draft = workshop().wrap_group({"people", "portions", "total"}, "Materials")
    card = draft.blocks[1]
    with pytest.raises(MissingBlock, match="Participants"):
        component(draft, {"total"})
    assert component(draft, {"people"}).blocks[0].container_uid == ""
    library = Library(tmp_path)
    library.add("Materials", draft, {card.uid})
    with pytest.raises(ValueError, match="already"):
        library.add("materials", draft, {"people"})
    raw = Library(tmp_path).entries()["Materials"]
    saved = restore(raw)
    assert len(saved.blocks) == 4
    assert saved.children(saved.blocks[0].uid) == [1, 2, 3]
    assert saved.blocks[3].text_refs == tuple(b.uid for b in saved.blocks[1:3])
    assert "Large group" not in raw
    with pytest.raises(ValueError, match="changed"):
        library.remove("Materials", "stale")
    library.remove("Materials", raw)
    assert library.entries() == {}


def test_container_spacing_and_columns():
    style = BlockStyle(card_padding=0, card_gap=48, phone_columns=2, tablet_columns=3)
    draft = Draft((Block("container", "Card", "1", style=style),))
    assert restore(serialize(draft)) == draft
    assert "phone_columns=2" in python_source(draft)
    with pytest.raises(ValueError):
        restore(serialize(draft).replace(FORMAT, "neskit/27"))
    old = Draft((Block("container", "Card", "1", uid="card"),))
    assert restore(serialize(old).replace(FORMAT, "neskit/27")) == old
    for bad in (-2, 49, True, 2.5):
        with pytest.raises(ValueError):
            BlockStyle(card_gap=bad)
    with pytest.raises(ValueError):
        BlockStyle(phone_columns=4)


def test_wrap_nonadjacent_blocks():
    draft = Draft(
        (
            Block("title", "Workshop", uid="heading"),
            Block("slider", "People", "4", uid="people"),
            Block("action", "Add", "add:1", source=2, uid="add"),
            Block("text", "People: {1}", uid="note", text_refs=("people",)),
        )
    )
    grouped = draft.wrap_group({"note", "people"}, "Class")
    card = grouped.blocks[1]
    assert card.kind == "container"
    assert [grouped.blocks[i].uid for i in grouped.children(card.uid)] == [
        "people",
        "note",
    ]
    assert grouped.blocks[3].source == 3
    assert restore(serialize(grouped)) == grouped
    with pytest.raises(ValueError):
        grouped.wrap_group({"people", "note"}, "Nested")
    with pytest.raises(ValueError):
        grouped.wrap_group({card.uid, "heading"}, "Nested")
    flat = grouped.reorder(1, None)
    assert [b.uid for b in flat.blocks] == ["heading", "people", "note", "add"]
    assert flat.blocks[-1].source == 2


def test_paste_group_tracks_sources_and_children():
    original = Draft(
        (
            Block("slider", "People", "4", uid="people"),
            Block("container", "Card", "1", uid="card"),
            Block("action", "Add", "add:1", source=1, uid="add", container_uid="card"),
            Block("text", "Note", uid="note"),
        )
    )
    selected = frozenset({"card", "note"})
    moved = original.reorder(0, 3)
    pasted, ids = moved.paste_group(original, selected, 0)
    (child,) = pasted.children(ids[0])
    assert pasted.blocks[pasted.blocks[child].source - 1].uid == "people"
    assert pasted.blocks[child].uid != "add"
    assert restore(serialize(pasted)) == pasted
    with pytest.raises(ValueError, match="original source"):
        Draft(()).paste_group(original, selected, 0)


def test_group_move_remaps_sources():
    draft = Draft(
        (
            Block("slider", "People", "4", uid="people"),
            Block("action", "Add", "add:1", source=1, uid="add"),
            Block("counter", "Seats", "2", uid="seats"),
            Block("formula", "Total", "*", uid="total", text_refs=("people", "seats")),
        )
    )
    moved = draft.move_group({"seats", "people"}, 4)
    assert [b.uid for b in moved.blocks] == ["add", "total", "people", "seats"]
    assert moved.blocks[0].source == 3
    assert restore(serialize(moved)) == moved
    assert "value_3, value_4)" in python_source(moved)
    with pytest.raises(ValueError):
        draft.move_group({"people", "missing"}, 2)
    nested = Draft(
        (
            Block("container", "Card", "1", uid="card"),
            Block("text", "Inside", container_uid="card", uid="child"),
        )
    )
    with pytest.raises(ValueError):
        nested.move_group({"card", "child"}, 0)


def test_device_overrides():
    style = BlockStyle(
        width=50,
        position="right",
        tablet_width=75,
        phone_width=100,
        phone_position="center",
    )
    assert style.layout("tablet") == (75, "right")
    assert style.layout("phone") == (100, "center")
    draft = Draft((Block("text", "Note", style=style),))
    assert restore(serialize(draft)) == draft
    assert "phone_position='center'" in python_source(draft)
    with pytest.raises(ValueError):
        restore(serialize(draft).replace(FORMAT, "neskit/26"))
    for bad in (-1, 1, 24, 101, False):
        with pytest.raises(ValueError):
            BlockStyle(phone_width=bad)
    with pytest.raises(ValueError):
        BlockStyle(tablet_position="other")


def test_min_height_round_trip():
    draft = Draft((Block("text", "Note", style=BlockStyle(min_height=180)),))
    assert restore(serialize(draft)) == draft
    assert "min_height=180" in python_source(draft)
    with pytest.raises(ValueError):
        restore(serialize(draft).replace(FORMAT, "neskit/25"))
    for invalid in (-1, 1201, True):
        with pytest.raises(ValueError):
            BlockStyle(min_height=invalid)


def test_theme_library_snapshots(tmp_path):
    library = ThemeLibrary(tmp_path)
    original = Theme(font="mono", primary="#246688", width=1120)
    library.add(" Океан ", original)
    with pytest.raises(ValueError, match="already"):
        library.add("ОКЕАН", Theme())
    saved = ThemeLibrary(tmp_path).entries()["Океан"]
    assert saved == original == read_theme(saved.to_json().encode("utf-8-sig"))
    assert read_theme(b'{"gap": 8}') == Theme(gap=8)
    library.remove("Океан", saved)
    library.add("Океан", Theme())
    with pytest.raises(ValueError, match="changed"):
        library.remove("Океан", saved)
    for i in range(47):
        library.add(str(i), original)
    with pytest.raises(ValueError, match="full"):
        library.add("Overflow", original)
    assert len(library.entries()) == 48
    library.path.write_text("invalid")
    with pytest.raises(ValueError, match="Invalid theme library"):
        library.add("Overwrite", original)
    assert library.path.read_text() == "invalid"


def test_theme_import_boundaries():
    for raw in (
        b"{}",
        b"[]",
        b'{"blocks":[]}',
        b'{"gap":9,"gap":10}',
        b'{"primary":"red"}',
        b'{"radius":true}',
        b'{"width":720}' + b" " * 4096,
        bytes([255]),
    ):
        with pytest.raises(ValueError):
            read_theme(raw)


def test_project_theme_across_pages():
    project = Draft((), pages=(Page("Notes", "/notes", (Block("text", "Hello"),), 2),))
    assert project.base_theme().width == 1120
    tokens = Theme(primary="#154733", font="serif", width=980, radius=7, gap=16)
    edited = project.with_screen(
        1, Draft(project.pages[0].blocks, 2, custom_theme=tokens)
    )
    raw = serialize(edited)
    restored = restore(raw)
    assert restored.screen(0).custom_theme == restored.screen(1).custom_theme == tokens
    assert f"theme=nk.{tokens!r}" in python_source(restored)
    assert restore(serialize(project).replace(FORMAT, "neskit/31")) == project
    for bad in (
        raw.replace(FORMAT, "neskit/31"),
        raw.replace("#154733", "red;display:none"),
        raw.replace('"gap": 16', '"gap": false'),
    ):
        with pytest.raises(ValueError):
            restore(bad)


def test_field_events_and_cycles():
    a = Block("slider", "A", "1", uid="a")
    b = Block("counter", "B", "0", uid="b")
    c = Block("counter", "C", "0", uid="c")
    first = Block("action", "Count", "add:1", source=2, change_uid="a")
    second = Block("action", "Copy", "add:1", source=3, change_uid="b")
    draft = Draft((a, b, c, first, second))
    assert restore(serialize(draft)) == draft
    with pytest.raises(ValueError):
        restore(serialize(draft).replace(FORMAT, "neskit/30"))
    with pytest.raises(MissingBlock):
        component(draft, {b.uid, first.uid})
    copies = draft.copies([0, 1, 3])
    assert copies[2].change_uid == copies[0].uid
    code = python_source(draft.reorder(3, 0))
    compile(code, "app.py", "exec")
    assert code.index("value_2 = nk.slider") < code.index("value_2.on_change(click_1)")
    for bad in (
        Block("action", "Self", "reset", source=1, change_uid="a"),
        Block("action", "Back", "reset", source=1, change_uid="c"),
        Block(
            "action",
            "Extra",
            "show",
            source=1,
            change_uid="c",
            steps=(Step("a", "add:1"),),
        ),
        Block(
            "action",
            "Fallback",
            "hide",
            source=1,
            change_uid="c",
            guard="on:ready",
            else_steps=(Step("a", "reset"),),
        ),
    ):
        with pytest.raises(ValueError, match="loop"):
            Draft((*draft.blocks, Block("checkbox", "Ready", "On", uid="ready"), bad))
    with pytest.raises(ValueError, match="watch"):
        Draft((a, Block("action", "Bad", "add:1", source=1, change_uid="missing")))
    with pytest.raises(ValueError):
        Block("action", "Navigate", "page:/home", change_uid="a")


def test_compound_conditions():
    fields = (
        Block("slider", "Places", "10", uid="places"),
        Block("counter", "Booked", "9", uid="booked"),
        Block("text_input", "Code", uid="code"),
        Block("select", "Type", "Group, Solo", uid="type"),
    )
    rules = (
        Rule("booked", "<", other="places"),
        Rule("code", "==", other="type"),
        Rule("code", "!=", "O'Neil"),
    )
    button = Block("action", "Reserve", "add:1", source=2, guard="all", rules=rules)
    draft = Draft((*fields, button))
    assert restore(serialize(draft)) == draft
    with pytest.raises(ValueError):
        restore(serialize(draft).replace(FORMAT, "neskit/29"))
    with pytest.raises(MissingBlock):
        component(draft, {button.uid, "booked", "code", "places"})
    copies = draft.copies([0, 1, 2, 3, 4])
    assert copies[-1].guard_refs == {b.uid for b in copies[:-1]}
    code = python_source(draft)
    compile(code, "app.py", "exec")
    assert "value_2.get() < value_1.get() and input_3.get() == input_4.get()" in code
    for invalid in (
        Rule("code", ">", "A"),
        Rule("booked", "==", "1"),
        Rule("booked", "<", other="type"),
        Rule("booked", "<", other="missing"),
    ):
        with pytest.raises(ValueError):
            Draft(
                (
                    *fields,
                    Block(
                        "action",
                        "Check",
                        "add:1",
                        source=2,
                        guard="any",
                        rules=(invalid,),
                    ),
                )
            )
    with pytest.raises(ValueError):
        Rule("booked", "==", True)
    with pytest.raises(ValueError):
        Rule("booked", "unknown", 1)
    with pytest.raises(ValueError):
        Block("action", "Check", "add:1", source=2, guard="all", rules=rules * 2)


def test_conditional_actions():
    button = Block(
        "action",
        "Check",
        "add:1",
        source=3,
        guard="off:ready",
        else_steps=(Step("hint", "hide"),),
        else_message="Already done",
    )
    draft = Draft(
        (
            button,
            Block("checkbox", "Ready", "Off", uid="ready"),
            Block("counter", "Attempts", "0"),
            Block("text", "Hint", uid="hint"),
        )
    )
    assert restore(serialize(draft)) == draft
    with pytest.raises(ValueError):
        restore(serialize(draft).replace(FORMAT, "neskit/28"))
    with pytest.raises(ValueError):
        restore(serialize(draft).replace("off:ready", "off:hint"))
    with pytest.raises(ValueError):
        restore(serialize(draft).replace("off:ready", ""))
    with pytest.raises(MissingBlock):
        component(draft, {button.uid, draft.blocks[2].uid, "ready"})
    with pytest.raises(MissingBlock):
        component(draft, {button.uid, draft.blocks[2].uid, "hint"})
    copied = draft.copies([0, 1, 2, 3])
    assert copied[0].guard_uid == copied[1].uid
    assert copied[0].else_steps[0].target == copied[3].uid
    code = python_source(draft)
    compile(code, "app.py", "exec")
    assert "if not input_2.get():" in code
    assert (
        code.index("else:")
        < code.index("block_4.set_visibility(False)")
        < code.index("ui.notify(")
    )


def test_sequence_dependencies():
    button = Block(
        "action",
        "Start",
        "set:10",
        source=2,
        steps=(Step("count", "add:3"), Step("hint", "toggle")),
        message="Ready ' {ok}",
    )
    draft = Draft(
        (
            button,
            Block("slider", "People", "0"),
            Block("counter", "Count", "0", uid="count"),
            Block("text", "Note", uid="hint"),
        )
    )
    moved = draft.reorder(2, 0)
    assert restore(serialize(moved)) == moved
    code = python_source(moved)
    compile(code, "app.py", "exec")
    assert (
        code.index("value_3.set(10)")
        < code.index("value_1.update(lambda n: n + 3)")
        < code.index("block_4.set_visibility")
        < code.index("ui.notify(")
    )
    copy = draft.copies([0, 1, 2, 3])
    assert copy[0].steps[0].target == copy[2].uid
    with pytest.raises(ValueError):
        draft.reorder(2, None)
    with pytest.raises(ValueError):
        restore(serialize(draft).replace(FORMAT, "neskit/24"))
    with pytest.raises(ValueError):
        Step("count", "page:/")
    with pytest.raises(ValueError):
        Draft(
            (
                button,
                Block("slider", "People", "0"),
                Block("text", "Bad", uid="count"),
                Block("text", "Note", uid="hint"),
            )
        )


def test_formula_references():
    total = Block("formula", "Materials", "*", text_refs=("people", "items"))
    people = Block("slider", "People", "8", uid="people")
    items = Block("counter", "Items", "3", uid="items")
    draft = Draft((total, people, items)).reorder(1, 2)
    assert restore(serialize(draft)) == draft
    assert (
        "nk.bind_formula(text_1, 'Materials', '*', value_3, value_2)"
        in python_source(draft)
    )
    with pytest.raises(ValueError):
        restore(serialize(draft).replace(FORMAT, "neskit/23"))
    with pytest.raises(ValueError):
        Draft((total, people, Block("text_input", "Items", uid="items")))
    with pytest.raises(ValueError):
        Block("formula", "Unsupported", "**", text_refs=("people", "items"))
    with pytest.raises(ValueError):
        draft.reorder(1, None)


def test_live_text_forward_refs_and_copies():
    draft = Draft(
        (
            Block("container", "Signup", "1", uid="card"),
            Block("text", "{1} · {2}", text_refs=("name", "n"), container_uid="card"),
            Block("text_input", "Name", uid="name", container_uid="card"),
            Block("slider", "Seats", "2", uid="n", container_uid="card"),
        )
    )
    moved = draft.reorder(2, 3)
    assert restore(serialize(moved)) == moved
    code = python_source(moved)
    compile(code, "app.py", "exec")
    assert "input_4, value_3)" in code
    group, summary, n, name = moved.copies([0, 1, 2, 3])
    assert summary.text_refs == (name.uid, n.uid)
    assert summary.container_uid == group.uid
    with pytest.raises(ValueError):
        draft.reorder(2, None)
    with pytest.raises(ValueError):
        restore(serialize(draft).replace(FORMAT, "neskit/22"))
    with pytest.raises(ValueError):
        Draft((Block("text", "{1}", text_refs=("missing",)),))
    with pytest.raises(ValueError):
        Block("text", "{0}", text_refs=("name",))
    assert "bind_text" not in python_source(Draft((Block("text", "Literal {1}"),)))


def test_conditional_layout():
    card = Block("container", "Details", "2", uid="card")
    field = Block("text_input", "Name", uid="name", container_uid="card")
    hint = Block("text", "Enter name", when="off:name", container_uid="card")
    draft = Draft((card, hint, field))
    assert restore(serialize(draft)) == draft
    copy = draft.copies([0, 1, 2])
    assert copy[1].condition_uid == copy[2].uid != "name"
    assert draft.reorder(2, 0).blocks[2].condition_uid == "name"
    compile(python_source(draft), "app.py", "exec")
    with pytest.raises(ValueError):
        restore(serialize(draft).replace(FORMAT, "neskit/21"))
    with pytest.raises(ValueError):
        draft.reorder(2, None)
    with pytest.raises(ValueError):
        Draft((Block("container", "Loop", "1", uid="card", when="on:name"), field))
    with pytest.raises(ValueError):
        Draft(
            (
                Block("switch", "First", "On", uid="a", when="off:b"),
                Block("checkbox", "Second", "Off", uid="b", when="on:a"),
            )
        )
    with pytest.raises(ValueError):
        Draft((*draft.blocks, Block("action", "Hide", "hide", source=2)))
    with pytest.raises(ValueError):
        Block("text", "Invalid", when="on:foo()")


def test_visual_actions_and_routes():
    draft = Draft(
        (
            Block("action", "Details", "toggle:hidden", source=2),
            Block("container", "Notes", "1"),
            Block("action", "Next", "page:/more"),
        ),
        pages=(Page("More", "/more", (Block("action", "Back", "page:/"),)),),
    )
    assert restore(serialize(draft)) == draft
    assert draft.reorder(1, 0).visibility_targets() == {1: False}
    code = python_source(draft)
    compile(code, "app.py", "exec")
    assert "block_2.set_visibility(False)" in code
    assert "app.navigate('/more')" in code
    with pytest.raises(ValueError):
        restore(serialize(draft).replace(FORMAT, "neskit/20"))
    with pytest.raises(ValueError):
        serialize(draft.screen(0))
    with pytest.raises(ValueError):
        Draft((Block("action", "Self", "hide", source=1),))
    for path in ("/", "//example.org", "/missing", "/../more", "https://example.org"):
        with pytest.raises(ValueError):
            serialize(Draft((Block("action", "Open", "page:" + path),)))


def test_actions_keep_target_and_reject_invalid_bindings():
    draft = actions_draft().reorder(1, 6)
    assert restore(serialize(draft)) == draft
    assert all(b.source == 7 for b in draft.blocks[1:6])
    with pytest.raises(ValueError):
        draft.reorder(6, None)
    raw = json.loads(serialize(draft))
    for key, value in [
        ("source", "plan"),
        ("source", "raise"),
        ("source", None),
        ("value", "set:101"),
        ("value", "add:-1"),
        ("value", "set:1;print(1)"),
        ("value", "reset:10"),
    ]:
        invalid = json.loads(json.dumps(raw))
        invalid["blocks"][1][key] = value
        with pytest.raises(ValueError):
            restore(json.dumps(invalid))


def test_form_table_dependencies_and_export():
    table = Block("sqlite", "Orders", "Customer:text,Units:integer")
    spec = FormSpec((Field("Seats", kind="number"), Field("Name")), "Save", "Saved")
    form = Block(
        "form", "Book", source=2, form_spec=spec, form_columns=("Units", "Customer")
    )
    draft = Draft((form, table))
    raw = serialize(draft)
    assert restore(raw) == draft
    assert json.loads(raw)["blocks"][0]["source"] == table.uid
    with pytest.raises(ValueError):
        restore(raw.replace(FORMAT, "neskit/34"))
    detached = replace(form, source=0, form_columns=())
    old = Draft((detached,))
    assert restore(serialize(old).replace(FORMAT, "neskit/34")) == old
    assert "submit_form" not in python_source(old)
    source = python_source(draft)
    compile(source, "app.py", "exec")
    assert "await data_2.submit_form(values)" in source
    assert "'Units': nk.Field('Seats'" in source
    assert "clear_on_success=True" in source
    assert draft.reorder(1, 0).blocks[1].source == 1
    with pytest.raises(ValueError):
        draft.reorder(1, None)
    with pytest.raises(MissingBlock):
        component(draft, {form.uid})
    pair = component(draft, {form.uid, table.uid})
    assert pair.blocks[0].source == 2 and pair.blocks[1].uid != table.uid
    pasted, _ = draft.paste_group(draft, frozenset({form.uid, table.uid}), 2)
    assert pasted.blocks[2].source == 4
    for bad_field in (
        Field("Mail", kind="email"),
        Field("Count", default="1.5"),
        Field("Code", min_length=16),
    ):
        invalid = replace(spec, fields=(bad_field, Field("Name")))
        with pytest.raises(ValueError):
            Draft((replace(form, form_spec=invalid), table))
    for bad in (
        replace(table, stock="Units"),
        replace(table, value="Customer:text,Count:integer"),
        Block("text", "x"),
    ):
        with pytest.raises(ValueError):
            Draft((form, bad))
    for columns in (
        ("Units", "Units"),
        ("Units", "Missing"),
        ("Units",),
        ("", "Units"),
    ):
        with pytest.raises(ValueError):
            Draft((replace(form, form_columns=columns), table))
    with pytest.raises(ValueError):
        Draft(
            (
                replace(
                    form,
                    form_spec=replace(spec, fields=(Field("A", False), Field("B"))),
                ),
                table,
            )
        )


def test_normalized_form_size_limit():
    spec = FormSpec(
        tuple(Field(str(i), hint="ю" * 120, default="д" * 160) for i in range(8)),
        "ok",
        "Ok",
    )
    draft = Draft(tuple(Block("form", str(i), form_spec=spec) for i in range(6)))
    raw = serialize(draft)
    assert len(raw.encode()) > 32768
    data = json.loads(raw)
    for block in data["blocks"]:
        for field in block["form_spec"]["fields"]:
            for key in ("kind", "required", "min_length", "max_length"):
                field.pop(key)
    compact = json.dumps(data, ensure_ascii=False)
    assert len(compact.encode()) <= 32768
    with pytest.raises(ValueError):
        restore(compact)


def test_visual_form_export_and_restore():
    literal = "' ); print('not code') #"
    spec = FormSpec(
        (Field("Name", hint=literal), Field("Seats", kind="number", default="2")),
        "Check",
        literal,
    )
    draft = Draft((Block("form", "Reservation", form_spec=spec),))
    raw = serialize(draft)
    assert restore(raw) == draft
    assert "validate" not in raw
    source = python_source(draft)
    compile(source, "app.py", "exec")
    assert "nk.form(" in source and "nk.Field(" in source
    assert not any(
        isinstance(n, ast.Name) and n.id == "print" for n in ast.walk(ast.parse(source))
    )
    with pytest.raises(ValueError):
        restore(raw.replace(FORMAT, "neskit/33"))
    for key, value in [
        ("validate", None),
        ("kind", "python"),
        ("required", 1),
        ("max_length", True),
        ("unknown", "x"),
    ]:
        data = json.loads(raw)
        data["blocks"][0]["form_spec"]["fields"][0][key] = value
        with pytest.raises(ValueError):
            restore(json.dumps(data))
    with pytest.raises(ValueError):
        Block("form", "Missing")
    with pytest.raises(ValueError):
        Block("text", "Invalid", form_spec=spec)


def test_builder_round_trip(tmp_path):
    literal = """Title ' " ); print('not code') #"""
    blocks = (
        Block("title", literal),
        *(
            Block(
                k,
                v[1],
                v[2],
                source=list(TOOLS).index("slider") + 2 if k == "action" else 0,
                uid=k,
                text_refs=("slider", "counter") if k == "formula" else (),
                form_spec=FormSpec((Field("Name"),), "Send", "OK")
                if k == "form"
                else None,
            )
            for k, v in TOOLS.items()
        ),
    )
    manager = Workspace(tmp_path)
    draft = Draft(blocks)
    manager.create_draft("demo", draft)
    restored = Workspace(tmp_path).projects["demo"]
    assert restored.template == "builder"
    assert restore((restored.directory / "draft.json").read_text()) == draft
    script = (restored.directory / "app.py").read_text()
    tree = ast.parse(script)
    assert any(
        isinstance(n, ast.Constant) and n.value == literal for n in ast.walk(tree)
    )
    assert not any(isinstance(n, ast.Name) and n.id == "print" for n in ast.walk(tree))
    assert python_source(restore(serialize(draft))) == script


@pytest.mark.parametrize(
    "kind,value",
    [
        ("__dict__", ""),
        ("progress", "101"),
        ("slider", "0.5"),
        ("counter", "-1"),
        ("chart", "A:NaN"),
        ("chart", "A:1,A:2"),
        ("date_input", "2026-02-29"),
        ("select", "Red, Red"),
        ("switch", True),
    ],
)
def test_invalid_draft(kind, value):
    raw = {
        "format": "neskit/1",
        "blocks": [{"kind": kind, "label": "Test", "value": value}],
    }
    with pytest.raises(ValueError):
        restore(json.dumps(raw))
