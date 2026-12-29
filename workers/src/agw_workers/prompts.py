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

# For the agents that decide themselves whether to search. Three things were needed
# for the 1.5B model to use the tool (see docs/DESIGN.md): a short system prompt, a
# user turn that asks for a search, and the answering rules after the passages.
TOOL_SYSTEM = "You answer questions about gRPC with the help of the search_docs tool."
TOOL_USER = "Search the gRPC documentation for the answer to this question: {question}"
TOOL_RESULT = (
    "{context}\n\nAnswer the question using only these passages, in one or two short sentences, "
    "and include the exact name or value asked for. "
    f"If the passages do not contain the answer, reply only: {ABSTAIN}"
)

LIBRARIAN_SYSTEM = (
    "You are a librarian. Copy, word for word, the sentences from the passages that help answer "
    "the question. Do not answer the question yourself. Copy at most three sentences. "
    "If nothing helps, reply only: NOTHING FOUND"
)


def format_passages(items: Iterable[tuple[str, str]]) -> str:
    return "\n\n".join(f"[{i}] {title}\n{text}" for i, (title, text) in enumerate(items, 1))
