# Notes on the two Gemini runs

Run on 29 December 2026 (Toronto time) in the free express mode of Google Cloud, with
the prompts and settings of the repository. The free quota (HTTP 429) spread the calls
of `gemini-3.5-flash` over several executions.

- **Same score, different answers.** Both models have 22/24 on the same questions and both
  abstain wrongly on H06 and H24. The replies are separate: no response id in common, and
  21 answers of 30 differ in wording. Of the 9 identical ones, 8 are `NOT IN CORPUS`.
- **Latency** is that of the successful attempt. Waiting after a 429 is not included.

| Model | Median | Maximum | Saved answers that needed a retry |
|---|---|---|---|
| `gemini-3.1-flash-lite` | 1.0 s | 3.6 s | 15 of 30 |
| `gemini-3.5-flash` | 1.2 s | 31.5 s | 12 of 30 |

- The 31.5 s call (H01) succeeded at the first attempt of its execution, so a retry does
  not explain it, and the data do not show the cause. The next slowest took 9.0 s.
- Questions with a retry were not slower: median 1.15 s with, 1.23 s without, for
  `gemini-3.5-flash`. The 429s lengthened the whole run, not the measured calls.
- Attempts of executions that gave up on a question are not in `rows.jsonl`, so the total
  number of 429s is not known.
- The calls went through a local relay, which is part of these times.
