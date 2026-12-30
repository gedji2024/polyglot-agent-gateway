# Design notes

## One proto file, three languages

`proto/agentgw/v1/agentgw.proto` is the only contract between the Go gateway, the
Python workers and the Rust load client. `Answer` and `Ask` are server streams, so
text appears as it is written, and a client that goes away cancels the work: the
cancellation travels from the client to the gateway, to the worker and to the
model server.

## The gateway

- **Bounded work.** Each agent has its own number of slots and its own bounded
  waiting line. A slow agent fills its own line and no other. A call that finds
  the line full is refused at once with `RESOURCE_EXHAUSTED`.
- **Deadlines.** The client's deadline applies, capped by `AGW_MAX_CALL_TIME`.
- **What is recorded.** Every call that was admitted, including those that failed
  or that the client abandoned. Refused calls are counted (`/debug/vars`) and not
  stored: writing to the database for each refusal would add work exactly when
  there is too much of it.
- **Choosing an agent.** With no agent named, the least loaded available one is
  chosen. Another one is tried only when the first is unreachable or full, and
  only before any content has reached the client.
- **Compare.** One failing agent is a result among others. The run has one
  `errgroup`, and one mutex because a gRPC stream allows one sender at a time.

## Two APIs

gRPC is for asking (streaming, deadlines); GraphQL is for reading what was
recorded (nested data, chosen fields). GraphQL has per-request batching to avoid
one query per call, keyset pagination, and a complexity limit.

## One database, one owner

Rails owns every migration. The Go tests load `review/db/structure.sql`, so a
schema change that breaks the gateway breaks its tests. In Rails, the tables the
gateway writes are read-only models; only verdicts can be written.

## The agents

| Agent | What it is |
|---|---|
| `direct` | the model alone, to see what it already knows |
| `plain-rag` | retrieval and prompt without a framework, a control |
| `llamaindex-rag`, `haystack-rag` | the same task in each framework |
| `semantic-kernel`, `agent-framework` | the model is given a search tool and decides whether to use it |
| `a2a-pair` | a writer that asks a separate librarian agent over the A2A protocol |
| `gemini-rag` | `plain-rag` with Gemini through the SDK; this agent was never executed against Google Cloud |

### Tool calling with a very small model

At first the two tool-calling agents never searched: 0 of 6 development questions,
with two different system prompts and in both frameworks. The model answered from
memory. `tool_choice: "required"` did not help either, because llama.cpp lets the
model write free text before the call and the 1.5B model never got to the call.
What worked, tried on the development questions only:

1. a user turn that asks for the action: "Search the gRPC documentation for the
   answer to this question: ...";
2. a short system prompt. With the answering rules in it, above all "reply NOT IN
   CORPUS if ...", the model searched for 5 of 12 questions; without them, 12 of 12;
3. the answering rules placed after the passages, in the result of the tool.

The tool is still optional: the model can answer without it, and `notes` in each
recorded call says how many searches it made.

## Why Rust for the load client, and not Elixir

A load generator must start calls on time and measure without adding pauses of its
own. Rust has no garbage collector, and `tonic` reads the same proto file. Elixir's
strength, supervising many long-lived processes, is not what this tool needs.

The client has a closed-loop mode, which finds the maximum throughput, and an
open-loop mode, which shows overload. In open loop, latency runs from the moment a
call was due, so waiting caused by an earlier stall is counted.

## Mistakes the tests found

- `Compare` kept working until its timeout after the client had left.
- `where.missing(:verdicts)` in Rails listed runs wrongly and more than once.
- The content security policy blocked the page's own JavaScript.
- Connection errors from the Gemini SDK escaped the adapter's error classes.
- The A2A client's default timeout of 5 seconds was shorter than one answer.
- The held-out run exposed one mistake that no test covered: the model server
  kept old prompts in RAM until the machine slowed down (`results/agents/heldout-1/NOTE.md`).
- With their default tokenizers, both frameworks produced chunks longer than the
  embedding model can read.
