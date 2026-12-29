"""Writer agent: asks the librarian agent for quotes over A2A, then answers from them."""
from collections.abc import AsyncIterator
from importlib.metadata import version

import httpx
from a2a.client import ClientConfig, create_client
from a2a.client.errors import A2AClientError, A2AClientTimeoutError
from a2a.helpers import get_data_parts, get_message_text, get_text_parts, new_text_message
from a2a.types import Role, SendMessageRequest, TaskState

from .. import settings
from ..prompts import RAG_SYSTEM, RAG_USER
from ..providers import ChatProvider, OpenAICompatProvider, ProviderError
from .base import Event, Final, Info, Passage, Retrieved
from .plain import run_model


class A2AWriterAgent:
    def __init__(self, provider: ChatProvider | None = None, librarian_url: str = settings.LIBRARIAN_URL) -> None:
        self.provider = provider or OpenAICompatProvider()
        self.librarian_url = librarian_url
        self.info = Info("a2a-pair", "A2A Python SDK", version("a2a-sdk"), self.provider.model,
                         "a librarian agent quotes passages, this agent answers from the quotes")

    async def answer(self, question: str) -> AsyncIterator[Event]:
        quotes, facts, task_id = await self._ask_librarian(question)
        yield Retrieved([Passage(**p) for p in facts["passages"]])
        prompt = RAG_USER.format(context=quotes, question=question)
        async for event in run_model(self.provider, RAG_SYSTEM, prompt):
            if isinstance(event, Final):
                event.model_calls += 1
                event.prompt_tokens += int(facts["prompt_tokens"])
                event.completion_tokens += int(facts["completion_tokens"])
                event.notes = {"quotes": quotes, "a2a_task_id": task_id}
            yield event

    async def _ask_librarian(self, question: str) -> tuple[str, dict, str]:
        """Return the quotes, the librarian's record of its work and the A2A task id."""
        try:
            return await self._exchange(question)
        except A2AClientTimeoutError as e:
            raise ProviderError("timeout", "the librarian did not answer in time") from e
        except (A2AClientError, httpx.HTTPError) as e:
            raise ProviderError("unavailable", f"cannot reach the librarian: {e}") from e

    async def _exchange(self, question: str) -> tuple[str, dict, str]:
        quotes, facts, task_id = "", None, ""
        # The client reads the librarian's agent card to learn how to reach it.
        # Its default HTTP timeout is 5 seconds, too short for a model on CPU.
        http = httpx.AsyncClient(timeout=settings.LLM_TIMEOUT_S)
        client = await create_client(self.librarian_url, ClientConfig(httpx_client=http))
        async with client:  # also closes http
            request = SendMessageRequest(message=new_text_message(question, role=Role.ROLE_USER))
            async for event in client.send_message(request):
                if event.HasField("task"):
                    task_id = event.task.id
                elif event.HasField("artifact_update"):
                    parts = event.artifact_update.artifact.parts
                    quotes += "".join(get_text_parts(parts))
                    facts = next(iter(get_data_parts(parts)), facts)
                elif event.HasField("status_update"):
                    status = event.status_update.status
                    if status.state == TaskState.TASK_STATE_FAILED:
                        raise ProviderError("unavailable", f"librarian failed: {get_message_text(status.message)}")
        if facts is None:
            raise ProviderError("unavailable", "librarian returned no result")
        return quotes, facts, task_id
