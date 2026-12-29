"""Contract tests: every provider must behave the same for the rest of the code.

The Gemini replies are written by hand from the public API reference. They are NOT
recordings of Google Cloud, which this project has never called.
"""
import pytest

from agw_workers.providers import GeminiProvider, OpenAICompatProvider, ProviderError, Usage

from .fakes import fake_http


def openai_chunk(text=None, usage=None):
    choices = [] if text is None else [{"index": 0, "delta": {"content": text}, "finish_reason": None}]
    return {"id": "1", "object": "chat.completion.chunk", "created": 0, "model": "m", "choices": choices, "usage": usage}


def gemini_chunk(text=None, reason=None, usage=None, **extra):
    candidate = {"content": {"role": "model", "parts": [{"text": text}] if text else []}}
    if reason:
        candidate["finishReason"] = reason
    return {"candidates": [candidate], **({"usageMetadata": usage} if usage else {}), **extra}


OPENAI_OK = [openai_chunk("Hel"), openai_chunk("lo"),
             openai_chunk(usage={"prompt_tokens": 7, "completion_tokens": 2, "total_tokens": 9}), "[DONE]"]
GEMINI_OK = [gemini_chunk("Hel"),
             gemini_chunk("lo", "STOP", {"promptTokenCount": 7, "candidatesTokenCount": 2, "totalTokenCount": 9})]


def make(kind, url):
    return OpenAICompatProvider(url, "m") if kind == "openai" else GeminiProvider("test-key", "gemini-3.5-flash", url)


async def collect(provider):
    return [part async for part in provider.stream("be brief", "hi")]


@pytest.mark.parametrize(("kind", "reply"), [("openai", OPENAI_OK), ("gemini", GEMINI_OK)])
async def test_text_then_usage(kind, reply):
    with fake_http(200, reply) as (url, _):
        assert await collect(make(kind, url)) == ["Hel", "lo", Usage(7, 2)]


@pytest.mark.parametrize("kind", ["openai", "gemini"])
@pytest.mark.parametrize(("status", "expected"), [
    (400, "invalid"), (401, "unauthenticated"), (403, "unauthenticated"),
    (429, "rate_limited"), (500, "unavailable"), (503, "unavailable"), (504, "timeout"),
])
async def test_errors_are_classified_alike(kind, status, expected):
    body = {"error": {"code": status, "message": "no", "status": "X"}}
    with fake_http(status, body) as (url, _), pytest.raises(ProviderError) as caught:
        await collect(make(kind, url))
    assert caught.value.kind == expected


@pytest.mark.parametrize("kind", ["openai", "gemini"])
async def test_nobody_listening(kind):
    with fake_http(200, []) as (url, _):
        pass  # closed: the port is free again
    with pytest.raises(ProviderError) as caught:
        await collect(make(kind, url))
    assert caught.value.kind == "unavailable"


async def test_gemini_request_format():
    with fake_http(200, GEMINI_OK) as (url, requests):
        await collect(make("gemini", url))
    sent = requests[0]
    assert sent["path"].startswith("/v1/publishers/google/models/gemini-3.5-flash:streamGenerateContent")
    assert {k.lower(): v for k, v in sent["headers"].items()}["x-goog-api-key"] == "test-key"
    assert sent["body"]["systemInstruction"]["parts"][0]["text"] == "be brief"
    assert sent["body"]["contents"][0]["parts"][0]["text"] == "hi"
    config = sent["body"]["generationConfig"]
    assert (config["temperature"], config["maxOutputTokens"], config["seed"]) == (0.0, 120, 42)
    assert list(config["thinkingConfig"].values()) == ["MINIMAL"]


@pytest.mark.parametrize("reply", [
    [{"promptFeedback": {"blockReason": "SAFETY"}}],
    [gemini_chunk(None, "SAFETY")],
    [gemini_chunk(None, "MAX_TOKENS")],
])
async def test_gemini_reply_without_text_is_an_error(reply):
    with fake_http(200, reply) as (url, _), pytest.raises(ProviderError) as caught:
        await collect(make("gemini", url))
    assert caught.value.kind == "blocked"
