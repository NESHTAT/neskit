"""In-process browser sessions. Session cells only retain mounted subscribers."""

import asyncio
import contextvars
import secrets
from collections import OrderedDict
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from typing import TypeVar

from nicegui import Client, ui

from .core import State

T = TypeVar("T")


class _Shared(State[T]):
    def set(self, value: T) -> None:
        if type(value) is not type(self._default):
            raise TypeError("Session values must retain their initial type")
        super().set(value)

    def subscribe(
        self, fn: Callable[[T], object], *, immediate: bool = True
    ) -> Callable[[], None]:
        owner = ui.context.client

        def notify(value: T) -> None:
            with owner:
                fn(value)

        detach = super().subscribe(notify, immediate=immediate)
        owner.on_delete(detach)
        return detach


@dataclass
class _Session:
    cells: dict[str, _Shared] = field(default_factory=dict)
    clients: int = 0
    expiry: asyncio.TimerHandle | None = None


class SessionStore:
    def __init__(self, ttl: int, max_idle: int = 128) -> None:
        if type(ttl) is not int or not 1 <= ttl <= 86400:
            raise ValueError("session_ttl must be 1–86400 seconds")
        self.ttl = ttl
        if type(max_idle) is not int or max_idle < 0:
            raise ValueError("max_idle_sessions must be a nonnegative integer")
        self.max_idle = max_idle
        self._idle: OrderedDict[str, asyncio.TimerHandle] = OrderedDict()
        self.sessions: dict[str, _Session] = {}
        self.cookie = "ok_" + secrets.token_hex(8)

    def _expire(self, token: str) -> None:
        if self._idle.pop(token, None) is not None:
            del self.sessions[token]

    def attach(self, client: Client) -> None:
        request = client.request
        token = request.cookies.get(self.cookie, "")
        if token not in self.sessions:
            token = secrets.token_urlsafe(32)
            self.sessions[token] = _Session()
            request.state.ok_session_cookie = (
                f"{self.cookie}={token}; Path=/; HttpOnly; SameSite=Strict"
            )
        session = self.sessions[token]
        if session.expiry:
            self._idle.pop(token).cancel()
            session.expiry = None
        session.clients += 1
        request.state.ok_session = session

        def release() -> None:
            session.clients -= 1
            if not session.clients:
                if not self.max_idle or not session.cells:
                    del self.sessions[token]
                    return
                if len(self._idle) >= self.max_idle:
                    oldest, timer = self._idle.popitem(last=False)
                    timer.cancel()
                    del self.sessions[oldest]
                # Don't keep the discarded client context alive during the TTL.
                session.expiry = asyncio.get_running_loop().call_later(
                    self.ttl,
                    self._expire,
                    token,
                    context=contextvars.Context(),
                )
                self._idle[token] = session.expiry

        client.on_delete(release)


def session_state(key: str, default: T) -> State[T]:
    """Share by key within the current browser session; first default wins."""
    if not isinstance(key, str) or not key.strip() or len(key) > 128:
        raise ValueError("Use a nonempty key of at most 128 characters")
    session: _Session = ui.context.client.request.state.ok_session
    if key not in session.cells:
        session.cells[key] = _Shared(deepcopy(default))
    cell = session.cells[key]
    if type(cell.get()) is not type(default):
        raise TypeError(f"Inconsistent session type for {key!r}")
    return cell
