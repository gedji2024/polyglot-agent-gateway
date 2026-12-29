# Evaluation protocol

Written and committed before any agent existed in this repository. Changes after
the first held-out run must be listed at the end, under "Amendments".

## Questions

- `questions/dev.jsonl`: 12 questions (10 answerable, 2 not). May be used to fix
  bugs, choose prompts and choose the retrieval configuration.
- `questions/heldout.jsonl`: 30 questions (24 answerable, 6 not). Run once with the
  frozen configuration. It must not be used for tuning.
- All questions, references and matching rules were **written by an AI assistant**
  that had read the corpus. No independent person has reviewed them. "Held-out"
  therefore means "not used for tuning", not "written by someone else".
- The author chose short factual questions so that they can be scored by fixed
  rules. They do not represent real user questions.

## Conditions held equal

Same GGUF model file, temperature 0, seed 42, at most 120 output tokens, same
corpus, same pre-computed chunks, top k = 4, and the same answer prompt where the
framework lets us set it. The prompt cache of the model server is off, otherwise
the second agent to ask a question would get its prompt processed for free.
Questions run one at a time; the order of agents rotates from one question to the
next. Timings include the gateway.

The tool-calling agents (Semantic Kernel, Microsoft Agent Framework) let the model
decide whether and what to search, so they are a different design and not only a
different library. The A2A pair makes two model calls. The no-retrieval baseline
shows what the model already knows.

## Metrics, computed by `score.py`

1. **Correct** (answerable questions): every regular expression in `must_match`
   matches the answer, none in `must_not_match` does, and the answer is not an
   abstention. An error or a timeout counts as not correct.
2. **Abstained correctly** (unanswerable questions): the answer contains
   `NOT IN CORPUS`, case-insensitive. An error does not count.
3. **Wrongly abstained** (answerable questions).
4. **Hit@4**: a gold document is among the retrieved passages. **MRR@4**: mean of
   1/rank of the first gold document. Answerable questions only.
5. **Latency**: median and maximum of end-to-end time, and median time to first token.

Proportions are given with 95% Wilson intervals. Primary comparison: LlamaIndex
against Haystack on metric 1, exact two-sided McNemar test, threshold 0.05. Other
pairs are descriptive only.

## Expectation, stated in advance

With the same chunks and embeddings, LlamaIndex and Haystack should give nearly
the same answers; differences should come from BM25 variants, passage formatting
and overhead. With 24 questions only large differences can be detected.

## Known limits

Regular expressions can accept a wrong sentence containing the right term, or
refuse a correct paraphrase. The Rails review UI exists for human verdicts; none
are claimed until a person has recorded them.

## Amendments

Made before any held-out run:

1. Agent `plain-rag` added: the same dense retrieval and prompt as the two RAG
   frameworks, without a framework. It is a control for framework overhead.
2. Retriever chosen on the dev questions with this rule: best MRR@4 averaged over
   both frameworks on the shared chunks. Dense 1.000, BM25 0.879, so `dense`.
   See `results/retrieval/dev_summary.json`.
3. Frameworks' own splitters are used only in the retrieval benchmark, at 140
   tokens. At 256 tokens both produced chunks above the 512-token window of the
   embedding model, because they count with a different tokenizer.
4. Prompts of the two tool-calling agents, changed twice on the development
   questions. With the bare question the model never called the search tool (0 of 6,
   both frameworks, two system prompts). A user turn that asks for a search and a
   short system prompt gave 12 of 12; the answering rules moved to the tool result.
   The tool stays optional, with at most one search. See docs/DESIGN.md. These two
   agents had more prompt work than the others, which are frozen since run dev-1.
5. After the first development run, the prompts of the RAG agents are frozen. The
   small model abstains wrongly on 4 of 10 answerable development questions although
   the right document was retrieved. This is left as it is and reported.
6. Gemini is added as an outside reference, not as part of the primary comparison:
   the frozen `plain-rag` prompts of the held-out questions, sent once to each model.
   Prompts were generated before any held-out answer existed.

Made after the held-out run:

7. Three calls of the last question timed out because the machine ran out of memory.
   They count as errors in the results. They were asked again once, after correcting
   the setup, and saved apart. No prompt, rule or question changed. See
   `results/agents/heldout-1/NOTE.md`.
