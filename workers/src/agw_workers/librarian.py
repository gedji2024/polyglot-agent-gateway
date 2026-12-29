"""Librarian agent: an A2A server that finds passages and copies the useful sentences.

Start with: python -m agw_workers.librarian --port 9900
"""
import argparse
import logging
from dataclasses import asdict

import uvicorn
from a2a.helpers import (
    new_data_artifact_update_event,
    new_task_from_user_message,
    new_text_artifact_update_event,
    new_text_status_update_event,
)
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill, TaskState
from starlette.applications import Starlette

from .agents.base import Final
from .agents.plain import run_model
from .prompts import LIBRARIAN_SYSTEM, RAG_USER, format_passages
from .providers import ChatProvider, OpenAICompatProvider
from .retrieval import DenseIndex

log = logging.getLogger("librarian")


class Librarian(AgentExecutor):
    def __init__(self, provider: ChatProvider, index: DenseIndex) -> None:
        self.provider = provider
        self.index = index

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        task = context.current_task or new_task_from_user_message(context.message)
        await event_queue.enqueue_event(task)  # the protocol wants the task before any update

        async def status(state: TaskState, text: str) -> None:
            await event_queue.enqueue_event(new_text_status_update_event(task.id, task.context_id, state, text))

        await status(TaskState.TASK_STATE_WORKING, "searching the documentation")
        try:
            question = context.get_user_input()
            found = await self.index.search(question)
            passages = format_passages((chunk.title, chunk.text) for _, chunk in found)
            final = Final()
            prompt = RAG_USER.format(context=passages, question=question)
            async for event in run_model(self.provider, LIBRARIAN_SYSTEM, prompt):
                if isinstance(event, Final):
                    final = event
        except Exception:
            log.exception("task %s failed", task.id)
            await status(TaskState.TASK_STATE_FAILED, "search or model failed")
            return
        await event_queue.enqueue_event(
            new_text_artifact_update_event(task.id, task.context_id, "quotes", final.text, last_chunk=True))
        await event_queue.enqueue_event(new_data_artifact_update_event(
            task.id, task.context_id, "record",
            {"passages": [asdict(p) for p, _ in found],
             "prompt_tokens": final.prompt_tokens, "completion_tokens": final.completion_tokens}, last_chunk=True))
        await status(TaskState.TASK_STATE_COMPLETED, "done")

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        await event_queue.enqueue_event(new_text_status_update_event(
            context.task_id, context.context_id, TaskState.TASK_STATE_CANCELED, "cancelled"))


def build_app(executor: AgentExecutor, url: str) -> Starlette:
    card = AgentCard(
        name="librarian", version="0.1.0",
        description="Finds passages of the gRPC documentation and copies the sentences that help.",
        supported_interfaces=[AgentInterface(url=url, protocol_binding="JSONRPC", protocol_version="1.0")],
        capabilities=AgentCapabilities(streaming=True),
        default_input_modes=["text/plain"], default_output_modes=["text/plain", "application/json"],
        skills=[AgentSkill(id="quote", name="Quote the documentation", tags=["search", "grpc"],
                           description="Give a question, receive the sentences that help answer it.")],
    )
    handler = DefaultRequestHandler(executor, InMemoryTaskStore(), card)
    return Starlette(routes=[*create_agent_card_routes(card), *create_jsonrpc_routes(handler, "/")])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=9900)
    port = parser.parse_args().port
    logging.basicConfig(level=logging.INFO)
    for name in ("httpx", "httpx2"):  # one line per model request otherwise
        logging.getLogger(name).setLevel(logging.WARNING)
    app = build_app(Librarian(OpenAICompatProvider(), DenseIndex()), f"http://127.0.0.1:{port}/")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
