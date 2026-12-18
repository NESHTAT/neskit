"""Provider-neutral types. HTTP clients are only loaded when requested."""

import asyncio
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from .ai import OpenAICompatible

History = tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Source:
    title: str
    url: str

    def __post_init__(self) -> None:
        parts = urlsplit(self.url)
        if (
            parts.scheme not in {"https", "http"}
            or not parts.hostname
            or parts.username is not None
            or len(self.url) > 2048
            or not self.title.strip()
            or len(self.title) > 160
            or any(c.isspace() or c == "\\" for c in self.url)
        ):
            raise ValueError("Invalid source reference")


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int

    def __post_init__(self) -> None:
        if any(
            type(n) is not int or n < 0 for n in (self.input_tokens, self.output_tokens)
        ):
            raise ValueError("Invalid token usage")


@dataclass(frozen=True)
class Completion:
    text: str
    usage: Usage | None = None


Chunk = str | Source | Usage
ChatHandler = Callable[[str, History], AsyncIterator[Chunk]]


class Provider(Protocol):
    def stream(self, prompt: str, history: History) -> AsyncIterator[Chunk]: ...


class Demo:
    async def stream(self, prompt: str, history: History = ()) -> AsyncIterator[str]:
        for token in ("Demo ", "reply: ", prompt):
            await asyncio.sleep(0.2)
            yield token


@dataclass(frozen=True)
class HandlerProvider:
    handler: ChatHandler

    def stream(self, prompt: str, history: History) -> AsyncIterator[Chunk]:
        return self.handler(prompt, history)


def Model(
    *,
    provider: Literal["openai-compatible", "ollama", "vllm"],
    name: str,
    base_url: str | None = None,
    api_key: str = "",
    timeout: float = 30,
    retries: int = 0,
    include_usage: bool = False,
) -> "OpenAICompatible":
    """Choose a Chat Completions endpoint explicitly. Never discovers models."""
    defaults = {
        "ollama": "http://127.0.0.1:11434/v1",
        "vllm": "http://127.0.0.1:8000/v1",
    }
    if provider not in (*defaults, "openai-compatible"):
        raise ValueError("Unknown provider")
    endpoint = base_url or defaults.get(provider)
    if not endpoint:
        raise ValueError("Supply the provider base_url, including /v1")
    try:
        from .ai import OpenAICompatible
    except ImportError as exc:
        raise ImportError("Install neskit[ai] to connect a model") from exc
    return OpenAICompatible(
        endpoint,
        name,
        api_key,
        timeout=timeout,
        retries=retries,
        include_usage=include_usage,
    )
