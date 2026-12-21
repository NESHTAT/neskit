import asyncio
import json
from dataclasses import replace

import pytest

from neskit import backup
from neskit.builder import FORMAT, Block, Draft, python_source, restore, serialize
from neskit.dataset import Sum, aggregate
from neskit.forms import Field, FormSpec
from neskit.records_table import RecordsTable, parse
from neskit.workspace import Workspace


def registration():
    fields = (
        Field("Class", kind="select", options=("Clay", "Paint, glaze", "'quoted'")),
        Field("Day", kind="date"),
        Field("Tools", kind="checkbox"),
        Field("Reminder", kind="switch", default="true"),
        Field("Notes", kind="textarea", default="Line 1\nLine 2"),
    )
    table = Block(
        "sqlite",
        "Bookings",
        "Class:text,Day:date,Tools:boolean,Reminder:boolean,Notes:text",
    )
    form = Block(
        "form",
        "Register",
        source=2,
        form_spec=FormSpec(fields, "Book", "Saved"),
        form_columns=tuple(f.label for f in fields),
    )
    return Draft((form, table))


def test_conditional_fields_roundtrip():
    fields = (
        Field("Channel", kind="select", options=("Email", "Phone")),
        Field("Reply", kind="switch", visible_when=(1, "Email")),
        Field(
            "Address",
            kind="email",
            visible_when=(1, "Email"),
            required_when=(2, "true"),
        ),
    )
    form = Block("form", "Contact", form_spec=FormSpec(fields, "Check", "OK"))
    draft = Draft((form,))
    raw = serialize(draft)
    assert restore(raw) == draft
    with pytest.raises(ValueError):
        restore(raw.replace(FORMAT, "neskit/36"))
    legacy = registration()
    assert restore(serialize(legacy).replace(FORMAT, "neskit/36")) == legacy
    source = python_source(draft)
    compile(source, "app.py", "exec")
    assert (
        "visible_when=(1, 'Email')" in source and "required_when=(2, 'true')" in source
    )
    for bad in (None, [], [True, "Email"], [3, "Email"], [1, "Missing"], [1, {}]):
        data = json.loads(raw)
        data["blocks"][0]["form_spec"]["fields"][1]["visible_when"] = bad
        with pytest.raises(ValueError):
            restore(json.dumps(data))
    with pytest.raises(ValueError, match="Disconnect"):
        Draft(
            (
                replace(form, source=2, form_columns=("Channel", "Reply", "Address")),
                Block("sqlite", "Responses", "Channel:text,Reply:boolean,Address:text"),
            )
        )


def test_advanced_form_export():
    draft = registration()
    raw = serialize(draft)
    assert restore(raw) == draft
    with pytest.raises(ValueError):
        restore(raw.replace(FORMAT, "neskit/35"))
    source = python_source(draft)
    compile(source, "app.py", "exec")
    assert "options=" in source and "Paint, glaze" in source
    for options in (None, "abc", [], ["x", "X"], ["A", None]):
        data = json.loads(raw)
        data["blocks"][0]["form_spec"]["fields"][0]["options"] = options
        with pytest.raises(ValueError):
            restore(json.dumps(data))
    form, table = draft.blocks
    for column in form.form_columns:
        schema = (
            table.value.replace(f"{column}:text", f"{column}:integer")
            .replace(f"{column}:date", f"{column}:text")
            .replace(f"{column}:boolean", f"{column}:text")
        )
        with pytest.raises(ValueError):
            Draft((form, replace(table, value=schema)))


def test_form_multiline_backup_and_chart(tmp_path):
    draft = registration()
    history = Workspace(tmp_path).create_draft("Booking", draft)
    table = draft.blocks[1]
    original = {
        "Class": "Clay",
        "Day": "2028-02-29",
        "Tools": "false",
        "Reminder": "true",
        "Notes": "one\ntwo",
    }

    async def run():
        records = RecordsTable(
            table.uid, table.value, path=history.directory / "app.sqlite3"
        )
        await records.submit_form(original)
        restored = tmp_path / "restored"
        restored.mkdir()
        backup.materialize(restored, backup.snapshot(history.directory, 0))
        copied = RecordsTable(table.uid, table.value, path=restored / "app.sqlite3")
        await copied.reload()
        assert records.entries == copied.entries
        assert copied.entries[0].data == {**original, "Tools": False, "Reminder": True}

    asyncio.run(run())
    assert (
        aggregate(
            [{"Group": "one\ntwo", "Count": 1}, {"Group": "one two", "Count": 2}],
            Sum("Group", "Count"),
        ).categories
        == 2
    )
    for bad in ("a\tb", "a\0b", "a\rb", "a\n" + "b" * 79):
        with pytest.raises(ValueError):
            parse("text", bad)
