# Gemini

| Piece | Status |
|---|---|
| `eval/gemini_eval.py`, REST API | EXECUTED on 29 December 2026 with a free express-mode account, prompts and settings unchanged |
| `GeminiProvider`, official SDK, used by the `gemini-rag` agent | **NOT EXECUTED AGAINST GOOGLE CLOUD**: tested only with local fake servers, whose replies were written by hand from the public API reference |

`gemini-3.1-flash-lite` answered the 30 held-out questions. `gemini-3.5-flash` answered
20 and was then refused by the quota (HTTP 429), so it has no score. The raw replies are
in `results/agents/heldout-1-gemini-*`.

There are two pieces:

- `GeminiProvider` in `workers/src/agw_workers/providers.py`: the adapter used by the
  `gemini-rag` agent behind the gateway, with Google's official SDK.
- `eval/gemini_eval.py`: a small evaluation over the REST API, with the Python standard
  library only. It sends the same questions, passages and prompt as `plain-rag`.

## Running the evaluation

```bash
python3 eval/gemini_eval.py --dry-run   # fake server, no network, no key
python3 eval/gemini_eval.py             # behind a proxy that adds the key
GEMINI_API_KEY=... python3 eval/gemini_eval.py --auth key
```

It asks `gemini-3.5-flash` then `gemini-3.1-flash-lite` the 30 held-out questions, at
most 8 requests per minute and 30 requests per execution, retries included. Run the
same command again until both are complete. The key is
never printed or saved. Raw replies, metrics and scores go to
`results/agents/heldout-1-<model>/`.

`HTTPS_PROXY` is respected when the address of the proxy itself starts with `http://`.
Python's `urllib` cannot reach a proxy over TLS (`https://...`): the first real run timed
out for that reason, and the script now says so at once. In that case, run a small local
relay that forwards to the API through the proxy (curl supports it) and pass its address:
`--base-url http://127.0.0.1:PORT`.

How to read the results: the questions, passages, wording, temperature and output limit
are those of `plain-rag`, so the answers are comparable. Latency is not: another network,
another machine, no gateway and no streaming. Thinking tokens count against the 120-token
limit, so the level is `MINIMAL`; check `finish_reason` for answers cut short.

## A key without billing

[Express mode](https://docs.cloud.google.com/gemini/platform/models/start/express-mode)
gives an API key without billing information. It is a preview, for eligible new Google
Cloud users with an @gmail.com account, for up to 90 days. If the console asks for a
payment method, stop. Do not enable billing: that upgrade cannot be undone. These facts
were read in December 2026.

## Running the agent behind the gateway

```bash
read -rs GEMINI_EXPRESS_API_KEY && export GEMINI_EXPRESS_API_KEY
workers/.venv/bin/python -m agw_workers.server --agent gemini-rag --port 7108
```

Then add `gemini-rag=127.0.0.1:7108` to `AGW_AGENTS`. `GEMINI_MODEL` changes the model.
[Thinking levels](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/thinking)
differ between models: `gemini-3.1-pro-preview` does not accept `MINIMAL`.
