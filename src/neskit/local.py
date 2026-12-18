import hmac
import re
import secrets
import time

from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_BODY = 600_000
MAX_FRAME = 65_536


class LoopbackOnly:
    """Apply the same host/origin policy to HTTP, polling and WS upgrades."""

    def __init__(self, app: ASGIApp, port: int) -> None:
        self.app = app
        suffix = "" if port == 80 else f":{port}"
        self.hosts = {f"127.0.0.1{suffix}", f"localhost{suffix}"}
        self._key = secrets.token_bytes(32)

    def _token(self, client: str) -> str:
        return hmac.digest(self._key, client.encode(), "sha256").hex()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in {"http", "websocket"}:
            headers = Headers(scope=scope)
            host = headers.get("host")
            origin = headers.getlist("origin")
            ws = scope["type"] == "websocket"
            if (
                len(headers.getlist("host")) != 1
                or host not in self.hosts
                or headers.get("sec-fetch-site") == "cross-site"
                or ((ws or origin) and origin != [f"http://{host}"])
            ):
                if ws:
                    await send({"type": "websocket.close", "code": 1008})
                else:
                    await PlainTextResponse("Forbidden", 403)(scope, receive, send)
                return
        if scope["type"] == "websocket":
            # Per connection, independent of other tabs. Count incoming frames
            # before the Socket.IO decoder or any registered UI listener runs.
            budget = 160.0
            last = time.monotonic()
            closed = False

            async def limited() -> Message:
                nonlocal budget, last, closed
                if closed:
                    return {"type": "websocket.disconnect", "code": 1008}
                event = await receive()
                if event["type"] != "websocket.receive":
                    return event
                now = time.monotonic()
                budget = min(160.0, budget + (now - last) * 80) - 1
                last = now
                data = event.get("bytes") or (event.get("text") or "").encode()
                if budget < 0 or len(data) > MAX_FRAME:
                    closed = True
                    code = 1009 if len(data) > MAX_FRAME else 1008
                    await send({"type": "websocket.close", "code": code})
                    return {"type": "websocket.disconnect", "code": code}
                return event

            await self.app(scope, limited, send)
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        if scope["method"] == "POST":
            size = headers.get("content-length", "")
            if (
                len(headers.getlist("content-length")) != 1
                or not re.fullmatch(r"[0-9]{1,7}", size)
                or int(size) > MAX_BODY
                or "transfer-encoding" in headers
            ):
                await PlainTextResponse("Body limit", 413)(scope, receive, send)
                return
            if scope["path"].startswith("/_nicegui/client/"):
                match = re.fullmatch(
                    r"/_nicegui/client/([0-9a-f-]+)/upload/[0-9]+", scope["path"]
                )
                token = Request(scope).cookies.get("ok_upload", "")
                if (
                    not match
                    or not origin
                    or not token.isascii()
                    or not secrets.compare_digest(token, self._token(match[1]))
                ):
                    await PlainTextResponse("Forbidden", 403)(scope, receive, send)
                    return

        async def respond(message: Message) -> None:
            if message["type"] == "http.response.start":
                response = MutableHeaders(scope=message)
                response["x-content-type-options"] = "nosniff"
                response["referrer-policy"] = "no-referrer"
                response["x-frame-options"] = "DENY"
                response["cross-origin-resource-policy"] = "same-origin"
                response.append(
                    "content-security-policy",
                    "frame-ancestors 'none'; base-uri 'self'; object-src 'none'",
                )
                cookie = scope.get("state", {}).get("ok_session_cookie")
                if cookie:
                    response.append("set-cookie", cookie)
                if scope.get("state", {}).get("ok_session"):
                    response["cache-control"] = "private, no-store"
                language = scope.get("state", {}).get("nk_language")
                if language in ("ru", "en"):
                    response.append(
                        "set-cookie",
                        f"neskit_workspace_lang={language}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000",
                    )
                client = scope.get("state", {}).get("ok_upload_client")
                if client:
                    response.append(
                        "set-cookie",
                        f"ok_upload={self._token(client)}; Path=/_nicegui/client/{client}/upload/; HttpOnly; SameSite=Strict; Max-Age=3600",
                    )
            await send(message)

        await self.app(scope, receive, respond)
