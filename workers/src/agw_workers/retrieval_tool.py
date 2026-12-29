"""The search_docs tool given to the two Microsoft frameworks, and its record keeping."""
import contextvars
from dataclasses import dataclass, field

from .agents.base import Passage
from .prompts import TOOL_RESULT, format_passages
from .retrieval import DenseIndex


@dataclass
class SearchLog:
    passages: list[Passage] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)


# One log per question, even when several questions run at the same time.
current_log: contextvars.ContextVar[SearchLog] = contextvars.ContextVar("search_log")


class SearchTool:
    def __init__(self, index: DenseIndex) -> None:
        self.index = index

    async def search(self, query: str) -> str:
        log = current_log.get()
        log.queries.append(query)
        found = await self.index.search(query)
        known = {p.chunk_id for p in log.passages}
        for passage, _ in found:
            if passage.chunk_id not in known:
                log.passages.append(Passage(passage.doc_id, passage.chunk_id, passage.score, len(log.passages) + 1))
        return TOOL_RESULT.format(context=format_passages((c.title, c.text) for _, c in found))
