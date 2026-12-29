"""gRPC server around one agent. Start with: python -m agw_workers.server --agent plain-rag --port 7101"""
import argparse
import asyncio
import contextlib
import importlib
import logging
import signal

import grpc
import openai

from .agents.base import Agent, Final, Retrieved, TextDelta
from .pb import agentgw_pb2 as pb
from .pb import agentgw_pb2_grpc as pb_grpc
from .providers import ProviderError

log = logging.getLogger("worker")

# Imported only when chosen, so that a worker loads one framework and not all of them.
AGENTS = {
    "direct": ("plain", "DirectAgent"),
    "plain-rag": ("plain", "PlainRagAgent"),
    "gemini-rag": ("plain", "gemini_agent"),
    "llamaindex-rag": ("llamaindex_rag", "LlamaIndexAgent"),
    "haystack-rag": ("haystack_rag", "HaystackAgent"),
    "semantic-kernel": ("semantic_kernel_agent", "SemanticKernelAgent"),
    "agent-framework": ("agent_framework_agent", "AgentFrameworkAgent"),
    "a2a-pair": ("a2a_writer", "A2AWriterAgent"),
}

PROVIDER_CODES = {
    "rate_limited": grpc.StatusCode.RESOURCE_EXHAUSTED,
    "unauthenticated": grpc.StatusCode.FAILED_PRECONDITION,  # our key is wrong, not the caller's
    "unavailable": grpc.StatusCode.UNAVAILABLE,
    "timeout": grpc.StatusCode.DEADLINE_EXCEEDED,
    "blocked": grpc.StatusCode.FAILED_PRECONDITION,
}


def status_of(error: BaseException | None) -> grpc.StatusCode:
    """Classify an error. Frameworks wrap the client's exception, so look at the causes too."""
    while error is not None:
        if isinstance(error, ProviderError):
            return PROVIDER_CODES.get(error.kind, grpc.StatusCode.INTERNAL)
        if isinstance(error, openai.APITimeoutError):
            return grpc.StatusCode.DEADLINE_EXCEEDED
        if isinstance(error, openai.APIConnectionError):
            return grpc.StatusCode.UNAVAILABLE
        error = error.__cause__ or error.__context__
    return grpc.StatusCode.INTERNAL


def to_event(event: Retrieved | TextDelta | Final) -> pb.AnswerEvent:
    match event:
        case Retrieved(passages):
            return pb.AnswerEvent(retrieved=pb.Retrieved(passages=[
                pb.Passage(doc_id=p.doc_id, chunk_id=p.chunk_id, score=p.score, rank=int(p.rank)) for p in passages]))
        case TextDelta(text):
            return pb.AnswerEvent(delta=pb.TextDelta(text=text))
        case Final():
            return pb.AnswerEvent(final=pb.Final(
                text=event.text, prompt_tokens=event.prompt_tokens, completion_tokens=event.completion_tokens,
                model_calls=event.model_calls, notes=event.notes))


class Worker(pb_grpc.AgentWorkerServicer):
    def __init__(self, agent: Agent) -> None:
        self.agent = agent

    async def Describe(self, request: pb.DescribeRequest, context: grpc.aio.ServicerContext) -> pb.AgentInfo:
        info = self.agent.info
        return pb.AgentInfo(agent_id=info.agent_id, framework=info.framework, model=info.model,
                            framework_version=info.framework_version, description=info.description)

    async def Answer(self, request: pb.AnswerRequest, context: grpc.aio.ServicerContext):
        try:
            # When the caller cancels, grpc cancels this coroutine; aclosing then
            # closes the agent's generator, which closes the request to the model.
            async with contextlib.aclosing(self.agent.answer(request.question)) as events:
                async for event in events:
                    yield to_event(event)
        except Exception as error:
            log.exception("call %s failed", request.call_id)
            await context.abort(status_of(error), f"{type(error).__name__}: {error}"[:300])


async def start(agent: Agent, address: str) -> tuple[grpc.aio.Server, int]:
    server = grpc.aio.server()
    pb_grpc.add_AgentWorkerServicer_to_server(Worker(agent), server)
    port = server.add_insecure_port(address)
    await server.start()
    return server, port


async def serve(agent_id: str, port: int) -> None:
    module, name = AGENTS[agent_id]
    agent = getattr(importlib.import_module(f".agents.{module}", __package__), name)()
    server, _ = await start(agent, f"127.0.0.1:{port}")
    log.info("%s listening on port %d", agent_id, port)
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    await stop.wait()
    await server.stop(grace=10)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", choices=AGENTS, required=True)
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    for name in ("httpx", "httpx2"):  # one line per model request otherwise
        logging.getLogger(name).setLevel(logging.WARNING)
    asyncio.run(serve(args.agent, args.port))


if __name__ == "__main__":
    main()
