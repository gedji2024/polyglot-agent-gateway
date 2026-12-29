"""Loads the corpus and cuts it into the chunks shared by every agent."""
import pathlib
import re
from dataclasses import dataclass

from . import settings

CHUNK_WORDS = 180
OVERLAP_WORDS = 30
# Word counts underestimate tokens in code; this keeps chunks under the
# 512-token window of the embedding model.
MAX_CHARS = 1300

# Size given to the frameworks' own splitters. Both count with OpenAI's tokenizer,
# while the embedding model uses WordPiece, where a Markdown table rule is one
# token per dash: 256 tokens for them reached 606 and 663 for the model.
NATIVE_TOKENS = 140
NATIVE_OVERLAP = 30


@dataclass(frozen=True)
class Document:
    doc_id: str
    title: str
    text: str


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    text: str


def load_documents(root: pathlib.Path | None = None) -> list[Document]:
    folder = (root or settings.ROOT) / "corpus" / "docs"
    docs = []
    for path in sorted(folder.glob("*.md")):
        text = path.read_text()
        docs.append(Document(path.stem, text.splitlines()[0].removeprefix("# ").strip(), text))
    if not docs:
        raise FileNotFoundError(f"no corpus in {folder}")
    return docs


def split_text(text: str) -> list[str]:
    """Greedy split on whitespace, bounded by words and characters, with overlap."""
    words = re.findall(r"\S+\s*", text)
    pieces, start = [], 0
    while start < len(words):
        end, size = start, 0
        while end < len(words) and end - start < CHUNK_WORDS and (
            end == start or size + len(words[end]) <= MAX_CHARS
        ):
            size += len(words[end])
            end += 1
        pieces.append("".join(words[start:end]).strip()[:MAX_CHARS])
        if end == len(words):
            break
        start = max(end - OVERLAP_WORDS, start + 1)
    return pieces


def shared_chunks(docs: list[Document] | None = None) -> list[Chunk]:
    chunks = []
    for doc in docs or load_documents():
        for i, piece in enumerate(split_text(doc.text)):
            chunks.append(Chunk(f"{doc.doc_id}#{i}", doc.doc_id, doc.title, piece))
    return chunks
