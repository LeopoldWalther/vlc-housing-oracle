# FEATURE-015 — Run guards: implementation note

**Plan:** [FEATURE-015](../FEATURE-015-run-guards.md) · **Review:**
[REVIEW-FEATURE-015](../../reviews/REVIEW-FEATURE-015.md) · **Recorded:** 2026-11-25

Counts and versions only; no row, identifier, bucket or account name of real data appears in this
note.

## Dry run on real landing (task 4.2)

On 2026-11-25 landing v3 was copied from the lake to a directory outside the repository (1,855
objects, about 28 MB) and backfilled from the integration branch into a fresh local SQLite
catalog.

| Check | Result |
|---|---|
| Exit code of the local backfill | 0 |
| Runs processed, each with its four files checked against its commit's row counts and days | 371 |
| Unknown feature patterns | 0 |
| `transformation_version` in the real ingest log | `silver-v1` on all 371 rows |
| `redaction_version` of `listing_text`'s current snapshot | `r2` |
| The code's versions | `silver-v1`, `r2` |

No file was refused, so the stop rule did not apply. The deployed tables carry the code's
versions, so the first incremental run after the deployment passes the guard without a backfill.
The local copy and the local catalog were deleted afterwards.

## Deployment and first run (task 4.3)

On 2026-11-29 the image of the merge commit `6af2179` was set as `silver_image` and applied with
the owner's approval.

| Check | Result |
|---|---|
| Plan before the apply | 10 to add, 6 to change, 1 to replace |
| Apply | 10 added, 4 changed, 1 destroyed; a fresh plan afterwards showed no changes |
| Silver task definition | a new revision with the new image |
| First Silver run after the apply (2026-11-29, 08:56 UTC) | exit code 0, 1 run processed, 0 unknown feature patterns |
| Failure mail | none: the task-failed rule did not fire, and every Silver alarm is OK |

The plan held more than the expected revisions, consumer code and mail text: the labeller's
resources of FEATURE-012 task 4.1 had never been applied, so this apply created them (task
definition, three roles with their policies, the start rule and its target) with
`labeller_enabled = false`. That is step 1 of FEATURE-012 task 4.3; the start rule is
`DISABLED`, so no labeller ran and no model API credit was used. The Silver task now also passes
`--text-labels`, which writes `listing_text_label` with null labels while no answer is stored.
The two policies the plan listed as changed came out unchanged once their documents were read.

## Deviation from the technical plan

The refusal line names the cause by its real qualified name, for example
`[cause: _duckdb.InvalidInputException]`; the plan's example wrote `duckdb.IOException`.
