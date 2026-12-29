"""Agents without an agent framework: a no-retrieval baseline and a plain RAG loop."""
import os
from collections.abc import AsyncIterator
from importlib.metadata import version

from .. import settings
from ..prompts import DIRECT_SYSTEM, RAG_SYSTEM, RAG_USER, format_passages
from ..providers import ChatProvider, GeminiProvider, OpenAICompatProvider, Usage
from ..retrieval import DenseIndex
from .base import Event, Final, Info, Retrieved, TextDelta


async def run_model(provider: ChatProvider, system: str, user: str) -> AsyncIterator[TextDelta | Final]:
    final = Final(model_calls=1)
    async for part in provider.stream(system, user):
        if isinstance(part, Usage):
            final.prompt_tokens, final.completion_tokens = part.prompt_tokens, part.completion_tokens
        else:
            final.text += part
            yield TextDelta(part)
    yield final


class DirectAgent:
    """Closed book: shows what the model knows without the corpus."""

    def __init__(self, provider: ChatProvider | None = None) -> None:
        self.provider = provider or OpenAICompatProvider()
        self.info = Info("direct", "none", "-", self.provider.model, "no retrieval, baseline")

    async def answer(self, question: str) -> AsyncIterator[Event]:
        async for event in run_model(self.provider, DIRECT_SYSTEM, question):
            yield event


class PlainRagAgent:
    def __init__(self, provider: ChatProvider | None = None, index: DenseIndex | None = None,
                 info: Info | None = None) -> None:
        self.provider = provider or OpenAICompatProvider()
        self.index = index or DenseIndex()
        self.info = info or Info("plain-rag", "none", "-", self.provider.model,
                                 "dense retrieval, then one model call, no framework")

    async def answer(self, question: str) -> AsyncIterator[Event]:
        found = await self.index.search(question)
        yield Retrieved([p for p, _ in found])
        context = format_passages((c.title, c.text) for _, c in found)
        async for event in run_model(self.provider, RAG_SYSTEM, RAG_USER.format(context=context, question=question)):
            yield event


def gemini_agent() -> PlainRagAgent:
    """The plain RAG loop with Gemini. NOT EXECUTED AGAINST GOOGLE CLOUD, see docs/GEMINI.md."""
    key = os.environ.get("GEMINI_EXPRESS_API_KEY")
    if not key:
        raise SystemExit("GEMINI_EXPRESS_API_KEY is not set; see docs/GEMINI.md")
    provider = GeminiProvider(key, os.environ.get("GEMINI_MODEL", "gemini-2.5-flash"),
                              os.environ.get("GEMINI_BASE_URL"))
    return PlainRagAgent(provider, info=Info(
        "gemini-rag", "Google Gen AI SDK", version("google-genai"), provider.model,
        "dense retrieval, then one Gemini call"))
