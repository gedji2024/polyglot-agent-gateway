"""Tool-calling agent written with Semantic Kernel."""
from collections.abc import AsyncIterator
from importlib.metadata import version
from typing import Annotated

from openai import AsyncOpenAI
from semantic_kernel.agents import ChatCompletionAgent
from semantic_kernel.connectors.ai.function_choice_behavior import FunctionChoiceBehavior
from semantic_kernel.connectors.ai.open_ai import OpenAIChatCompletion, OpenAIChatPromptExecutionSettings
from semantic_kernel.functions import KernelArguments, kernel_function

from .. import settings
from ..prompts import TOOL_SYSTEM, TOOL_USER
from ..retrieval import DenseIndex
from ..retrieval_tool import SearchLog, SearchTool, current_log
from .base import Event, Final, Info, Retrieved, TextDelta


class DocsPlugin:
    def __init__(self, tool: SearchTool) -> None:
        self.tool = tool

    @kernel_function(name="search_docs", description="Search the gRPC documentation. Returns text passages.")
    async def search_docs(self, query: Annotated[str, "What to look for, in plain words"]) -> str:
        return await self.tool.search(query)


class SemanticKernelAgent:
    def __init__(self, index: DenseIndex | None = None) -> None:
        self.info = Info("semantic-kernel", "Semantic Kernel", version("semantic-kernel"), settings.LLM_MODEL,
                         "the model decides whether and what to search, one search at most")
        client = AsyncOpenAI(base_url=settings.LLM_URL, api_key=settings.LOCAL_KEY,
                             timeout=settings.LLM_TIMEOUT_S, max_retries=0)
        behavior = FunctionChoiceBehavior.Auto()
        behavior.maximum_auto_invoke_attempts = 1
        self.agent = ChatCompletionAgent(
            name="docs_agent", instructions=TOOL_SYSTEM,
            service=OpenAIChatCompletion(ai_model_id=settings.LLM_MODEL, async_client=client),
            plugins=[DocsPlugin(SearchTool(index or DenseIndex()))],
            function_choice_behavior=behavior,
            arguments=KernelArguments(settings=OpenAIChatPromptExecutionSettings(
                temperature=settings.TEMPERATURE, seed=settings.SEED, max_tokens=settings.MAX_TOKENS,
            )),
        )

    async def answer(self, question: str) -> AsyncIterator[Event]:
        log = SearchLog()
        token = current_log.set(log)
        final = Final()
        sent = False
        preamble = ""
        try:
            async for item in self.agent.invoke_stream(TOOL_USER.format(question=question)):
                usage = (item.message.metadata or {}).get("usage")
                if usage and usage.prompt_tokens:
                    final.model_calls += 1
                    final.prompt_tokens += usage.prompt_tokens
                    final.completion_tokens += usage.completion_tokens
                text = item.message.content
                if not text:
                    continue
                if not log.queries:
                    preamble += text  # said before the search, so not an answer yet
                    continue
                if not sent:
                    sent = True
                    yield Retrieved(list(log.passages))
                final.text += text
                yield TextDelta(text)
        finally:
            try:
                current_log.reset(token)
            except ValueError:
                pass  # closed from another context after a cancellation
        if not sent:
            yield Retrieved(list(log.passages))
            if preamble:
                final.text = preamble
                yield TextDelta(preamble)
        final.notes = {"queries": " | ".join(log.queries), "tool_calls": str(len(log.queries))}
        yield final
