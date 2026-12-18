import inspect
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from nicegui import ui


@dataclass(frozen=True)
class Field:
    label: str
    required: bool = True
    max_length: int = 256
    validate: Callable[[str], str | None] | None = None

    def __post_init__(self) -> None:
        if not self.label.strip() or not 1 <= self.max_length <= 4096:
            raise ValueError("Invalid field configuration")

    def error(self, value: str) -> str | None:
        if not value:
            return "Required" if self.required else None
        if len(value) > self.max_length:
            return "Too long"
        return self.validate(value) if self.validate else None


def form(
    fields: dict[str, Field],
    on_submit: Callable[[dict[str, str]], None | Awaitable[None]],
    *,
    label: str = "Submit",
) -> None:
    if not fields:
        raise ValueError("Provide at least one field")
    controls = {
        key: ui.input(field.label)
        .props(f"outlined maxlength={field.max_length}")
        .classes("w-full")
        for key, field in fields.items()
    }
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
                    status.set_text(f"{field.label}: {error}")
                    controls[key].run_method("focus")
                    return
            status.set_text("")
            result = on_submit(values)
            if inspect.isawaitable(result):
                await result
        except Exception:
            status.set_text("Submission failed")
        finally:
            pending = False
            send.enable()

    send = ui.button(label, on_click=submit).props("no-caps")
    for control in controls.values():
        control.on("keydown.enter", submit)
