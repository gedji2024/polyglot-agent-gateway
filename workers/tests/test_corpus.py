from haystack.components.builders import PromptBuilder

from agw_workers.agents.haystack_rag import TEMPLATE, shared_documents
from agw_workers.corpus import CHUNK_WORDS, MAX_CHARS, load_documents, shared_chunks, split_text
from agw_workers.prompts import RAG_USER, format_passages


def test_chunks_are_bounded_and_cover_the_text():
    text = " ".join(f"w{i}" for i in range(1000))
    pieces = split_text(text)
    assert all(len(p.split()) <= CHUNK_WORDS and len(p) <= MAX_CHARS for p in pieces)
    assert {w for p in pieces for w in p.split()} == set(text.split())
    assert pieces[0].split()[-30:] == pieces[1].split()[:30]  # overlap


def test_a_word_longer_than_a_chunk_does_not_loop():
    assert len(split_text("x" * (3 * MAX_CHARS) + " end")) == 2


def test_chunk_ids_are_unique():
    ids = [c.chunk_id for c in shared_chunks()]
    assert len(ids) == len(set(ids)) > 200


def test_haystack_template_gives_the_shared_prompt():
    """The comparison is only fair if both frameworks send the same characters."""
    docs = load_documents()[:2]
    chunks = shared_chunks(docs)[:4]
    expected = RAG_USER.format(context=format_passages((c.title, c.text) for c in chunks), question="Why?")
    builder = PromptBuilder(template=TEMPLATE, required_variables=["documents", "question"])
    assert builder.run(documents=shared_documents(docs)[:4], question="Why?")["prompt"] == expected
