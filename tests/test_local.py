import asyncio

import pytest

from neskit.local import LoopbackOnly


@pytest.mark.parametrize(
    ("origin", "frames", "code"),
    [
        (b"https://example.invalid", [], 1008),
        (None, [], 1008),
        (b"http://127.0.0.1:8080", ["я" * 32769], 1009),
        (b"http://127.0.0.1:8080", ["1"] * 170, 1008),
    ],
)
def test_socket_policy(origin, frames, code):
    headers = [(b"host", b"127.0.0.1:8080")]
    if origin:
        headers.append((b"origin", origin))
    outgoing = []
    incoming = iter(frames)

    async def receive():
        return {"type": "websocket.receive", "text": next(incoming)}

    async def send(message):
        outgoing.append(message)

    async def consume(scope, receive, send):
        while (await receive())["type"] != "websocket.disconnect":
            pass

    app = LoopbackOnly(consume, 8080)
    asyncio.run(app({"type": "websocket", "headers": headers}, receive, send))
    assert outgoing == [{"type": "websocket.close", "code": code}]
