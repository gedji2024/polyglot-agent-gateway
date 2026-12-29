| Agent | Correct | 95% interval | Abstained correctly | Wrongly abstained | Hit@4 | MRR@4 | Errors | Median s | Max s | First token s |
|---|---|---|---|---|---|---|---|---|---|---|
| direct | 1/24 | 1% to 20% | 1/6 | 10 | 0/24 | 0.0 | 1 | 0.7 | 2.7 | 0.5 |
| plain-rag | 19/24 | 60% to 91% | 6/6 | 3 | 24/24 | 0.885 | 0 | 7.5 | 9.2 | 7.1 |
| llamaindex-rag | 19/24 | 60% to 91% | 6/6 | 3 | 24/24 | 0.885 | 0 | 7.6 | 9.2 | 7.1 |
| haystack-rag | 18/24 | 55% to 88% | 6/6 | 4 | 23/24 | 0.875 | 0 | 7.6 | 9.1 | 7.2 |
| semantic-kernel | 14/24 | 39% to 76% | 1/6 | 6 | 22/24 | 0.847 | 0 | 10.9 | 14.7 | 10.0 |
| agent-framework | 16/24 | 47% to 82% | 2/6 | 4 | 23/24 | 0.858 | 1 | 12.1 | 21.7 | 11.3 |
| a2a-pair | 18/24 | 55% to 88% | 1/6 | 4 | 24/24 | 0.885 | 1 | 9.5 | 13.8 | 8.8 |

Primary comparison: {"pair": ["llamaindex-rag", "haystack-rag"], "only_first_correct": ["H12"], "only_second_correct": [], "mcnemar_p": 1.0}
