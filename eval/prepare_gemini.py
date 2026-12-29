"""Writes the prompts of eval/gemini_eval.py: what `plain-rag` sends, question by question.

    workers/.venv/bin/python eval/prepare_gemini.py    # needs the embedding server
"""
import asyncio
import json
import pathlib

from agw_workers.prompts import RAG_SYSTEM, RAG_USER, format_passages
from agw_workers.retrieval import DenseIndex

ROOT = pathlib.Path(__file__).resolve().parents[1]


async def main():
    index = DenseIndex()
    out = ROOT / "eval" / "gemini_prompts"
    out.mkdir(exist_ok=True)
    for split in ("dev", "heldout"):
        with (out / f"{split}.jsonl").open("w") as file:
            for question in map(json.loads, (ROOT / f"eval/questions/{split}.jsonl").open()):
                found = await index.search(question["question"])
                context = format_passages((c.title, c.text) for _, c in found)
                file.write(json.dumps({
                    "question_id": question["id"], "system": RAG_SYSTEM,
                    "user": RAG_USER.format(context=context, question=question["question"]),
                    "passages": [{"doc_id": p.doc_id, "chunk_id": p.chunk_id, "rank": p.rank} for p, _ in found],
                }) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
