#!/usr/bin/env python3
"""Retrieval only: LlamaIndex and Haystack, BM25 and dense, shared and native chunks.

Run with the workers' environment, embedding server up:
  workers/.venv/bin/python eval/retrieval_bench.py --split dev
"""
import argparse
import json
import pathlib
import statistics
import time

from agw_workers.agents import haystack_rag as hs
from agw_workers.agents import llamaindex_rag as li
from agw_workers.corpus import load_documents

ROOT = pathlib.Path(__file__).resolve().parent.parent
K = 4


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "heldout"], required=True)
    split = parser.parse_args().split
    questions = [json.loads(line) for line in (ROOT / f"eval/questions/{split}.jsonl").open()]
    questions = [q for q in questions if q["answerable"]]
    docs = load_documents()
    rows, summary = [], []
    for chunking in ("shared", "native"):
        li_nodes = li.shared_nodes(docs) if chunking == "shared" else li.native_nodes(docs)
        hs_docs = hs.shared_documents(docs) if chunking == "shared" else hs.native_documents(docs)
        for mode in ("bm25", "dense"):
            retriever = li.build_retriever(li_nodes, mode)
            pipe = hs.build_retrieval(hs_docs, mode)

            def with_li(q, mode=mode, retriever=retriever):
                return li.to_passages(retriever.retrieve(li.query_text(q, mode)))

            def with_hs(q, mode=mode, pipe=pipe):
                return hs.to_passages(pipe.run(hs.retrieval_input(q, mode))["retriever"]["documents"])

            for name, search, n in (("llamaindex", with_li, len(li_nodes)), ("haystack", with_hs, len(hs_docs))):
                search("warm up")
                batch = []
                for q in questions:
                    start = time.perf_counter()
                    passages = search(q["question"])
                    ms = (time.perf_counter() - start) * 1000
                    ids = [p.doc_id for p in passages]
                    rank = next((i for i, d in enumerate(ids, 1) if d in q["gold_docs"]), None)
                    batch.append({"split": split, "chunking": chunking, "mode": mode, "framework": name,
                                  "question_id": q["id"], "rank": rank, "ms": round(ms, 3),
                                  "chunks": [p.chunk_id for p in passages], "docs": ids})
                rows += batch
                summary.append({
                    "chunking": chunking, "mode": mode, "framework": name, "chunks": n, "n": len(batch),
                    "hit_at_4": sum(b["rank"] is not None for b in batch),
                    "mrr_at_4": round(sum(1 / b["rank"] for b in batch if b["rank"]) / len(batch), 3),
                    "median_ms": round(statistics.median(b["ms"] for b in batch), 2),
                })
                print(summary[-1], flush=True)
    out = ROOT / "results/retrieval"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{split}_rows.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (out / f"{split}_summary.json").write_text(json.dumps(summary, indent=1) + "\n")


if __name__ == "__main__":
    main()
