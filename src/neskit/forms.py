import inspect
import re
from collections.abc import Awaitable, Callable
from dataclasses import KW_ONLY, dataclass
from datetime import date
from typing import Any

from nicegui import ui

from .i18n import t

_INPUTS = ("text", "email", "number")
_FLAGS = ("checkbox", "switch")


def _text(value: str, limit: int, *, optional: bool = False) -> bool:
    return (
        isinstance(value, str)
        and len(value) <= limit
        and value.isprintable()
        and (optional or bool(value.strip()))
    )


@dataclass(frozen=True)
class Field:
    label: str
    required: bool = True
    max_length: int = 256
    validate: Callable[[str], str | None] | None = None
    _: KW_ONLY
    hint: str = ""
    default: str = ""
    min_length: int = 0
    kind: str = "text"
    options: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not (
            isinstance(self.label, str)
            and self.label.strip()
            and _text(self.hint, 120, optional=True)
            and isinstance(self.default, str)
            and _text(
                self.default.replace("\n", " ")
                if self.kind == "textarea"
                else self.default,
                160,
                optional=True,
            )
            and type(self.required) is bool
            and type(self.min_length) is int
            and type(self.max_length) is int
            and 0 <= self.min_length <= self.max_length <= 4096
            and self.max_length >= 1
            and self.kind in (*_INPUTS, *_FLAGS, "select", "date", "textarea")
            and (
                self.kind not in _FLAGS or self.min_length <= 4 and self.max_length >= 5
            )
            and (self.kind != "date" or self.min_length <= 10 <= self.max_length)
            and (self.validate is None or callable(self.validate))
        ):
            raise ValueError("Invalid field configuration")
        if not (
            isinstance(self.options, tuple)
            and bool(self.options) == (self.kind == "select")
            and len(self.options) <= 24
            and all(
                _text(v, 80)
                and v == v.strip()
                and self.min_length <= len(v) <= self.max_length
                for v in self.options
            )
            and len({v.casefold() for v in self.options}) == len(self.options)
        ):
            raise ValueError(
                "Use 1–24 distinct options of up to 80 characters for a select field."
            )
        if self.default and (
            not self.default.strip()
            or len(self.default) > self.max_length
            or self.error(self._value(self.default))
        ):
            raise ValueError("Invalid field default")

    def _initial(self) -> str | bool | None:
        if self.kind in _FLAGS:
            return self.default == "true"
        return None if self.kind == "select" and not self.default else self.default

    def _value(self, raw: str | bool | None) -> str:
        if isinstance(raw, bool) and self.kind in _FLAGS:
            return "true" if raw else "false"
        value = raw if isinstance(raw, str) else ""
        if self.kind == "textarea":
            value = value.replace("\r\n", "\n").replace("\r", "\n")
        return value.strip() if self.kind in (*_INPUTS, "textarea") else value

    def _problem(self, value: str) -> str | None:
        if self.kind in _FLAGS and value not in ("true", "false"):
            return "Use true or false"
        if not value:
            return "Required" if self.required else None
        if len(value) < self.min_length:
            return "Too short"
        if len(value) > self.max_length:
            return "Too long"
        if self.kind == "select" and value not in self.options:
            return "Invalid option"
        if self.kind == "date":
            try:
                if date.fromisoformat(value).isoformat() != value:
                    return "Invalid date"
            except ValueError:
                return "Invalid date"
        if self.kind == "number" and not re.fullmatch(
            r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", value
        ):
            return "Invalid number"
        if self.kind == "email" and not re.fullmatch(
            r"[^@\s.]+(?:\.[^@\s.]+)*@[^@\s.]+(?:\.[^@\s.]+)+", value
        ):
            return "Invalid email"
        return None

    def error(self, value: str) -> str | None:
        return self._problem(value) or (
            self.validate(value) if value and self.validate else None
        )


@dataclass(frozen=True)
class FormSpec:
    fields: tuple[Field, ...]
    button: str
    success: str

    def __post_init__(self) -> None:
        if not (
            isinstance(self.fields, tuple)
            and 1 <= len(self.fields) <= 8
            and _text(self.button, 48)
            and _text(self.success, 160)
        ):
            raise ValueError("Invalid form configuration")
        labels: set[str] = set()
        for field in self.fields:
            if (
                type(field) is not Field
                or field.validate is not None
                or not _text(field.label, 64)
            ):
                raise ValueError("Invalid field configuration")
            key = field.label.strip().casefold()
            if key in labels:
                raise ValueError("Duplicate field label")
            labels.add(key)


class FieldError(ValueError):
    """A destination rejected this input before saving."""

    def __init__(self, key: str, kind: str):
        self.key = key
        self.kind = kind
        super().__init__("Invalid field value")

    def message(self) -> str:
        return {
            "integer": t(
                "Enter a whole number (up to 14 digits)",
                "Введите целое число до 14 цифр",
            ),
            "decimal": t("Enter a decimal number", "Введите десятичное число"),
            "date": t("Use YYYY-MM-DD", "Используйте ГГГГ-ММ-ДД"),
            "boolean": t("Use true, false, 1 or 0", "Введите да, нет, 1 или 0"),
        }.get(
            self.kind,
            t(
                "Enter 1–80 printable characters",
                "Введите от 1 до 80 печатных символов",
            ),
        )


def form(
    fields: dict[str, Field],
    on_submit: Callable[[dict[str, str]], None | Awaitable[None]],
    *,
    label: str = "Submit",
    clear_on_success: bool = False,
) -> None:
    if not fields:
        raise ValueError("Provide at least one field")
    controls: dict[str, Any] = {}
    for key, field in fields.items():
        control: Any
        if field.kind in _FLAGS:
            toggle = ui.checkbox if field.kind == "checkbox" else ui.switch
            control = toggle(field.label, value=field.default == "true")
            if field.hint:
                ui.label(field.hint).classes("text-caption")
        elif field.kind == "select":
            control = ui.select(
                list(field.options), label=field.label, value=field.default or None
            )
            control = control.props("outlined").classes("w-full")
            if not field.required or (
                clear_on_success and len(field.options) == 1 and field.default
            ):
                control.props("clearable")
        else:
            widget = ui.textarea if field.kind == "textarea" else ui.input
            # HTML counts UTF-16 units. Enforce the actual code point limit in error().
            props = f"outlined maxlength={2 * field.max_length}"
            if field.kind == "date":
                props = "outlined type=date stack-label"
            control = (
                widget(field.label, value=field.default).props(props).classes("w-full")
            )
        if field.hint and field.kind not in _FLAGS:
            control.props["hint"] = field.hint
        controls[key] = control
    status = ui.label().props('role="alert"')
    pending = False
    waiting_for_edit = False

    def edited() -> None:
        nonlocal waiting_for_edit
        if waiting_for_edit and not pending:
            waiting_for_edit = False
            send.enable()

    async def submit() -> None:
        nonlocal pending, waiting_for_edit
        if pending or waiting_for_edit:
            return
        pending = True
        send.disable()
        try:
            values = {key: fields[key]._value(c.value) for key, c in controls.items()}
            for key, field in fields.items():
                error = field.error(values[key])
                if error:
                    status.set_text(
                        f"{field.label}: {t(error) if field.validate is None else error}"
                    )
                    controls[key].run_method("focus")
                    return
            status.set_text("")
            if clear_on_success:
                for control in controls.values():
                    control.disable()
            result = on_submit(values)
            if inspect.isawaitable(result):
                await result
            if clear_on_success:
                for key, field in fields.items():
                    controls[key].set_value(field._initial())
                waiting_for_edit = True
        except FieldError as exc:
            if exc.key in fields:
                status.set_text(f"{fields[exc.key].label}: {exc.message()}")
                if clear_on_success:
                    controls[exc.key].enable()
                controls[exc.key].run_method("focus")
            else:
                status.set_text(t("Submission failed", "Не удалось отправить форму"))
        except Exception:
            status.set_text(t("Submission failed", "Не удалось отправить форму"))
        finally:
            if clear_on_success:
                for control in controls.values():
                    control.enable()
            pending = False
            if not waiting_for_edit:
                send.enable()

    send = ui.button(label, on_click=submit).props("no-caps")
    for key, control in controls.items():
        if fields[key].kind in _INPUTS:
            control.on("keydown.enter", submit)
        if clear_on_success:
            control.on_value_change(edited)
