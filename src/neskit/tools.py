"""Single-action tool proposals. The model never gets an execution handle."""

import asyncio
import hashlib
import inspect
import json
import logging
import re
import secrets
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, get_type_hints

from nicegui import ui
from pydantic import BaseModel, ConfigDict, create_model

Policy = Callable[[dict[str, Any]], bool]


class Planner(Protocol):
    async def propose(self, prompt: str, tools: Sequence[dict]) -> tuple[str, str]: ...


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    permission: str
    visible: tuple[str, ...]
    show_result: bool
    schema: type[BaseModel]
    authorize: Policy
    function: Callable[..., Any]

    def specification(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.schema.model_json_schema(),
            },
        }


def tool(
    *,
    permission: str,
    authorize: Policy,
    visible: tuple[str, ...] = (),
    show_result: bool = False,
) -> Callable[[Callable[..., Any]], Tool]:
    """Declare a local tool. Its docstring is sent to the configured planner."""

    def decorate(fn: Callable[..., Any]) -> Tool:
        name = fn.__name__
        description = inspect.getdoc(fn)
        if (
            not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,63}", name)
            or not description
            or not permission.strip()
        ):
            raise ValueError("Provide a named function, docstring and permission")
        if inspect.iscoroutinefunction(authorize):
            raise TypeError("Tool policy must be synchronous")
        hints = get_type_hints(fn, include_extras=True)
        fields: dict[str, Any] = {}
        for arg, p in inspect.signature(fn).parameters.items():
            if (
                p.kind not in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)
                or arg not in hints
                or arg.startswith("_")
            ):
                raise TypeError("Tools require named, typed arguments")
            fields[arg] = (hints[arg], ... if p.default is p.empty else p.default)
        if not set(visible) <= fields.keys():
            raise ValueError("Unknown display field")
        schema = create_model(
            f"{name}Args",
            __config__=ConfigDict(
                extra="forbid", strict=True, allow_inf_nan=False, validate_default=True
            ),
            **fields,
        )
        return Tool(
            name, description, permission, visible, show_result, schema, authorize, fn
        )

    return decorate


@dataclass(frozen=True)
class Audit:
    action_id: str
    tool: str
    permission: str
    digest: str
    status: str
    timestamp: float


def _log(event: Audit) -> None:
    logging.getLogger("neskit.audit").info("%s", event)


def _unique(items: list[tuple[str, Any]]) -> dict:
    values = dict(items)
    if len(values) != len(items):
        raise ValueError("Duplicate tool argument")
    return values


@dataclass
class _Action:
    owner: object = field(repr=False)
    tool: Tool
    arguments: str = field(repr=False)
    deadline: float
    audit: Callable[[Audit], None] = field(repr=False)
    id: str = field(default_factory=lambda: secrets.token_urlsafe(24), init=False)
    consumed: bool = field(default=False, init=False)

    @classmethod
    def prepare(
        cls,
        owner: object,
        registry: dict[str, Tool],
        name: str,
        raw: str,
        ttl: float,
        audit: Callable[[Audit], None],
    ) -> "_Action":
        if name not in registry or not isinstance(raw, str) or len(raw) > 8192:
            raise ValueError("Unknown tool or invalid input")
        selected = registry[name]
        data = json.loads(raw, object_pairs_hook=_unique)
        model = selected.schema.model_validate(data, strict=True)
        canonical = json.dumps(
            model.model_dump(mode="json"),
            sort_keys=True,
            allow_nan=False,
            separators=(",", ":"),
        )
        action = cls(owner, selected, canonical, time.monotonic() + ttl, audit)
        if selected.authorize(json.loads(canonical)) is not True:
            action.record("denied")
            raise PermissionError("Not permitted")
        action.record("proposed")
        return action

    def record(self, status: str) -> None:
        digest = hashlib.sha256(self.arguments.encode()).hexdigest()
        self.audit(
            Audit(
                self.id,
                self.tool.name,
                self.tool.permission,
                digest,
                status,
                time.time(),
            )
        )

    def display(self) -> dict:
        values = json.loads(self.arguments)
        return {k: values[k] for k in self.tool.visible}

    def cancel(self, reason: str = "cancelled") -> None:
        if not self.consumed:
            self.consumed = True
            self.record(reason)

    async def execute(self, owner: object, action_id: str) -> Any:
        if (
            self.consumed
            or owner is not self.owner
            or not secrets.compare_digest(action_id, self.id)
        ):
            raise PermissionError("Invalid approval")
        self.consumed = True  # consume before any await, including concurrent clicks
        if time.monotonic() >= self.deadline:
            self.record("expired")
            raise TimeoutError("Approval expired")
        model = self.tool.schema.model_validate_json(self.arguments, strict=True)
        if self.tool.authorize(json.loads(self.arguments)) is not True:
            self.record("denied")
            raise PermissionError("Permission revoked")
        kwargs = {k: getattr(model, k) for k in self.tool.schema.model_fields}
        self.record("approved")
        try:
            if inspect.iscoroutinefunction(self.tool.function):
                result = await self.tool.function(**kwargs)
            else:
                result = await asyncio.to_thread(self.tool.function, **kwargs)
        except asyncio.CancelledError:
            self.record("cancel_requested")
            raise
        except Exception:
            self.record("failed")
            raise
        self.record("completed")
        return result


def agent(
    planner: Planner,
    *,
    tools: Sequence[Tool],
    approval_ttl: int = 90,
    audit: Callable[[Audit], None] = _log,
) -> None:
    """One user request → one proposal → one human decision. No autonomous loop."""
    registry = {t.name: t for t in tools}
    if not registry or len(registry) != len(tools) or not 1 <= approval_ttl <= 600:
        raise ValueError("Provide unique tools and an approval TTL of 1–600 seconds")
    client = ui.context.client
    pending: _Action | None = None
    running: asyncio.Task | None = None
    expiry: asyncio.TimerHandle | None = None
    removed = False
    prompt = ui.input("Request").props("outlined maxlength=2000").classes("w-full")
    status = ui.label("Ready").props('role="status"')
    controls = ui.row()
    panel = ui.column().classes("w-full")
    activity = (
        ui.column()
        .classes("w-full gap-2")
        .props('role="log" aria-label="Tool activity"')
    )

    def reset(message: str) -> None:
        nonlocal pending, expiry
        if expiry:
            expiry.cancel()
            expiry = None
        pending = None
        if not removed:
            status.set_text(message)
            panel.clear()
            ask.enable()
            prompt.enable()
            cancel.disable()

    def stop() -> None:
        if running:
            running.cancel()
        elif pending:
            pending.cancel()
            reset("Cancelled")

    def dispose() -> None:
        nonlocal removed
        removed = True
        stop()

    def expire(action: _Action) -> None:
        if pending is action and not action.consumed:
            action.cancel("expired")
            reset("Approval expired")

    async def approve(action: _Action) -> None:
        nonlocal running
        if running or action is not pending or action.consumed or removed:
            return
        owner = ui.context.client
        if owner is not client:
            return
        status.set_text("Running tool…")
        running = asyncio.create_task(action.execute(owner, action.id))
        try:
            async with asyncio.timeout(60):
                result = await running
            outcome = "Completed"
            if action.tool.show_result:
                outcome += f": {str(result)[:2000]}"
        except asyncio.CancelledError:
            outcome = "Cancellation requested"
        except PermissionError:
            outcome = "Not permitted"
        except TimeoutError:
            outcome = "Timed out"
        except Exception:
            outcome = "Tool failed"
        finally:
            running = None
        if not removed:
            with activity:
                ui.label(f"{action.tool.name} · {outcome}").classes(
                    "break-words max-w-full"
                )
        reset(outcome)

    async def propose() -> None:
        nonlocal running, pending, expiry
        if running or pending or removed:
            return
        message = prompt.value.strip()
        if not 1 <= len(message) <= 2000:
            status.set_text("Enter a request")
            return
        if len(activity.default_slot.children) >= 20:
            status.set_text("Activity limit reached. Reload to continue.")
            return
        ask.disable()
        prompt.disable()
        cancel.enable()
        status.set_text("Planning…")
        try:
            async with asyncio.timeout(60):
                running = asyncio.create_task(
                    planner.propose(message, [t.specification() for t in tools])
                )
                name, raw = await running
            if removed:
                return
            action = _Action.prepare(client, registry, name, raw, approval_ttl, audit)
            pending = action
            expiry = asyncio.get_running_loop().call_later(approval_ttl, expire, action)
            status.set_text("Awaiting approval")
            with panel, ui.card().props("flat bordered").classes("ok-card w-full"):
                ui.label(action.tool.name).classes("font-semibold text-lg")
                ui.label(action.tool.description)
                ui.label(f"Permission: {action.tool.permission}")
                ui.label(
                    json.dumps(action.display(), ensure_ascii=False, indent=2)
                ).classes(
                    "whitespace-pre-wrap break-all font-mono ok-soft p-3 w-full rounded-lg"
                )
                ui.label(f"One execution · expires in {approval_ttl} s").classes(
                    "ok-muted text-sm"
                )
                # A new listener per action prevents an old click approving a later proposal.
                ui.button("Approve once", on_click=lambda: approve(action)).props(
                    "no-caps"
                )
        except asyncio.CancelledError:
            reset("Cancelled")
        except PermissionError:
            reset("Not permitted")
        except TimeoutError:
            reset("Timed out")
        except Exception:
            reset("Invalid proposal or provider error")
        finally:
            running = None

    with controls:
        ask = ui.button("Propose", on_click=propose).props("no-caps")
        cancel = ui.button("Cancel", on_click=stop).props("outline no-caps")
        cancel.disable()
    client.on_delete(dispose)
