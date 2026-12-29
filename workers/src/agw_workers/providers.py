"""One interface for chat models. The rest of the code never imports a vendor SDK."""
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol

import aiohttp
import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from openai import APIConnectionError, APIStatusError, APITimeoutError, AsyncOpenAI

from . import settings


@dataclass(frozen=True)
class Usage:
    prompt_tokens: int
    completion_tokens: int


class ProviderError(Exception):
    """A provider failure, already classified for the caller."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind  # rate_limited, unauthenticated, unavailable, timeout, blocked, invalid


class ChatProvider(Protocol):
    name: str
    model: str

    def stream(self, system: str, user: str) -> AsyncIterator[str | Usage]:
        """Yield text pieces, then one Usage. Raise ProviderError on failure."""
        ...


def _kind(status: int | None) -> str:
    if status == 429:
        return "rate_limited"
    if status in (401, 403):
        return "unauthenticated"
    if status in (408, 504):
        return "timeout"
    if status is not None and 400 <= status < 500:
        return "invalid"
    return "unavailable"


class OpenAICompatProvider:
    """Any server with the OpenAI chat completions API; here, llama.cpp."""

    name = "openai-compatible"

    def __init__(self, base_url: str = settings.LLM_URL, model: str = settings.LLM_MODEL) -> None:
        self.model = model
        self.client = AsyncOpenAI(base_url=base_url, api_key=settings.LOCAL_KEY,
                                  timeout=settings.LLM_TIMEOUT_S, max_retries=0)

    async def stream(self, system: str, user: str) -> AsyncIterator[str | Usage]:
        usage = Usage(0, 0)
        try:
            response = await self.client.chat.completions.create(
                model=self.model, temperature=settings.TEMPERATURE, seed=settings.SEED,
                max_tokens=settings.MAX_TOKENS, stream=True, stream_options={"include_usage": True},
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            )
            async with response:
                async for chunk in response:
                    if chunk.usage:
                        usage = Usage(chunk.usage.prompt_tokens, chunk.usage.completion_tokens)
                    if chunk.choices and chunk.choices[0].delta.content:
                        yield chunk.choices[0].delta.content
        except APITimeoutError as e:
            raise ProviderError("timeout", str(e)) from e
        except APIConnectionError as e:
            raise ProviderError("unavailable", str(e)) from e
        except APIStatusError as e:
            raise ProviderError(_kind(e.status_code), str(e)) from e
        yield usage


class GeminiProvider:
    """Gemini on Google Cloud through the Google Gen AI SDK.

    NOT EXECUTED AGAINST GOOGLE CLOUD. Only tested against a local fake server.
    See docs/GEMINI.md.
    """

    name = "gemini"

    def __init__(self, api_key: str, model: str, base_url: str | None = None) -> None:
        self.model = model
        options = genai_types.HttpOptions(api_version="v1", timeout=int(settings.LLM_TIMEOUT_S * 1000))
        if base_url:
            options.base_url = base_url
        # enterprise=True with an API key is express mode: no project, no location.
        self.client = genai.Client(enterprise=True, api_key=api_key, http_options=options)

    async def stream(self, system: str, user: str) -> AsyncIterator[str | Usage]:
        usage = Usage(0, 0)
        got_text = False
        reason = None
        config = genai_types.GenerateContentConfig(
            system_instruction=system, temperature=settings.TEMPERATURE, seed=settings.SEED,
            max_output_tokens=settings.MAX_TOKENS,
        )
        # Thinking tokens count against max_output_tokens and could use all 120 of them.
        # Not every model accepts MINIMAL: gemini-3.1-pro-preview needs LOW or more.
        config.thinking_config = genai_types.ThinkingConfig(thinking_level=genai_types.ThinkingLevel.MINIMAL)
        try:
            async for chunk in await self.client.aio.models.generate_content_stream(
                model=self.model, contents=user, config=config,
            ):
                if chunk.prompt_feedback and chunk.prompt_feedback.block_reason:
                    reason = str(chunk.prompt_feedback.block_reason.value)
                if chunk.candidates and chunk.candidates[0].finish_reason:
                    reason = str(chunk.candidates[0].finish_reason.value)
                if chunk.usage_metadata:
                    usage = Usage(chunk.usage_metadata.prompt_token_count or 0,
                                  chunk.usage_metadata.candidates_token_count or 0)
                if chunk.text:
                    got_text = True
                    yield chunk.text
        except genai_errors.APIError as e:
            raise ProviderError(_kind(e.code), str(e)) from e
        except TimeoutError as e:
            raise ProviderError("timeout", "no reply in time") from e
        except (aiohttp.ClientError, httpx.HTTPError) as e:  # the SDK uses either and does not wrap them
            raise ProviderError("unavailable", str(e)) from e
        if not got_text:
            raise ProviderError("blocked", f"no text returned, reason: {reason}")
        yield usage
