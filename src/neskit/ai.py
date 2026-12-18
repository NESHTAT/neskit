"""Optional server-side Chat Completions adapter. Install the ai extra."""

import asyncio
import json
import re
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, TypeVar

import httpx
from httpx_sse import EventSource
from pydantic import BaseModel

from .providers import Chunk, Completion, History, Usage

Output = TypeVar("Output", bound=BaseModel)


def _usage(body: dict) -> Usage | None:
    raw = body.get("usage")
    return Usage(raw["prompt_tokens"], raw["completion_tokens"]) if raw else None


async def _limited(response: httpx.Response) -> AsyncIterator[bytes]:
    remaining = 2_000_000
    async for data in response.aiter_bytes():
        remaining -= len(data)
        if remaining < 0:
            raise RuntimeError("Provider response exceeds 2 MB")
        yield data


@dataclass(frozen=True)
class OpenAICompatible:
    base_url: str
    model: str
    api_key: str = field(default="", repr=False)
    transport: httpx.AsyncBaseTransport | None = field(default=None, repr=False)
    timeout: float = 30
    retries: int = 0
    include_usage: bool = False

    def __post_init__(self) -> None:
        if (
            not 0 < self.timeout <= 300
            or type(self.retries) is not int
            or not 0 <= self.retries <= 3
        ):
            raise ValueError("Use timeout in (0, 300] and 0–3 retries")
        url = httpx.URL(self.base_url)
        if (
            not url.host
            or not self.model.strip()
            or url.userinfo
            or url.query
            or url.fragment
        ):
            raise ValueError(
                "Provide a model and a server base URL without credentials or query"
            )
        if url.scheme != "https" and not (
            url.scheme == "http" and url.host in {"localhost", "127.0.0.1", "::1"}
        ):
            raise ValueError("Remote providers require HTTPS")

    def _body(self, prompt: str, history: History) -> dict[str, Any]:
        if (
            not prompt.strip()
            or len(prompt) > 16000
            or len(history) > 20
            or sum(len(q) + len(a) for q, a in history) > 360000
        ):
            raise ValueError("Invalid prompt or history size")
        messages = []
        for question, reply in history:
            messages.extend(
                [
                    {"role": "user", "content": question},
                    {"role": "assistant", "content": reply},
                ]
            )
        messages.append({"role": "user", "content": prompt})
        return {"model": self.model, "messages": messages}

    @asynccontextmanager
    async def _request(self, body: dict) -> AsyncIterator[httpx.Response]:
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        if body.get("stream"):
            headers["Accept"] = "text/event-stream"
        headers["Accept-Encoding"] = "identity"
        async with httpx.AsyncClient(
            timeout=self.timeout, transport=self.transport, trust_env=False
        ) as client:
            for attempt in range(self.retries + 1):
                request = client.build_request(
                    "POST",
                    self.base_url.rstrip("/") + "/chat/completions",
                    headers=headers,
                    json=body,
                )
                try:
                    response = await client.send(request, stream=True)
                except (httpx.ConnectError, httpx.ConnectTimeout):
                    if attempt == self.retries:
                        raise
                else:
                    try:
                        if (
                            response.status_code not in {429, 502, 503, 504}
                            or attempt == self.retries
                        ):
                            response.raise_for_status()
                            yield response
                            return
                    finally:
                        await response.aclose()
                await asyncio.sleep(0.2 * 2**attempt)

    async def stream_events(
        self, prompt: str, history: History = ()
    ) -> AsyncIterator[Chunk]:
        body = self._body(prompt, history)
        body["stream"] = True
        if self.include_usage:
            body["stream_options"] = {"include_usage": True}
        async with self._request(body) as response:
            bounded = httpx.Response(
                200,
                headers={"content-type": response.headers.get("content-type", "")},
                content=_limited(response),
            )
            async for event in EventSource(bounded).aiter_sse():
                if event.data.strip() == "[DONE]":
                    return
                packet = event.json()
                if "error" in packet:
                    raise RuntimeError("Provider returned an error")
                if packet.get("choices"):
                    choice = packet["choices"][0]
                    delta = choice["delta"]
                    if (
                        delta.get("tool_calls")
                        or delta.get("refusal")
                        or choice.get("finish_reason")
                        in {"length", "content_filter", "tool_calls"}
                    ):
                        raise RuntimeError("Incomplete or non-text reply")
                    text = delta.get("content")
                    if text:
                        if not isinstance(text, str):
                            raise RuntimeError("Invalid provider text")
                        yield text
                if usage := _usage(packet):
                    yield usage
        raise RuntimeError("Incomplete provider stream")

    async def stream(self, prompt: str, history: History = ()) -> AsyncIterator[str]:
        async for part in self.stream_events(prompt, history):
            if isinstance(part, str):
                yield part

    async def _response(self, body: dict) -> tuple[dict, Usage | None]:
        async with (
            asyncio.timeout(self.timeout),
            self._request({**body, "stream": False}) as response,
        ):
            packet = json.loads(b"".join([part async for part in _limited(response)]))
        if "error" in packet or len(packet.get("choices", [])) != 1:
            raise RuntimeError("Invalid completion")
        choice = packet["choices"][0]
        message = choice["message"]
        if message.get("refusal") or choice.get("finish_reason") in {
            "length",
            "content_filter",
        }:
            raise RuntimeError("Refused or incomplete reply")
        return message, _usage(packet)

    async def complete(self, prompt: str, history: History = ()) -> Completion:
        message, usage = await self._response(self._body(prompt, history))
        text = message.get("content")
        if not isinstance(text, str) or not text.strip() or message.get("tool_calls"):
            raise RuntimeError("Expected a text completion")
        return Completion(text, usage)

    async def structured(
        self, prompt: str, schema: type[Output], history: History = ()
    ) -> Output:
        body = self._body(prompt, history)
        name = re.sub(r"[^a-zA-Z0-9_-]", "_", schema.__name__)[:64]
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {
                "name": name,
                "strict": True,
                "schema": schema.model_json_schema(),
            },
        }
        message, _ = await self._response(body)
        return schema.model_validate_json(
            message["content"], strict=True, extra="forbid"
        )

    async def propose(self, prompt: str, tools: Sequence[dict]) -> tuple[str, str]:
        if not tools:
            raise ValueError("Provide at least one tool")
        body = self._body(prompt, ())
        body.update(
            tools=list(tools), tool_choice="required", parallel_tool_calls=False
        )
        message, _ = await self._response(body)
        calls = message.get("tool_calls", [])
        if len(calls) != 1 or calls[0].get("type") != "function":
            raise RuntimeError("Expected one tool proposal")
        function = calls[0]["function"]
        return function["name"], function["arguments"]
