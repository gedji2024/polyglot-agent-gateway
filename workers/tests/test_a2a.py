"""The two agents talk over real HTTP with the official SDK; models and search are fakes."""
import asyncio
import socket
from contextlib import asynccontextmanager

import pytest
import uvicorn

from agw_workers.agents.a2a_writer import A2AWriterAgent
from agw_workers.agents.base import Final, Passage, Retrieved, TextDelta
from agw_workers.corpus import Chunk
from agw_workers.librarian import Librarian, build_app
from agw_workers.providers import ProviderError, Usage


class Model:
    name = model = "fake"

    def __init__(self, text, error=None):
        self.text, self.error, self.prompts = text, error, []

    async def stream(self, system, user):
        self.prompts.append(user)
        if self.error:
            raise self.error
        yield self.text
        yield Usage(10, 3)


class Index:
    async def search(self, query, top_k=4):
        return [(Passage("doc", "doc#0", 0.9, 1), Chunk("doc#0", "doc", "Title", "Deadlines are absolute."))]


@asynccontextmanager
async def librarian(model):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = f"http://127.0.0.1:{port}/"
    server = uvicorn.Server(uvicorn.Config(build_app(Librarian(model, Index()), url), port=port, log_level="error"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)
    try:
        yield url
    finally:
        server.should_exit = True
        await task


async def test_exchange():
    reader, writer = Model("Deadlines are absolute."), Model("Absolute.")
    async with librarian(reader) as url:
        events = [e async for e in A2AWriterAgent(writer, url).answer("Are deadlines absolute?")]
    assert events[0] == Retrieved([Passage("doc", "doc#0", 0.9, 1)])
    assert events[1] == TextDelta("Absolute.")
    final = events[2]
    assert isinstance(final, Final)
    assert (final.model_calls, final.prompt_tokens, final.completion_tokens) == (2, 20, 6)
    assert final.notes["a2a_task_id"]
    assert "Title\nDeadlines are absolute." in reader.prompts[0]
    assert "Title" not in writer.prompts[0]  # the writer sees the quotes, not the passages


async def test_failure_of_the_librarian_is_reported():
    async with librarian(Model("", error=ProviderError("timeout", "slow"))) as url:
        with pytest.raises(ProviderError, match="librarian failed"):
            async for _ in A2AWriterAgent(Model("never"), url).answer("q"):
                pass


async def test_absent_librarian_is_unavailable():
    with pytest.raises(ProviderError) as caught:
        async for _ in A2AWriterAgent(Model("never"), "http://127.0.0.1:9").answer("q"):
            pass
    assert caught.value.kind == "unavailable"
