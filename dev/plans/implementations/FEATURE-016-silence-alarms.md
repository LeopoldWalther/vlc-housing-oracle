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

## Silence drill (task 4.3, not passed)

The consumer's event source mapping was disabled on 2026-12-08 at 19:59 UTC, after a week's
walk, and enabled again by the drill's 72-hour bound on 2026-12-11 at 20:01 UTC.

| Check | Result |
|---|---|
| Queue-age alarm | ALARM on 2026-12-09 at 11:33 UTC, 15.6 h after the mapping was disabled; the data point that crossed the threshold was 21,639 s against 21,600 s |
| Heartbeat alarm (`pending-runs`) | stayed OK for the whole drill; its last state change dates from 2026-10-22 |
| `PendingRuns` data points | the last on 2026-12-08 at 05:00 UTC; none from 2026-12-09 to the end of the drill |
| Catch-up after the mapping was enabled | one Silver task, 28 s, exit code 0; the queue and the dead-letter queue empty |
| Alarms on 2026-12-13 | all OK; the queue-age alarm cleared after the catch-up |

The heartbeat alarm has `treat_missing_data` `breaching`, a one-day period and two of two
evaluation periods, yet two complete days without a data point did not raise it, and its state
reason still names missing data treated as not breaching. The first criterion of task 4.3 is not
met, so the task stays open: why CloudWatch did not evaluate the missing days as breaching is a
finding of its own, to be explained and fixed before the drill is repeated.

## Heartbeat fix deployed (task 4.5)

Applied with the owner's approval on 2026-12-18, together with the image of FEATURE-017 task 4.4,
so the plan held more than the alarm.

| Check | Result |
|---|---|
| Plan | 2 to add, 3 to change, 2 to destroy: `pending_runs` updated in place; a new revision of each task definition for the new image; the consumer and its policy taking the new revisions |
| Apply | 2 added, 2 changed, 2 destroyed; the consumer's policy came out unchanged |
| Plan after the apply | no changes |
| The alarm's queries | `filled = FILL(m, 1)` returns the data; `m` is `PendingRuns`, `Minimum`, one day |
| After the run of 2026-12-19 | `PendingRuns` 0; the alarm `OK` |

The repeated drill (task 4.3) began on 2026-12-19 at 19:57 UTC.

## Silence drill repeated (task 4.3, passed)

The event source mapping was disabled on 2026-12-19 at 19:57 UTC, after the labeller's run of
that evening, and enabled again on 2026-12-21 at 09:11 UTC, after both alarms had fired: 61.2 h,
inside the 72-hour bound. The checks ran from the operator's machine, which slept for part of the
drill, so the enabling followed the second alarm by three hours instead of minutes.

| Check | Result |
|---|---|
| First message held | sent on 2026-12-20 at about 02:34 UTC (its age 662 s at 02:45 UTC), not at 05:30 as the task assumed |
| Queue-age alarm | ALARM on 2026-12-20 at 08:50 UTC, 6 h 16 min after that message: the six-hour threshold plus the five-minute period; its mail arrived |
| Heartbeat alarm (`pending-runs`) | ALARM on 2026-12-21 at 06:11 UTC, 34.2 h after the disable, once two daily periods were filled with 1; its mail arrived |
| Catch-up after the mapping was enabled | one Silver task from 09:11 UTC: 3 pending runs processed, 83.9 s, run line `outcome` `ok`; exit code 0, since the consumer raises on any other code and the queue drained without redelivery |
| Alarms after the catch-up | queue-age OK at 09:20 UTC, heartbeat OK at 10:11 UTC, dead-letter OK throughout |

Both acceptance criteria of task 4.3 are met. The queue-age window is measured from the first
held message, whenever the collection run sends it, not from a fixed 05:30.
