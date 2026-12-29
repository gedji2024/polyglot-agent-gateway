"""Retrieval agent written with Haystack: same chunks, prompt and model as LlamaIndex."""
from collections.abc import AsyncIterator
from importlib.metadata import version

from haystack import Document as HDocument
from haystack import Pipeline
from haystack.components.builders import ChatPromptBuilder
from haystack.components.embedders import OpenAIDocumentEmbedder, OpenAITextEmbedder
from haystack.components.generators.chat import OpenAIChatGenerator
from haystack.components.preprocessors import DocumentSplitter
from haystack.components.retrievers.in_memory import InMemoryBM25Retriever, InMemoryEmbeddingRetriever
from haystack.dataclasses import ChatMessage
from haystack.document_stores.in_memory import InMemoryDocumentStore
from haystack.utils import Secret

from .. import settings
from ..corpus import NATIVE_OVERLAP, NATIVE_TOKENS, Document, load_documents, shared_chunks
from ..prompts import RAG_SYSTEM
from .base import Event, Final, Info, Passage, Retrieved, TextDelta

# Produces the same text as prompts.format_passages plus prompts.RAG_USER;
# tests/test_prompts.py checks that.
TEMPLATE = (
    "Passages:\n\n{% for d in documents %}[{{ loop.index }}] {{ d.meta['title'] }}\n{{ d.content }}"
    "{% if not loop.last %}\n\n{% endif %}{% endfor %}\n\nQuestion: {{ question }}\nAnswer:"
)


def shared_documents(docs: list[Document]) -> list[HDocument]:
    return [
        HDocument(id=c.chunk_id, content=c.text, meta={"doc_id": c.doc_id, "title": c.title})
        for c in shared_chunks(docs)
    ]


def native_documents(docs: list[Document]) -> list[HDocument]:
    """Haystack's own splitter, used only by the retrieval benchmark.

    See NATIVE_TOKENS in corpus.py for the size.
    """
    source = [HDocument(content=d.text, meta={"doc_id": d.doc_id, "title": d.title}) for d in docs]
    splitter = DocumentSplitter(split_by="token", split_length=NATIVE_TOKENS, split_overlap=NATIVE_OVERLAP)
    return splitter.run(documents=source)["documents"]


def build_retrieval(documents: list[HDocument], mode: str, top_k: int = settings.TOP_K) -> Pipeline:
    """Pipeline whose last component is called `retriever`."""
    store = InMemoryDocumentStore(embedding_similarity_function="cosine")
    pipe = Pipeline()
    if mode == "bm25":
        store.write_documents(documents)
        pipe.add_component("retriever", InMemoryBM25Retriever(document_store=store, top_k=top_k))
        return pipe
    common = {"model": settings.EMBED_MODEL, "api_base_url": settings.EMBED_URL,
              "api_key": Secret.from_token(settings.LOCAL_KEY)}
    embedder = OpenAIDocumentEmbedder(progress_bar=False, batch_size=16, **common)
    store.write_documents(embedder.run(documents=documents)["documents"])
    pipe.add_component("embedder", OpenAITextEmbedder(prefix=settings.QUERY_PREFIX, **common))
    pipe.add_component("retriever", InMemoryEmbeddingRetriever(document_store=store, top_k=top_k))
    pipe.connect("embedder.embedding", "retriever.query_embedding")
    return pipe


def retrieval_input(question: str, mode: str) -> dict:
    return {"retriever": {"query": question}} if mode == "bm25" else {"embedder": {"text": question}}


def to_passages(documents: list[HDocument]) -> list[Passage]:
    return [Passage(d.meta["doc_id"], d.id, float(d.score or 0), i) for i, d in enumerate(documents, 1)]


class HaystackAgent:
    def __init__(self) -> None:
        self.mode = settings.RETRIEVER
        self.info = Info("haystack-rag", "Haystack", version("haystack-ai"), settings.LLM_MODEL,
                         f"{self.mode} retrieval, then one model call")
        self.retrieval = build_retrieval(shared_documents(load_documents()), self.mode)
        self.generation = Pipeline()
        self.generation.add_component("prompt", ChatPromptBuilder(
            template=[ChatMessage.from_system(RAG_SYSTEM), ChatMessage.from_user(TEMPLATE)],
        ))
        self.generation.add_component("llm", OpenAIChatGenerator(
            model=settings.LLM_MODEL, api_base_url=settings.LLM_URL,
            api_key=Secret.from_token(settings.LOCAL_KEY), timeout=settings.LLM_TIMEOUT_S, max_retries=0,
            generation_kwargs={
                "temperature": settings.TEMPERATURE, "max_tokens": settings.MAX_TOKENS,
                "seed": settings.SEED, "stream_options": {"include_usage": True},
            },
        ))
        self.generation.connect("prompt.prompt", "llm.messages")

    async def answer(self, question: str) -> AsyncIterator[Event]:
        found = await self.retrieval.run_async(retrieval_input(question, self.mode))
        documents = found["retriever"]["documents"]
        yield Retrieved(to_passages(documents))
        final = Final(model_calls=1)
        handle = self.generation.stream({"prompt": {"documents": documents, "question": question}})
        async for chunk in handle:
            if chunk.content:
                final.text += chunk.content
                yield TextDelta(chunk.content)
        usage = handle.result["llm"]["replies"][0].meta.get("usage") or {}
        final.prompt_tokens = usage.get("prompt_tokens", 0)
        final.completion_tokens = usage.get("completion_tokens", 0)
        yield final
