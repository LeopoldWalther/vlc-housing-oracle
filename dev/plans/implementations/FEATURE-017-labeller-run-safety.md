# FEATURE-017 — Labeller run safety: implementation note

**Plan:** [FEATURE-017](../FEATURE-017-labeller-run-safety.md) · **Review:**
[REVIEW-FEATURE-017](../../reviews/REVIEW-FEATURE-017.md) · **Recorded:** 2026-12-14

Counts and versions only; no text, hash, identifier, bucket or account name appears in this note.

## Deployment (task 4.2)

On 2026-12-13, after the FEATURE-016 silence drill had ended, the stack was applied from `main`
at the merge commit `2bde13c` with the owner's approval, in two steps: the first apply was made
before `silver_image` had been moved, and the second moved it.

| Check | Result |
|---|---|
| Objects under the answers' and records' prefixes before the first run | 0 and 0 |
| First plan and apply | 0 added, 5 changed, 4 destroyed: the labeller rule, its target, the starter role and its policy destroyed; the consumer (code and environment), its policy, the labeller task policy, the failed-task mail and the dead-letter alarm's description changed |
| Second plan, `silver_image` set to the image of `2bde13c` | 2 to add, 2 to change, 2 to destroy: a new revision of each task definition, the consumer and its policy taking the new revisions |
| Second apply | 2 added, 1 changed, 2 destroyed; the consumer's policy came out unchanged |
| Plan after both applies | no changes |
| `labeller_enabled` | still false, so the consumer's labeller variables are empty and it starts no labeller |
| Alarms after the applies | all four OK |

## First batch of one text (task 4.3)

The labeller task was started by hand three times with `--max-texts 1`, each after checking that
no labeller ran. Every run submits one more pending text, so the third run also collected a
second batch.

| Run | Exit code | Collected | Submitted | Parts | Records |
|---|---|---|---|---|---|
| 1 (2026-12-13, 04:05 UTC) | 0 | none | 1 text | 0 | 1 |
| 2 (05:07 UTC) | 0 | batch 1: 1 labelled, 0 invalid, 0 errored, 0 expired | 1 text | 1 | 2 |
| 3 (05:09 UTC) | 0 | batch 2: 1 labelled, 0 invalid, 0 errored, 0 expired | 1 text | 2 | 3 |

- The first record exists, so the role admits a `PutObject` carrying `If-None-Match: *`; the
  fallback of removing the condition was not needed.
- No part or record was written twice: every batch has one record and at most one part, and no
  run exited 1.
- The plan expected the third run to write nothing. It wrote the part of the second batch,
  because each run submits one more text; it wrote nothing for the first batch again.
- Tokens across both collected batches: 3,667 input and 358 output, a fraction of a cent.
- The third batch, one text, was open when this note was recorded; the next labeller run
  collects it. 18,184 texts remain pending.
