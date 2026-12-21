from unittest.mock import Mock

import pytest

from neskit import forms
from neskit.forms import Field, FormSpec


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
