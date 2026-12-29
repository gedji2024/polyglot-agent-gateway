"""Retrieval agent written with LlamaIndex."""
from collections.abc import AsyncIterator
from importlib.metadata import version

from llama_index.core import PromptTemplate, VectorStoreIndex
from llama_index.core.base.llms.types import ChatMessage, MessageRole
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.schema import Document as LIDocument
from llama_index.core.schema import MetadataMode, NodeWithScore, TextNode
from llama_index.embeddings.openai_like import OpenAILikeEmbedding
from llama_index.llms.openai_like import OpenAILike
from llama_index.retrievers.bm25 import BM25Retriever

from .. import settings
from ..corpus import NATIVE_OVERLAP, NATIVE_TOKENS, Document, load_documents, shared_chunks
from ..prompts import RAG_SYSTEM, RAG_USER, format_passages
from .base import Event, Final, Info, Passage, Retrieved, TextDelta


def shared_nodes(docs: list[Document]) -> list[TextNode]:
    return [
        TextNode(id_=c.chunk_id, text=c.text, metadata={"doc_id": c.doc_id, "title": c.title})
        for c in shared_chunks(docs)
    ]


def native_nodes(docs: list[Document]) -> list[TextNode]:
    """LlamaIndex's own splitter, used only by the retrieval benchmark."""
    source = [LIDocument(text=d.text, id_=d.doc_id, metadata={"doc_id": d.doc_id, "title": d.title}) for d in docs]
    return SentenceSplitter(chunk_size=NATIVE_TOKENS, chunk_overlap=NATIVE_OVERLAP).get_nodes_from_documents(source)


def build_retriever(nodes: list[TextNode], mode: str, top_k: int = settings.TOP_K):
    for node in nodes:  # index the passage text only, as in Haystack
        node.excluded_embed_metadata_keys = list(node.metadata)
        node.excluded_llm_metadata_keys = list(node.metadata)
    if mode == "bm25":
        return BM25Retriever.from_defaults(nodes=nodes, similarity_top_k=top_k)
    embed = OpenAILikeEmbedding(
        model_name=settings.EMBED_MODEL, api_base=settings.EMBED_URL, api_key=settings.LOCAL_KEY,
        embed_batch_size=16,
    )
    return VectorStoreIndex(nodes, embed_model=embed).as_retriever(similarity_top_k=top_k)


def query_text(question: str, mode: str) -> str:
    return question if mode == "bm25" else settings.QUERY_PREFIX + question


def to_passages(found: list[NodeWithScore]) -> list[Passage]:
    return [
        Passage(n.node.metadata["doc_id"], n.node.node_id, float(n.score or 0), i)
        for i, n in enumerate(found, 1)
    ]


class LlamaIndexAgent:
    def __init__(self) -> None:
        self.mode = settings.RETRIEVER
        self.info = Info("llamaindex-rag", "LlamaIndex", version("llama-index-core"), settings.LLM_MODEL,
                         f"{self.mode} retrieval, then one model call")
        self.retriever = build_retriever(shared_nodes(load_documents()), self.mode)
        self.prompt = PromptTemplate(RAG_USER)
        self.llm = OpenAILike(
            model=settings.LLM_MODEL, api_base=settings.LLM_URL, api_key=settings.LOCAL_KEY,
            is_chat_model=True, temperature=settings.TEMPERATURE, max_tokens=settings.MAX_TOKENS,
            timeout=settings.LLM_TIMEOUT_S, max_retries=0,
            additional_kwargs={"seed": settings.SEED, "stream_options": {"include_usage": True}},
        )

    async def answer(self, question: str) -> AsyncIterator[Event]:
        found = await self.retriever.aretrieve(query_text(question, self.mode))
        yield Retrieved(to_passages(found))
        context = format_passages(
            (n.node.metadata["title"], n.node.get_content(MetadataMode.NONE)) for n in found
        )
        messages = [
            ChatMessage(role=MessageRole.SYSTEM, content=RAG_SYSTEM),
            ChatMessage(role=MessageRole.USER, content=self.prompt.format(context=context, question=question)),
        ]
        final = Final(model_calls=1)
        async for part in await self.llm.astream_chat(messages):
            if part.delta:
                final.text += part.delta
                yield TextDelta(part.delta)
            usage = getattr(part.raw, "usage", None)
            if usage:
                final.prompt_tokens, final.completion_tokens = usage.prompt_tokens, usage.completion_tokens
        yield final
