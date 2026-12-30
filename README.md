# polyglot-agent-gateway

**Personal project, built with AI assistance.**

A gateway that sends questions to several AI agents, records every admitted call and
lets a person compare the answers. The question set is fixed and documented, over a
public, openly licensed corpus (38 pages of the gRPC documentation). Everything runs on
one CPU-only machine with small open-weight models. No paid API is needed.

This is a practice project. It has no users, and it has never run in production.

```mermaid
flowchart LR
  L[Load client<br/>Rust] -- gRPC --> G
  E[Evaluation<br/>Python] -- gRPC --> G
  G[Gateway<br/>Go] -- gRPC streams --> W
  subgraph W[Agent workers, Python]
    direction TB
    A1[direct, plain-rag]
    A2[LlamaIndex, Haystack]
    A3[Semantic Kernel,<br/>Microsoft Agent Framework]
    A4[A2A writer]
  end
  A4 -- A2A --> B[A2A librarian]
  W --> M[llama.cpp<br/>Qwen2.5-1.5B, bge-small]
  G -- runs, calls --> P[(PostgreSQL)]
  P --> Q[GraphQL read API<br/>in the gateway]
  R[Review UI<br/>Ruby on Rails] -- reads all,<br/>writes verdicts --> P
```

## Where to look

| Part | Folder | What it shows |
|---|---|---|
| Gateway | [`gateway/`](gateway) | Go: gRPC streaming, deadlines, cancellation, bounded concurrency, GraphQL with batching, table tests, `-race`, benchmarks |
| Review UI | [`review/`](review) | Rails 8.1: models, validations, migrations, Turbo frames, blind review, model, controller and browser tests, RuboCop |
| Agents | [`workers/`](workers) | the same retrieval task in LlamaIndex and Haystack; tool calling in Semantic Kernel and Microsoft Agent Framework; an A2A exchange |
| Load client | [`loadclient/`](loadclient) | Rust: closed-loop and open-loop load, p50, p95, p99 |
| Evaluation | [`eval/`](eval) | [protocol](eval/PROTOCOL.md) written before the agents, questions, scoring |
| Results | [`results/`](results) | raw files behind every number below |

Start with [`limiter.go`](gateway/internal/limiter/limiter.go),
[`gateway.go`](gateway/internal/gateway/gateway.go) and
[`verdict.rb`](review/app/models/verdict.rb). Design choices are in
[`docs/DESIGN.md`](docs/DESIGN.md).

## Results

Machine: 4 virtual CPUs (Xeon 2.90 GHz), 8 GB of RAM, no GPU. The rules were fixed before
the runs ([protocol](eval/PROTOCOL.md)). **The questions were written by an AI
assistant.** The held-out set was used once, with frozen prompts.

### Answers, held-out set

24 answerable questions and 6 that the corpus does not answer. Scored by fixed rules, not
by people. Raw data: [`results/agents/heldout-1`](results/agents/heldout-1).

| Agent | Correct | 95% interval | Abstained correctly | Right page in top 4 | Median time |
|---|---|---|---|---|---|
| `direct` (no documents) | 1/24 | 1% to 20% | 1/6 | - | 0.7 s |
| `plain-rag` (no framework) | 19/24 | 60% to 91% | 6/6 | 24/24 | 7.5 s |
| `llamaindex-rag` | 19/24 | 60% to 91% | 6/6 | 24/24 | 7.6 s |
| `haystack-rag` | 18/24 | 55% to 88% | 6/6 | 23/24 | 7.6 s |
| `semantic-kernel` (tool call) | 14/24 | 39% to 76% | 1/6 | 22/24 | 10.9 s |
| `agent-framework` (tool call) | 16/24 | 47% to 82% | 2/6 | 23/24 | 12.1 s |
| `a2a-pair` (two agents) | 18/24 | 55% to 88% | 1/6 | 24/24 | 9.5 s |

- **LlamaIndex and Haystack: no difference detected** (exact McNemar p = 1.0). They
  disagree on one question, because two passages were nearly tied. The version without a
  framework does as well.
- **Retrieval is what helps**: the model alone answers 1 question of 24.
- **More steps did not help here.** With this small model, tool calling and the A2A pair
  were slower, not better, and followed the "say NOT IN CORPUS" rule less often. Some of
  these failures are invented answers, others are only wording or a timeout.
  The comparison is descriptive: the intervals for correct answers overlap.
- **The development set did not predict this**: there, every retrieval agent had 5/10.
- Three calls on the last question timed out because of a mistake in the test setup.
  They count as errors; see the [note](results/agents/heldout-1/NOTE.md).

Outside reference, same prompts and passages as `plain-rag`: `gemini-3.1-flash-lite`
and `gemini-3.5-flash` through the REST API. Each has 22/24 correct (74% to 98%) and 6/6
abstentions, on the same questions but with different replies
([notes](results/agents/GEMINI_NOTE.md)). They did not go through the gateway, so their
times are not comparable. The `gemini-rag` agent, which uses Google's SDK, is **NOT EXECUTED
AGAINST GOOGLE CLOUD**. See [`docs/GEMINI.md`](docs/GEMINI.md).

### Retrieval alone, held-out set

Right page in the top 4 (mean reciprocal rank). [Raw data](results/retrieval).

| Chunks | Search | LlamaIndex | Haystack |
|---|---|---|---|
| shared | BM25 | 24/24 (0.938) | 24/24 (0.910) |
| shared | dense | 24/24 (0.885) | 24/24 (0.885) |
| each framework's own | BM25 | 24/24 (0.979) | 24/24 (0.951) |
| each framework's own | dense | 23/24 (0.938) | 23/24 (0.910) |

Dense search was chosen on the development questions. On the held-out ones BM25 ranked
slightly better. The choice was kept, as the protocol requires.

### Load and overload

Synthetic workers, no language model. Client, gateway, worker and PostgreSQL share the
machine. Values are the range over three runs of 10 s.
[Raw data](results/load/run-1).

20 slots of about 100 ms, so 200 calls per second at best, and 20 places in line:

| Offered per second | Answered per second | Refused | p50 | p95 | p99 |
|---|---|---|---|---|---|
| 100 | 99 | 0% | 103 ms | 108 to 167 ms | 120 to 221 ms |
| 160 | 158 to 159 | 0% | 103 ms | 106 to 109 ms | 118 to 126 ms |
| 200 | 193 | 2% | 155 to 172 ms | 200 to 202 ms | 215 to 223 ms |
| 300 | 191 to 193 | 35% | 183 to 192 ms | 209 to 219 ms | 227 to 251 ms |
| 600 | 191 to 194 | 67% to 68% | 194 to 197 ms | 210 to 239 ms | 230 to 271 ms |

At three times its capacity the gateway still answers 191 calls per second or more, and
the median refusal takes about 1 ms. With a line so long that nobody is refused (one run,
300 per second), the median rises to 2.5 s, p99 to 4.9 s, and 261 calls of 3,000 reach
their 5 s limit (the Rust client reports them as `CANCELLED`).

With a 1 ms worker and 512 slots, each call being written to PostgreSQL:

| Callers | Calls per second | p50 | p95 | p99 |
|---|---|---|---|---|
| 1 | 183 to 184 | 5.5 ms | 5.8 to 5.9 ms | 9 to 11 ms |
| 8 | 2,424 to 2,477 | 2.9 to 3.0 ms | 4.7 ms | 6.5 to 7.5 ms |
| 32 | 3,162 to 3,301 | 9.1 to 9.5 ms | 13 ms | 27 to 28 ms |
| 128 | 3,344 to 3,412 | 36 ms | 43 to 44 ms | 89 to 105 ms |

One caller waits longer than eight do. The cause was not investigated.

Go benchmarks (five runs each, [raw](results/bench/go.txt)): 70 to 77 ns to take and give
back a slot, 0 allocations; 24 to 30 µs for a full `Ask` in memory; 0.37 to 0.42 ms to
save a call and its passages in PostgreSQL.

![Review UI: one question, five answers side by side](docs/review-ui.png)

## Run it

Needs Ubuntu, about 6 GB of free memory, Go 1.27, Rust 1.101, Ruby 3.4, uv and
PostgreSQL 18.

```bash
scripts/setup.sh        # downloads models (1.3 GB), creates roles, installs packages
scripts/up.sh           # models, workers, gateway
(cd review && bin/rails server)   # http://localhost:3000

workers/.venv/bin/python eval/run_eval.py --split dev --label my-run
workers/.venv/bin/python eval/score.py results/agents/my-run
scripts/down.sh
scripts/loadtest.sh results/load/my-run
```

GraphQL is at <http://127.0.0.1:7080/graphql>:

```graphql
{ runs(first: 3) { items { question calls { agentId status latencyMs passages { docId } } } } }
```

## Tests

```bash
export AGW_TEST_DATABASE_URL=postgres://agw:agw@127.0.0.1:5432/agw_test
(cd gateway && go test -race ./... && go test -run '^$' -bench . ./...)
(cd review && bin/ci)
(cd workers && .venv/bin/pytest)
(cd loadclient && cargo test && cargo clippy --all-targets -- -D warnings)
```

Without that variable, the Go tests that need PostgreSQL are skipped. Saved outputs are
in [`results/tests/`](results/tests). The [CI workflow](.github/workflows/ci.yml) runs
the four test suites on GitHub. It does not download models or repeat the measurements.

## Limits

- The questions, references and scoring rules were written by an AI assistant. No
  independent person has reviewed them, and no human verdict has been recorded yet.
- The question set is small and easy for retrieval. Only large differences between
  agents could be detected.
- The answer model is very small. Results say little about the same frameworks with a
  larger model.
- No authentication and no TLS: everything listens on localhost. In the review UI, a
  reviewer's name is free text and not an account.
- One gateway process. Its limits are held in memory and not shared between processes.
- Refused calls are counted, not stored.

## Licences

Code: [MIT](LICENSE). Corpus: gRPC Authors, CC BY 4.0 for text and Apache 2.0 for code
samples, see [`corpus/ATTRIBUTION.md`](corpus/ATTRIBUTION.md). Models, downloaded and
not included: [Qwen2.5-1.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF)
(Apache 2.0) and [bge-small-en-v1.5](https://huggingface.co/CompendiumLabs/bge-small-en-v1.5-gguf) (MIT).
