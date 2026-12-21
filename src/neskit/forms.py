import inspect
import re
from collections.abc import Awaitable, Callable
from dataclasses import KW_ONLY, dataclass

from nicegui import ui

from .i18n import t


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

    def __post_init__(self) -> None:
        if not (
            isinstance(self.label, str)
            and self.label.strip()
            and _text(self.hint, 120, optional=True)
            and _text(self.default, 160, optional=True)
            and type(self.required) is bool
            and type(self.min_length) is int
            and type(self.max_length) is int
            and 0 <= self.min_length <= self.max_length <= 4096
            and self.max_length >= 1
            and self.kind in ("text", "email", "number")
            and (self.validate is None or callable(self.validate))
        ):
            raise ValueError("Invalid field configuration")
        if self.default and (
            not self.default.strip()
            or len(self.default) > self.max_length
            or self.error(self.default.strip())
        ):
            raise ValueError("Invalid field default")

    def _problem(self, value: str) -> str | None:
        if not value:
            return "Required" if self.required else None
        if len(value) < self.min_length:
            return "Too short"
        if len(value) > self.max_length:
            return "Too long"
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
    controls = {}
    for key, field in fields.items():
        # HTML counts UTF-16 units. Enforce the actual code point limit in error().
        control = (
            ui.input(field.label, value=field.default)
            .props(f"outlined maxlength={2 * field.max_length}")
            .classes("w-full")
        )
        if field.hint:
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
            values = {key: control.value.strip() for key, control in controls.items()}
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
                    controls[key].set_value(field.default)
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
    for control in controls.values():
        control.on("keydown.enter", submit)
        if clear_on_success:
            control.on_value_change(edited)
