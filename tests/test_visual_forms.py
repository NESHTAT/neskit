import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from neskit import forms
from neskit.forms import Field, FormSpec
from neskit.records_table import RecordsTable


def test_form_sqlite_types_and_failure(tmp_path):
    async def run():
        path = tmp_path / "app.sqlite3"
        schema = "Name:text,Units:integer,Amount:decimal,Day:date,Active:boolean"
        records = RecordsTable("orders", schema, path=path)
        values = {
            "Units": "2",
            "Day": "2028-02-29",
            "Active": "нет",
            "Name": " Demo ",
            "Amount": "3.50",
        }
        for key, bad in [
            ("Name", "x" * 81),
            ("Day", "2027-02-29"),
            ("Units", "1.5"),
            ("Active", "unknown"),
            ("Amount", "NaN"),
        ]:
            with pytest.raises(forms.FieldError) as error:
                await records.submit_form({**values, key: bad})
            assert error.value.key == key
        assert not path.exists()
        await records.submit_form(values)
        reopened = RecordsTable("orders", schema, path=path)
        await reopened.reload()
        assert len(reopened.entries) == 1
        assert reopened.entries[0].data == {
            "Units": 2,
            "Day": "2028-02-29",
            "Active": False,
            "Name": "Demo",
            "Amount": "3.50",
        }
        reopened.write = AsyncMock(side_effect=OSError)
        with pytest.raises(OSError):
            await reopened.submit_form(values)
        assert not reopened.busy
        await reopened.reload()
        assert reopened.entries == records.entries

    asyncio.run(run())


def test_records_form(monkeypatch):
    records = RecordsTable("demo", "Active:boolean")
    ui = Mock()
    monkeypatch.setattr(forms, "ui", ui)
    monkeypatch.setattr(forms, "t", lambda en, ru="": en)
    control = ui.input.return_value.props.return_value.classes.return_value

    async def save(values):
        assert control.disable.called
        await submit()
        await records.submit_form(values)

    forms.form({"Active": Field("Active", default="0")}, save, clear_on_success=True)
    submit = ui.button.call_args.kwargs["on_click"]
    control.value = "maybe"
    asyncio.run(submit())
    control.run_method.assert_called_once_with("focus")
    control.set_value.assert_not_called()
    assert not records.entries
    control.value = "ДА"
    asyncio.run(submit())
    assert len(records.entries) == 1
    assert records.view.get()[0]["Active"] is True
    control.set_value.assert_called_once_with("0")
    control.value = "0"
    asyncio.run(submit())
    assert len(records.entries) == 1
    control.value = "1"
    control.on_value_change.call_args.args[0]()
    asyncio.run(submit())
    assert len(records.entries) == 2
    records.reload = AsyncMock(side_effect=RuntimeError("internal"))
    asyncio.run(records.submit_form({"Active": "нет"}))
    assert records.entries[0].data["Active"] is False
    with pytest.raises(ValueError):
        asyncio.run(records.submit_form({"Active": "1", "extra": "2"}))
    assert len(records.entries) == 3


def test_unicode_length(monkeypatch):
    ui = Mock()
    monkeypatch.setattr(forms, "ui", ui)
    field = Field("Name", max_length=2, default="😀😀")
    assert field.error("😀😀") is None
    assert field.error("😀😀😀")
    forms.form({"name": field}, lambda values: None)
    ui.input.return_value.props.assert_called_once_with("outlined maxlength=4")


def test_callable_validates_nonempty_default_only():
    check = Mock(return_value="Rejected")
    Field("Name", validate=check, default="")
    check.assert_not_called()
    with pytest.raises(ValueError):
        Field("Name", validate=check, default="bad")
    check.assert_called_once_with("bad")
    check.return_value = None
    assert Field("Name", validate=check, default="ok").default == "ok"
    check.assert_called_with("ok")


def test_sdk_compatibility():
    check = Mock(return_value="Custom error")
    field = Field("Name", False, 8, check, min_length=2)
    assert field.error("") is None
    assert field.error("x") and field.error("123456789")
    check.assert_not_called()
    assert field.error("ok") == "Custom error"
    check.assert_called_once_with("ok")
    assert Field("x" * 100).error("ok") is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"label": " "},
        {"hint": "x" * 121},
        {"hint": "\0"},
        {"default": "x" * 161},
        {"default": " "},
        {"required": 1},
        {"max_length": True},
        {"max_length": 0},
        {"max_length": 4097},
        {"min_length": -1},
        {"min_length": 1.0},
        {"min_length": 3, "max_length": 2},
        {"kind": "url"},
        {"validate": "regex"},
        {"default": "x", "min_length": 2},
        {"default": "a@", "kind": "email"},
        {"default": "1e2", "kind": "number"},
    ],
)
def test_invalid_field(kwargs):
    with pytest.raises(ValueError):
        Field(**{"label": "Name", **kwargs})


def test_number_and_email():
    number = Field("Amount", kind="number")
    for value in ("NaN", "inf", "1e3", "1_2", "1,5", ".", "+", "1 2", "１２"):
        assert number.error(value)
    for value in ("0", "-12", "+7.5", ".5"):
        assert number.error(value) is None
    email = Field("Email", kind="email", required=False)
    for value in ("", "user+tag@example.org", "a.b@example.co.uk"):
        assert email.error(value) is None
    for value in ("a", "a@b", "@a.b", "a@@b.c", "a b@x.y", "a@b..c"):
        assert email.error(value)


def test_spec_limits():
    fields = tuple(Field(str(i)) for i in range(8))
    FormSpec(fields, "b" * 48, "s" * 160)
    for invalid in (
        (),
        fields + (Field("nine"),),
        (Field("Имя"), Field(" имя ")),
        (Field("x" * 65),),
        (Field("Name", validate=lambda value: None),),
    ):
        with pytest.raises(ValueError):
            FormSpec(invalid, "Send", "Done")
    for button, success in [
        ("", "Done"),
        ("b" * 49, "Done"),
        ("Send", ""),
        ("Send", "s" * 161),
    ]:
        with pytest.raises(ValueError):
            FormSpec(fields, button, success)
