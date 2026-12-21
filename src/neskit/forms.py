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


def form(
    fields: dict[str, Field],
    on_submit: Callable[[dict[str, str]], None | Awaitable[None]],
    *,
    label: str = "Submit",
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

    async def submit() -> None:
        nonlocal pending
        if pending:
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
            result = on_submit(values)
            if inspect.isawaitable(result):
                await result
        except Exception:
            status.set_text(t("Submission failed", "Не удалось отправить форму"))
        finally:
            pending = False
            send.enable()

    send = ui.button(label, on_click=submit).props("no-caps")
    for control in controls.values():
        control.on("keydown.enter", submit)
