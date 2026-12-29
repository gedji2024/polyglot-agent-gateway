"""Tool-calling agent written with Microsoft Agent Framework: same tool, prompt and model."""
from collections.abc import AsyncIterator
from importlib.metadata import version
from typing import Annotated

from agent_framework import Agent, tool
from agent_framework.openai import OpenAIChatCompletionClient

from .. import settings
from ..prompts import TOOL_SYSTEM, TOOL_USER
from ..retrieval import DenseIndex
from ..retrieval_tool import SearchLog, SearchTool, current_log
from .base import Event, Final, Info, Retrieved, TextDelta


class AgentFrameworkAgent:
    def __init__(self, index: DenseIndex | None = None) -> None:
        self.info = Info("agent-framework", "Microsoft Agent Framework", version("agent-framework-core"),
                         settings.LLM_MODEL, "the model decides whether and what to search, one search at most")
        search = SearchTool(index or DenseIndex())

        @tool(name="search_docs", description="Search the gRPC documentation. Returns text passages.",
              approval_mode="never_require")
        async def search_docs(query: Annotated[str, "What to look for, in plain words"]) -> str:
            return await search.search(query)

        self.agent = Agent(
            client=OpenAIChatCompletionClient(
                model=settings.LLM_MODEL, base_url=settings.LLM_URL, api_key=settings.LOCAL_KEY,
                function_invocation_configuration={"max_iterations": 1},
            ),
            name="docs_agent", instructions=TOOL_SYSTEM, tools=[search_docs],
            default_options={"temperature": settings.TEMPERATURE, "seed": settings.SEED,
                             "max_tokens": settings.MAX_TOKENS},
        )

    async def answer(self, question: str) -> AsyncIterator[Event]:
        log = SearchLog()
        token = current_log.set(log)
        final = Final()
        sent = False
        preamble = ""
        try:
            async for update in self.agent.run(TOOL_USER.format(question=question), stream=True):
                for content in update.contents:
                    if content.type == "usage":
                        usage = content.usage_details or {}
                        final.model_calls += 1
                        final.prompt_tokens += usage.get("input_token_count") or 0
                        final.completion_tokens += usage.get("output_token_count") or 0
                if not update.text:
                    continue
                if not log.queries:
                    preamble += update.text  # said before the search, so not an answer yet
                    continue
                if not sent:
                    sent = True
                    yield Retrieved(list(log.passages))
                final.text += update.text
                yield TextDelta(update.text)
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
