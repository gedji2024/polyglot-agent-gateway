"""Small retriever without a framework, used by the agents that are not about retrieval."""
import hashlib
import os

import numpy as np
from openai import AsyncOpenAI, OpenAI

from . import settings
from .agents.base import Passage
from .corpus import Chunk, shared_chunks


class DenseIndex:
    def __init__(self, chunks: list[Chunk] | None = None) -> None:
        self.chunks = chunks or shared_chunks()
        self.matrix = self._load_or_embed([c.text for c in self.chunks])
        self.client = AsyncOpenAI(base_url=settings.EMBED_URL, api_key=settings.LOCAL_KEY)

    def _load_or_embed(self, texts: list[str]) -> np.ndarray:
        """Five workers index the same chunks at start; the file saves four times the work."""
        key = hashlib.sha256("\0".join([settings.EMBED_MODEL, *texts]).encode()).hexdigest()[:16]
        path = settings.CACHE_DIR / f"embeddings-{key}.npy"
        if path.exists():
            return np.load(path)
        client = OpenAI(base_url=settings.EMBED_URL, api_key=settings.LOCAL_KEY)
        rows = []
        for i in range(0, len(texts), 16):
            rows += [d.embedding for d in client.embeddings.create(model=settings.EMBED_MODEL, input=texts[i:i + 16]).data]
        matrix = self._unit(np.array(rows, dtype=np.float32))
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(f"{path.stem}-{os.getpid()}.npy")
        np.save(partial, matrix)
        partial.replace(path)  # atomic: another worker never reads half a file
        return matrix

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
