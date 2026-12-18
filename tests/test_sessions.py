import asyncio
from types import SimpleNamespace

import pytest

import neskit as nk
from neskit.sessions import SessionStore, _Shared


def test_last_client_expiry():
    async def scenario():
        store = SessionStore(ttl=1)

        def attach(token):
            callbacks = []
            request = SimpleNamespace(
                cookies={store.cookie: token}, state=SimpleNamespace()
            )
            store.attach(SimpleNamespace(request=request, on_delete=callbacks.append))
            return request.state.ok_session, callbacks.pop()

        session, close = attach("not-issued")
        session.cells["count"] = _Shared(1)
        token = next(iter(store.sessions))
        assert token != "not-issued"
        sibling, close_sibling = attach(token)
        assert session is sibling
        close()
        assert session.expiry is None
        close_sibling()
        old_timer = session.expiry
        reopened, leave = attach(token)
        assert old_timer.cancelled() and reopened is session
        leave()
        await asyncio.sleep(1.05)
        assert not store.sessions and not store._idle
        fresh, _ = attach(token)
        assert fresh is not session and token not in store.sessions

    asyncio.run(scenario())


def test_idle_capacity():
    async def scenario():
        store = SessionStore(ttl=60, max_idle=1)

        def mount():
            callbacks = []
            request = SimpleNamespace(cookies={}, state=SimpleNamespace())
            store.attach(SimpleNamespace(request=request, on_delete=callbacks.append))
            return next(reversed(store.sessions)), callbacks.pop()

        empty, close = mount()
        close()
        assert empty not in store.sessions
        active, release = mount()
        first, close_first = mount()
        second, close_second = mount()
        for token in (active, first, second):
            store.sessions[token].cells["count"] = _Shared(1)
        close_first()
        timer = store.sessions[first].expiry
        close_second()
        assert timer.cancelled()
        assert set(store.sessions) == {active, second}
        release()
        assert list(store.sessions) == [active]
        assert list(store._idle) == [active]

    asyncio.run(scenario())


def test_tokens():
    with pytest.raises(ValueError):
        nk.App("Invalid", max_idle_sessions=-1)
    with pytest.raises(ValueError):
        nk.App("Invalid", session_ttl=0)
    with pytest.raises(ValueError):
        nk.Theme(ink="currentColor;display:none")
    with pytest.raises(ValueError):
        nk.Theme(density="arbitrary")
