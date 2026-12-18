"""A turn commits only when its stream finishes and the conversation is unchanged."""

import asyncio
import hashlib
import html
from collections.abc import Mapping
from dataclasses import dataclass
from functools import partial as bind

from markdown_it import MarkdownIt
from nicegui import ui
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name

from .core import State
from .providers import History, Provider, Source, Usage
from .sessions import session_state


@dataclass(frozen=True)
class Turn:
    prompt: str
    answer: str
    sources: tuple[Source, ...]
    usage: Usage | None


@dataclass(frozen=True)
class Conversation:
    turns: tuple[Turn, ...] = ()


def _highlight(code: str, lang: str, attrs: str) -> str:
    if lang not in {
        "python",
        "py",
        "json",
        "js",
        "javascript",
        "typescript",
        "sql",
        "bash",
        "yaml",
        "html",
        "css",
    }:
        return html.escape(code)
    return highlight(code, get_lexer_by_name(lang), HtmlFormatter(nowrap=True))


def _markdown(value: str) -> str:
    # Never fetch remote images or render raw HTML supplied by a model.
    parser = (
        MarkdownIt("commonmark", {"html": False, "highlight": _highlight})
        .disable("image")
        .enable("table")
    )
    return parser.render(value)


def chat(
    provider: Provider | Mapping[str, Provider],
    *,
    key: str | None = None,
    timeout: float = 60,
) -> None:
    models = (
        dict(provider) if isinstance(provider, Mapping) else {"Assistant": provider}
    )
    if not 1 <= len(models) <= 12 or any(
        not name.strip() or len(name) > 80 for name in models
    ):
        raise ValueError("Supply 1–12 named providers")
    if not 0 < timeout <= 300 or (key is not None and not key.strip()):
        raise ValueError("Invalid chat key or timeout")

    def store(name: str) -> State[Conversation]:
        if key is None:
            return State(Conversation())
        digest = hashlib.sha256(f"{len(key)}:{key}:{name}".encode()).hexdigest()
        return session_state("chat:" + digest, Conversation())

    cells = {name: store(name) for name in models}
    selected = next(iter(models))
    active: asyncio.Task[Turn] | None = None
    failed: tuple[str, bool] | None = None
    deleted = False
    stopping = False
    picker = (
        ui.select(list(models), label="Model", value=selected)
        .props("outlined dense")
        .classes("w-full")
        if len(models) > 1
        else None
    )
    log = (
        ui.column()
        .classes("ok-chat w-full gap-3 flex-nowrap")
        .props('role="log" aria-label="Conversation"')
    )
    mounted: list[tuple[Turn, ui.column]] = []
    draft: ui.column | None = None

    def scroll() -> None:
        log.client.run_javascript(
            f"requestAnimationFrame(()=>{{const el=getElement({log.id})?.$el;if(el) el.scrollTop=el.scrollHeight}})"
        )

    with ui.row().classes("w-full items-center justify-between"):
        status = ui.label("Ready").props('role="status"').classes("ok-muted text-sm")
        usage = ui.label().classes("ok-muted text-xs")
    prompt = (
        ui.input("Message", placeholder="Type a message…")
        .classes("w-full")
        .props("outlined maxlength=2000")
    )

    def question(value: str) -> None:
        ui.label(value).classes(
            "self-end ok-soft rounded-xl p-3 whitespace-pre-wrap break-words max-w-full"
        )

    def response(turn: Turn) -> None:
        ui.html(_markdown(turn.answer), sanitize=True).classes("ok-reply w-full")
        if turn.sources:
            with ui.row().classes("items-center"):
                ui.label("Sources").classes("text-xs ok-muted")
                for src in turn.sources:
                    ui.link(src.title, src.url, new_tab=True).props("rel=noopener")

    def controls() -> None:
        turns = cells[selected].get().turns
        idle = active is None
        submit.set_enabled(idle and len(turns) < 20)
        stop.set_enabled(not idle and not stopping)
        retry.set_enabled(idle and bool(turns or failed))
        clear.set_enabled(idle and bool(turns or failed))
        copy.set_enabled(idle and bool(turns))
        if picker is not None:
            picker.set_enabled(idle)
        last = turns[-1].usage if turns else None
        usage.set_text(
            f"{last.input_tokens} in · {last.output_tokens} out" if last else ""
        )

    def render() -> None:
        nonlocal draft
        if draft is not None:
            draft.delete()
            draft = None
        turns = cells[selected].get().turns
        shared = 0
        for (old, _), current in zip(mounted, turns):
            if old is not current:
                break
            shared += 1
        while len(mounted) > shared:
            mounted.pop()[1].delete()
        with log:
            for turn in turns[shared:]:
                with ui.column().classes("w-full shrink-0 gap-3") as block:
                    question(turn.prompt)
                    response(turn)
                mounted.append((turn, block))
        if turns:
            scroll()
        controls()

    def changed(name: str, _value: Conversation | None = None) -> None:
        nonlocal failed
        if name == selected and active is None:
            failed = None
            render()
            status.set_text("Ready")

    def switch() -> None:
        nonlocal selected
        if picker is not None and active is None and picker.value in models:
            selected = picker.value
            changed(selected)

    def cancel() -> None:
        nonlocal stopping
        if active is not None:
            stopping = True
            active.cancel()
            stop.disable()

    def dispose() -> None:
        nonlocal deleted
        deleted = True
        if active is not None:
            active.cancel()

    def clear_history() -> None:
        if active is None:
            cells[selected].set(Conversation())

    def copy_last() -> None:
        turns = cells[selected].get().turns
        if turns:
            ui.clipboard.write(turns[-1].answer)

    async def run(*, repeat: bool = False) -> None:
        nonlocal active, failed, stopping, draft
        if active is not None or deleted:
            return
        cell = cells[selected]
        initial = cell.get()
        previous = initial.turns
        if repeat:
            if failed is not None:
                message, replace = failed
                if replace:
                    previous = previous[:-1]
            elif previous:
                message = previous[-1].prompt
                previous = previous[:-1]
            else:
                return
        else:
            message = prompt.value.strip()
        if not message or len(message) > 2000 or len(previous) >= 20:
            status.set_text("Enter 1–2,000 characters or clear the conversation.")
            return
        if not repeat:
            prompt.set_value("")
        if failed or repeat:
            render()
        failed = None
        stopping = False
        if len(previous) < len(initial.turns):
            # Keep the committed turn until its replacement succeeds.
            status.set_text("Regenerating…")
        else:
            status.set_text("Streaming…")
        with log, ui.column().classes("w-full shrink-0 gap-3") as draft:
            question(message)
            partial = ui.label().classes("whitespace-pre-wrap break-words max-w-full")
        model = models[selected]
        history: History = tuple((turn.prompt, turn.answer) for turn in previous)

        async def generate() -> Turn:
            output = ""
            sources: list[Source] = []
            counts = None
            last = 0.0
            async with asyncio.timeout(timeout):
                stream = getattr(model, "stream_events", model.stream)(message, history)
                try:
                    async for part in stream:
                        if stopping or deleted:
                            raise asyncio.CancelledError
                        if isinstance(part, Source) and len(sources) < 8:
                            sources.append(part)
                        elif isinstance(part, Usage):
                            counts = part
                        elif isinstance(part, str) and len(output) + len(part) <= 16000:
                            output += part
                            now = asyncio.get_running_loop().time()
                            if now - last >= 0.04:
                                partial.set_text(output)
                                scroll()
                                last = now
                        else:
                            raise ValueError("Invalid provider output")
                finally:
                    if hasattr(stream, "aclose"):
                        await stream.aclose()
            if not output.strip():
                raise ValueError("Empty provider response")
            return Turn(message, output, tuple(sources), counts)

        active = asyncio.create_task(generate())
        controls()
        result = None
        try:
            result = await active
            outcome = "Stopped" if stopping else "Complete"
        except asyncio.CancelledError:
            outcome = "Stopped"
        except TimeoutError:
            outcome = "Timed out"
        except Exception:
            outcome = "Provider error"
        finally:
            active = None
        if deleted:
            return
        if cell.get() is not initial:
            render()
            outcome = "Conversation changed in another tab"
        elif result is not None and not stopping:
            cell.set(Conversation((*previous, result)))
        else:
            failed = (message, len(previous) < len(initial.turns))
        controls()
        status.set_text(outcome)

    with ui.row().classes("items-center w-full gap-2"):
        submit = ui.button("Send", on_click=run).props("no-caps")
        stop = ui.button("Stop", on_click=cancel).props("outline no-caps")
        retry = ui.button("Retry", on_click=lambda: run(repeat=True)).props(
            "flat no-caps"
        )
        copy = ui.button("Copy", on_click=copy_last).props("flat no-caps")
        clear = ui.button("Clear", on_click=clear_history).props("flat no-caps")
    prompt.on("keydown.enter", run)
    if picker is not None:
        picker.on_value_change(switch)
    for name, cell in cells.items():
        cell.subscribe(bind(changed, name), immediate=False)
    ui.context.client.on_delete(dispose)
    render()
