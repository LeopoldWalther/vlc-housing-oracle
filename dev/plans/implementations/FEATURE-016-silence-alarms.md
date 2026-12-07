# FEATURE-016 — Silence alarms: implementation note

**Plan:** [FEATURE-016](../FEATURE-016-silence-alarms.md) · **Review:**
[REVIEW-FEATURE-016](../../reviews/REVIEW-FEATURE-016.md) · **Recorded:** 2026-12-07

Counts and versions only; no row, identifier, bucket, account name or amount appears in this
note.

## Deployment (task 4.2)

On 2026-12-01 the image of the merge commit `8d86b89` was set as `silver_image`, the budget's
amount and tag filters were set in the git-ignored variables file, and the stack was applied
with the owner's approval.

| Check | Result |
|---|---|
| Plan before the apply | 6 to add, 10 to change, 2 to destroy |
| Created | the queue-age alarm, the budget, two cost-allocation tag activations, and the two task definitions' new revisions |
| Replaced | the Silver and labeller task definitions (a new revision each; the plan's two destroys) |
| Apply | 6 added, 8 changed, 2 destroyed; the two policies listed as changed came out unchanged |
| First run line (2026-12-02, 05:31 UTC) | `outcome` `nothing_pending`, `mode` `incremental`, 0 pending, 0 processed, 2.0 s, 192 MiB, `silver-v1` |
| Run lines from 2026-12-02 to 2026-12-07 | 10: 4 `ok`, 6 `nothing_pending`; longest 78 s, peak 867 MiB |
| Logs Insights query of the runbook | returns the run lines; one query scanned 8 kB |
| Heartbeat, queue-age, dead-letter and unknown-pattern alarms | all OK on 2026-12-07 |

The first run's task left the cluster's list of stopped tasks before its tags were read, so the
tag criterion is shown by a later task: the first readable Silver task after FEATURE-025's
apply (2026-12-07) carries the task definition's tags, so the starters pass them on.

## Changes after the deployment

FEATURE-025 (applied 2026-12-06) replaced the stack's tags by the owner's tag convention and
handed the budget, its amount, its filter and both cost-allocation activations to the owner's
private repository for account-wide resources. That repository changed the budget's filter to
the convention's `Project` value, and keeps the old lower-case key in it until the end of
December so this month's costs stay in the budget. `infra/silver/budget.tf` now holds only the
`removed` blocks of that hand-over.
