import inspect
import operator
import os
import re
from collections.abc import Awaitable, Callable
from importlib.resources import files
from typing import Generic, TypeVar

from nicegui import app as runtime
from nicegui import ui

from .local import LoopbackOnly
from .providers import ChatHandler, HandlerProvider
from .theme import Theme

T = TypeVar("T")
Builder = Callable[[], None]


class State(Generic[T]):
    def __init__(self, default: T) -> None:
        self._default = self._value = default
        self._listeners: list[Callable[[T], object]] = []

    def get(self) -> T:
        return self._value

    def set(self, value: T) -> None:
        self._value = value
        for fn in tuple(self._listeners):
            fn(value)

    def update(self, fn: Callable[[T], T]) -> None:
        self.set(fn(self._value))

    def reset(self) -> None:
        self.set(self._default)

    def on_change(self, fn: Callable[[], None]) -> Callable[[], None]:
        """Run a synchronous action only when the value changes after binding."""
        previous = self.get()

        def changed(value: T) -> None:
            nonlocal previous
            if value != previous:
                previous = value
                fn()

        return self.subscribe(changed, immediate=False)

    def subscribe(
        self, fn: Callable[[T], object], *, immediate: bool = True
    ) -> Callable[[], None]:
        if immediate:
            fn(self._value)
        self._listeners.append(fn)

        def detach() -> None:
            if fn in self._listeners:
                self._listeners.remove(fn)

        return detach


class App:
    def __init__(
        self,
        title: str,
        *,
        theme: Theme = Theme(),
        session_ttl: int = 1800,
        max_idle_sessions: int = 128,
        navigation: bool = True,
        language: str = "en",
    ) -> None:
        from .sessions import SessionStore

        self._sessions = SessionStore(session_ttl, max_idle_sessions)
        self.title = title
        self.theme = theme
        self.navigation = navigation
        if language not in ("en", "ru"):
            raise ValueError("Expected language='en' or 'ru'")
        self.language = language
        self.pages: dict[str, Builder] = {}
        self._page_labels: dict[str, str] = {}

    def page(
        self, path: str, *, label: str | None = None
    ) -> Callable[[Builder], Builder]:
        def register(build: Builder) -> Builder:
            if path in self.pages or not path.startswith("/"):
                raise ValueError(f"Invalid or duplicate route: {path}")
            self.pages[path] = build
            self._page_labels[path] = label or path.strip("/") or "Home"
            return build

        return register

    def navigate(self, path: str) -> None:
        """Open a registered page in the current browser tab."""
        if path not in self.pages or path.startswith("//") or "\\" in path:
            raise ValueError("Choose a registered app page.")
        ui.navigate.to(path)

    def chat(self, handler: ChatHandler) -> ChatHandler:
        """Mount a streaming assistant at / using a Python async generator."""
        from .chat import chat

        @self.page("/")
        def assistant() -> None:
            title(self.title)
            chat(HandlerProvider(handler))

        return handler

    def _mount(self, path: str, build: Builder) -> None:
        @ui.page(path)
        def render() -> None:
            self._sessions.attach(ui.context.client)
            if self.language == "ru":
                ui.context.client.request.state.nk_locale = "ru"
                ui.run_javascript('document.documentElement.lang = "ru"')
            ui.colors(primary=self.theme.primary)
            ui.add_css(self.theme.css())
            with ui.column().classes("ok-panel"):
                ui.label(self.title).classes(
                    "text-xs tracking-widest uppercase ok-muted"
                )
                if self.navigation and len(self.pages) > 1:
                    with ui.row().props('role="navigation" aria-label="Pages"'):
                        for route in self.pages:
                            link = ui.link(self._page_labels[route], route)
                            if route == path:
                                link.props('aria-current="page"')
                build()

    def run(self, port: int | None = None) -> None:
        if "_NESKIT_CLI_PORT" in os.environ:
            port = int(os.environ["_NESKIT_CLI_PORT"])
        elif port is None:
            port = int(os.getenv("NESKIT_PORT", "8080"))
        if not self.pages:
            raise ValueError("Register a page before run()")
        if not 1 <= port <= 65535:
            raise ValueError("Invalid port")
        runtime.add_middleware(LoopbackOnly, port=port)
        for path, build in self.pages.items():
            self._mount(path, build)
        try:
            ui.run(
                title=self.title,
                favicon=files("neskit")
                .joinpath("favicon.svg")
                .read_text(encoding="utf-8"),
                host="127.0.0.1",
                ws_max_size=65536,
                port=port,
                dark={"light": False, "dark": True, "system": None}[self.theme.mode],
                show=os.getenv("_NESKIT_CLI_OPEN") == "1",
                reload=False,
            )
        except KeyboardInterrupt:
            return


def title(text: str) -> None:
    ui.label(text).props('role="heading" aria-level="1"').style(
        "font-size:clamp(28px,5vw,42px);line-height:1.15;font-weight:650;letter-spacing:-.04em"
    )


def text(value: str | State[str]) -> None:
    if isinstance(value, State):
        value.subscribe(ui.label().set_text)
    else:
        ui.label(value)


_SLOT = re.compile(r"\{([0-9]+)\}")


def _check_slots(template: str, count: int) -> None:
    if not count or set(_SLOT.findall(template)) != {
        str(i) for i in range(1, count + 1)
    }:
        raise ValueError("Use one numbered placeholder per field, starting at {1}.")


def bind_text(output: State[str], template: str, *sources: State) -> Callable[[], None]:
    """Keep a text state in sync with literal {1}, {2}, … substitutions."""
    _check_slots(template, len(sources))

    def compute() -> str:
        values = [str(s.get()).strip() or "—" for s in sources]
        return _SLOT.sub(lambda m: values[int(m[1]) - 1], template)

    return _bind_output(output, compute, *sources)


_ARITHMETIC = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": operator.truediv,
}


def bind_formula(
    output: State[str], label: str, operation: str, left: State[int], right: State[int]
) -> Callable[[], None]:
    """Display a two-input calculation. Undefined ratios display an em dash."""
    if operation not in _ARITHMETIC:
        raise ValueError("Choose a supported operation.")

    def compute() -> str:
        a, b = left.get(), right.get()
        if operation == "/" and b == 0:
            return f"{label}: —"
        result = _ARITHMETIC[operation](a, b)
        value = (
            f"{result:.2f}".rstrip("0").rstrip(".") if operation == "/" else str(result)
        )
        return f"{label}: {value}"

    return _bind_output(output, compute, left, right)


def _bind_output(
    output: State[str], compute: Callable[[], str], *sources: State
) -> Callable[[], None]:
    if output in sources:
        raise ValueError("A text state cannot be its own input.")

    def update(_: object = None) -> None:
        result = compute()
        if result != output.get():
            output.set(result)

    update()
    subscriptions = [
        s.subscribe(update, immediate=False) for s in dict.fromkeys(sources)
    ]

    def detach() -> None:
        for cancel in subscriptions:
            cancel()

    return detach


def derived(compute: Callable[[], T], *sources: State) -> State[T]:
    """Recompute a pure expression on explicit source changes."""
    output = State(compute())
    for source in sources:
        source.subscribe(lambda _: output.set(compute()), immediate=False)
    return output


def choice(options: list[str]) -> State[str]:
    if not options or len(set(options)) != len(options):
        raise ValueError("Provide unique options")
    selected = State(options[0])
    control = ui.toggle(options, value=options[0]).props("no-caps unelevated")
    control.on_value_change(
        lambda e: selected.set(e.value) if e.value in options else None
    )
    selected.subscribe(control.set_value)
    return selected


def metric(label: str, value: State[int]) -> None:
    node = ui.label().classes("ok-stat").props('role="status"')
    value.subscribe(lambda n: node.set_text(f"{label}: {n}"))


def button(label: str, on_click: Callable[[], None | Awaitable[None]]) -> None:
    async def dispatch() -> None:
        try:
            result = on_click()
            if inspect.isawaitable(result):
                await result
        except Exception:
            ui.notify("Action failed", type="negative")

    ui.button(label, on_click=dispatch).props("no-caps")
