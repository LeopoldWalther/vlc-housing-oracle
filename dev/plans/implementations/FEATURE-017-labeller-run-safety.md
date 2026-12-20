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

## New key and the unknown batch (task 4.5)

The API key was replaced on 2026-12-15 by one of the Console organization that holds the plan's
API credit, so the third batch, submitted with the old key, was unknown to the new one. Task 4.4
closes such a batch; its image was applied on 2026-12-18 (see FEATURE-016's note, task 4.5).
Two labeller runs by hand with `--max-texts 1`, each after checking that no labeller ran:

| Run | Exit code | Collected | Submitted | Parts | Records |
|---|---|---|---|---|---|
| 4 (2026-12-19, 05:17 UTC) | 0 | batch 3: unknown to the new key, closed with a part without a row; 0 tokens | 1 text | 3 | 4 |
| 5 (19:57 UTC) | 0 | batch 4: 1 labelled, 0 invalid, 0 errored, 0 expired; 1,457 input and 20 output tokens | 1 text | 4 | 5 |

- The new key submits and collects: the whole path runs on the new organization's credit.
- Batch 3's one text was pending again and is paid twice, a fraction of a cent.
- The fifth batch, one text, was open when this note was recorded. 18,399 texts remain pending;
  the labeller stays off until `labeller_enabled` is set.
