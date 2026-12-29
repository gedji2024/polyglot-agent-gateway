"""Prompts shared by every agent so that wording is not what is compared."""
from collections.abc import Iterable

ABSTAIN = "NOT IN CORPUS"

RAG_SYSTEM = (
    "You answer questions about gRPC using only the passages you are given. "
    "Answer in one or two short sentences and include the exact name or value asked for. "
    f"If the passages do not contain the answer, reply only: {ABSTAIN}"
)
RAG_USER = "Passages:\n\n{context}\n\nQuestion: {question}\nAnswer:"

DIRECT_SYSTEM = (
    "You answer questions about gRPC from memory. "
    "Answer in one or two short sentences and include the exact name or value asked for. "
    f"If you do not know, reply only: {ABSTAIN}"
)

TOOL_SYSTEM = (
    "You answer questions about gRPC. First call the search_docs tool to find passages. "
    "Then answer using only those passages, in one or two short sentences, "
    "and include the exact name or value asked for. "
    f"If the passages do not contain the answer, reply only: {ABSTAIN}"
)

# With the bare question the 1.5B model never called the tool, whatever the system
# prompt said. Asking for the search in the user's turn is what works.
TOOL_USER = "Search the gRPC documentation for the answer to this question: {question}"

LIBRARIAN_SYSTEM = (
    "You are a librarian. Copy, word for word, the sentences from the passages that help answer "
    "the question. Do not answer the question yourself. Copy at most three sentences. "
    "If nothing helps, reply only: NOTHING FOUND"
)


def format_passages(items: Iterable[tuple[str, str]]) -> str:
    return "\n\n".join(f"[{i}] {title}\n{text}" for i, (title, text) in enumerate(items, 1))
