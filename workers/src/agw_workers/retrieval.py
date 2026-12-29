"""Small retriever without a framework, used by the agents that are not about retrieval."""
import numpy as np
from openai import AsyncOpenAI, OpenAI

from . import settings
from .agents.base import Passage
from .corpus import Chunk, shared_chunks


class DenseIndex:
    def __init__(self, chunks: list[Chunk] | None = None) -> None:
        self.chunks = chunks or shared_chunks()
        client = OpenAI(base_url=settings.EMBED_URL, api_key=settings.LOCAL_KEY)
        rows = []
        for i in range(0, len(self.chunks), 16):
            batch = [c.text for c in self.chunks[i:i + 16]]
            rows += [d.embedding for d in client.embeddings.create(model=settings.EMBED_MODEL, input=batch).data]
        self.matrix = self._unit(np.array(rows, dtype=np.float32))
        self.client = AsyncOpenAI(base_url=settings.EMBED_URL, api_key=settings.LOCAL_KEY)

    @staticmethod
    def _unit(m: np.ndarray) -> np.ndarray:
        return m / np.linalg.norm(m, axis=-1, keepdims=True)

    async def search(self, query: str, top_k: int = settings.TOP_K) -> list[tuple[Passage, Chunk]]:
        got = await self.client.embeddings.create(
            model=settings.EMBED_MODEL, input=[settings.QUERY_PREFIX + query])
        scores = self.matrix @ self._unit(np.array(got.data[0].embedding, dtype=np.float32))
        best = np.argsort(-scores, kind="stable")[:top_k]
        return [
            (Passage(self.chunks[i].doc_id, self.chunks[i].chunk_id, float(scores[i]), rank), self.chunks[i])
            for rank, i in enumerate(best, 1)
        ]
