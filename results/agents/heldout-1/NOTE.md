# Notes on this run

**Three timeouts on the last question (H30).** `direct`, `agent-framework` and
`a2a-pair` reached the 120 s limit. The cause is the test setup and not the agents:
llama.cpp keeps old prompts in a second cache in RAM (`--cache-ram`, 8 GB by default),
which `--no-cache-prompt` does not switch off. It filled the memory of the machine and
the model slowed down to less than one token per second. `scripts/up.sh` now disables
that cache.

The scores keep these three errors, as the protocol says. The three calls were then
asked again after the correction, see `../heldout-1-timeouts-retried`: `a2a-pair`
abstained correctly, `direct` and `agent-framework` did not. With them, "abstained
correctly" would be 2/6 for `a2a-pair` and unchanged for the two others. H30 is not an
answerable question, so "correct" and the primary comparison are not affected.

**One question separates LlamaIndex and Haystack (H12).** Their fourth passage differs.
The two candidates are nearly tied: 0.6950 and 0.6948. Each framework embeds the chunks
in its own batches, and the same chunk does not get exactly the same vector (cosine of
at least 0.99993). This is numerical noise and not a difference in quality.

**Rules against wording.** `agent-framework` and `semantic-kernel` sometimes write "not
explicitly stated in the provided passages" instead of `NOT IN CORPUS`. The rule fixed in
advance counts that as a failure to abstain (H25 for both, H30 for `semantic-kernel`).
