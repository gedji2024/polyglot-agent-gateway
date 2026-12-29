"""The gRPC server around an agent, over a real socket."""
import asyncio

import grpc
import pytest

from agw_workers.agents.base import Final, Info, Passage, Retrieved, TextDelta
from agw_workers.pb import agentgw_pb2 as pb
from agw_workers.pb import agentgw_pb2_grpc as pb_grpc
from agw_workers.providers import ProviderError
from agw_workers.server import start


class Scripted:
    info = Info("scripted", "none", "-", "none", "for tests")

    def __init__(self, events=(), error=None, hang=False):
        self.events, self.error, self.hang = events, error, hang
        self.closed = asyncio.Event()

    async def answer(self, question):
        try:
            for event in self.events:
                yield event
            if self.hang:
                await asyncio.sleep(60)
            if self.error:
                raise self.error
        finally:
            self.closed.set()


@pytest.fixture
async def connect():
    servers = []

    async def _connect(agent):
        server, port = await start(agent, "127.0.0.1:0")
        channel = grpc.aio.insecure_channel(f"127.0.0.1:{port}")
        servers.append((server, channel))
        return pb_grpc.AgentWorkerStub(channel)

    yield _connect
    for server, channel in servers:
        await channel.close()
        await server.stop(None)


async def test_events_keep_their_order(connect):
    stub = await connect(Scripted([Retrieved([Passage("d", "d#0", 0.5, 1)]), TextDelta("hi"), Final("hi", 3, 1, 1, {"k": "v"})]))
    events = [e async for e in stub.Answer(pb.AnswerRequest(question="q"))]
    assert [e.WhichOneof("event") for e in events] == ["retrieved", "delta", "final"]
    assert events[0].retrieved.passages[0].chunk_id == "d#0"
    assert events[2].final.notes == {"k": "v"}
    assert (await stub.Describe(pb.DescribeRequest())).agent_id == "scripted"


@pytest.mark.parametrize(("error", "code"), [
    (ProviderError("rate_limited", "x"), grpc.StatusCode.RESOURCE_EXHAUSTED),
    (ProviderError("unavailable", "x"), grpc.StatusCode.UNAVAILABLE),
    (ProviderError("timeout", "x"), grpc.StatusCode.DEADLINE_EXCEEDED),
    (ValueError("bug"), grpc.StatusCode.INTERNAL),
])
async def test_errors_become_status_codes(connect, error, code):
    stub = await connect(Scripted(error=error))
    with pytest.raises(grpc.aio.AioRpcError) as caught:
        async for _ in stub.Answer(pb.AnswerRequest(question="q")):
            pass
    assert caught.value.code() == code


async def test_a_wrapped_error_keeps_its_code(connect):
    wrapped = RuntimeError("framework error")
    wrapped.__cause__ = ProviderError("unavailable", "x")
    stub = await connect(Scripted(error=wrapped))
    with pytest.raises(grpc.aio.AioRpcError) as caught:
        async for _ in stub.Answer(pb.AnswerRequest(question="q")):
            pass
    assert caught.value.code() == grpc.StatusCode.UNAVAILABLE


async def test_cancelling_the_call_stops_the_agent(connect):
    agent = Scripted([TextDelta("a")], hang=True)
    stub = await connect(agent)
    call = stub.Answer(pb.AnswerRequest(question="q"))
    await anext(aiter(call))
    call.cancel()
    await asyncio.wait_for(agent.closed.wait(), 5)
