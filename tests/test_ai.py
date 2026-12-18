import asyncio
import json

import httpx
import pytest
from pydantic import BaseModel, ConfigDict, ValidationError

import neskit as nk
from neskit.ai import OpenAICompatible
from neskit.chat import _markdown


def test_stream():
    def respond(request):
        assert request.url.path == "/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer test-secret"
        body = json.loads(request.content)
        assert body["stream"] is True
        assert [x["content"] for x in body["messages"]] == ["Q", "A", "Next"]
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            text='data: {"choices":[{"delta":{"content":"hi"}}]}\n\ndata: [DONE]\n\n',
        )

    model = OpenAICompatible(
        "http://127.0.0.1/v1", "test", "test-secret", httpx.MockTransport(respond)
    )
    assert "test-secret" not in repr(model)

    async def run():
        return [s async for s in model.stream("Next", (("Q", "A"),))]

    assert asyncio.run(run()) == ["hi"]


def test_incomplete_stream():
    def respond(request):
        return httpx.Response(
            200, headers={"content-type": "text/event-stream"}, text=": ping\n\n"
        )

    model = OpenAICompatible(
        "https://example.invalid/v1", "test", transport=httpx.MockTransport(respond)
    )
    with pytest.raises(RuntimeError, match="Incomplete"):
        asyncio.run(anext(model.stream("Hello", ())))


def test_model_config():
    assert (
        nk.Model(provider="ollama", name="demo").base_url == "http://127.0.0.1:11434/v1"
    )
    assert nk.Model(provider="vllm", name="demo").base_url == "http://127.0.0.1:8000/v1"
    with pytest.raises(ValueError):
        nk.Model(provider="openai-compatible", name="x")
    with pytest.raises(ValueError):
        nk.Model(provider="ollama", name="x", base_url="http://example.invalid/v1")


def test_completion_and_retry():
    requests = []

    def respond(request):
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "Hello"}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 2},
            },
        )

    model = OpenAICompatible(
        "https://example.invalid/v1",
        "test",
        transport=httpx.MockTransport(respond),
        retries=1,
    )
    assert asyncio.run(model.complete("Question")) == nk.Completion(
        "Hello", nk.Usage(12, 2)
    )
    assert len(requests) == 2 and not requests[-1]["stream"]


def test_invalid_structured_data():
    class Count(BaseModel):
        model_config = ConfigDict(extra="forbid")
        n: int

    def respond(request):
        schema = json.loads(request.content)["response_format"]["json_schema"]
        assert (
            schema["strict"]
            and schema["schema"]["properties"]["n"]["type"] == "integer"
        )
        return httpx.Response(
            200, json={"choices": [{"message": {"content": '{"n":"3"}'}}]}
        )

    model = OpenAICompatible(
        "https://example.invalid/v1", "test", transport=httpx.MockTransport(respond)
    )
    with pytest.raises(ValidationError):
        asyncio.run(model.structured("Count", Count))


def test_model_tool_contract():
    def respond(request):
        body = json.loads(request.content)
        assert body["tool_choice"] == "required" and not body["parallel_tool_calls"]
        assert body["tools"][0]["function"]["name"] == "sum_items"
        call = {
            "type": "function",
            "function": {"name": "sum_items", "arguments": '{"a":1}'},
        }
        return httpx.Response(
            200, json={"choices": [{"message": {"tool_calls": [call]}}]}
        )

    model = OpenAICompatible(
        "https://example.invalid/v1", "test", transport=httpx.MockTransport(respond)
    )
    assert asyncio.run(
        model.propose("Add", [{"type": "function", "function": {"name": "sum_items"}}])
    ) == ("sum_items", '{"a":1}')


def test_markdown_and_sources():
    rich = _markdown(
        "**example**\n\n```python\nprint(42)\n```\n\n<b>literal</b> ![label](https://example.invalid/file)"
    )
    assert "<strong>example</strong>" in rich and "language-python" in rich
    assert "<img" not in rich and "<b>" not in rich
    with pytest.raises(ValueError):
        nk.Source("Bad", "file:///tmp/file")
