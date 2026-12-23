# FEATURE-010 — Labels from listing features, and a check for unread features: implementation note

**Plan:** [FEATURE-010](../FEATURE-010-feature-labels.md) · **Review:**
[REVIEW-FEATURE-010](../../reviews/REVIEW-FEATURE-010.md) · **Recorded:** 2026-11-16

Counts, and wordings of the public registry only; no value of real data appears in this note.

## Phases 1 to 4.2

Tasks 1.1–4.2 reached `main` through the final PR (merge commit `9be095f`).

## Task 4.3 — deployment and first run

- **Image:** the GitHub Actions build of `9be095f`. `terraform apply` added the alarm
  `unknown_feature_patterns` and a new task definition revision, and changed the consumer
  Lambda's reference to it; nothing else changed.
- **First run:** the task of 18:02 UTC on 2026-11-16 exited 0, wrote `feature_pattern`
  (snapshot `4109280117465858361`) and `listing_feature_label` (snapshot
  `8515601221412426894`), and printed `unknown feature patterns: 0`. It processed a landing
  commit without rows; no backfill.
- **Duration:** 29 s, the same run as for FEATURE-009 and FEATURE-013, against 30 s for a run
  without rows before these features. A run with rows was not measured: every landing commit
  since 2026-11-15 18:01 UTC holds no rows.
- **Alarm:** in the state OK after the run.

## Comparison with the rule in Athena

The normalisation and the registry were written independently in Athena SQL over Silver's
`listing_text` of the same run; the registry entered the queries as SHA-256 digests. Only counts
were returned.

| Count | Tables | Rule in Athena | Expected (plan, 2026-11-16) |
| --- | --- | --- | --- |
| Wordings | 100 | 100 | 100 |
| Unknown wordings | 0 | 0 | 0 |
| Label rows / text rows | 23,159 | 23,159 | — |
| Tenant-occupied | 1,157 | 1,157 | 1,157 |
| Bare ownership | 71 | 71 | 71 |
| Furnished | 4,488 | 4,488 | 4,488 |
| Kitchen only | 834 | 834 | 834 |
| Unfurnished | 391 | 391 | 391 |
| Null booleans | 0 | — | 0 |

Silver has held no new rows since the plan's counts, so the expected values did not move.

## For the acquisition side

Since FEATURE-018 a wording is named here by the first eight characters of its SHA-256; the full
digests, and the meaning of the `unread` ones, are in `src/silver/source_patterns.csv`.

Wordings whose meaning no `listing` column carries (target `unread`):

| Wording | Listings |
| --- | --- |
| `83643d30` | 1,926 |
| `b2c7da2b` | 1,364 |
| `f1261674` | 895 |
| `91be9987` | 562 |
| `6c37b396` | 508 |
| `68ca6ef7` | 281 |
| `2a9d2831` | 179 |
| `c408bf70` | 163 |
| `73e27ab4` | 47 |

Wordings whose target column is missing for some of their listings (21 wordings, 5,987
listings in all). In every case the column is missing for all of the wording's listings:

| Wording | Target | Listings, all with the target missing |
| --- | --- | --- |
| `34ab69e4` | `rooms` | 1,877 |
| `af1ee327` | `heating_type` | 1,624 |
| `a4dd76fa` | `floor` | 1,377 |
| `bfc958e4` | `rooms` | 654 |
| `38c1d328` | `floor` | 136 |
| `9959a3ae` | `floor` | 116 |
| `8ba7a983` | `bathrooms` | 106 |
| `d6f71334` | `floor` | 27 |
| `8f02f067` | `property_type` | 23 |
| `ba919baa` | `property_type` | 11 |
| `446fbcf4` | `floor` | 9 |
| `1ae9ea64` | `property_type` | 7 |
| `a3a9af42` | `floor` | 5 |
| `d65cf1cf` | `floor` | 4 |
| `c64e25b2` | `property_type` | 3 |
| `805977ec` | `property_type` | 2 |
| `d037684d` | `floor` | 2 |
| `7ce40846` | `floor` | 1 |
| `0e0970b4` | `property_type` | 1 |
| `8867ffb7` | `floor` | 1 |
| `63b538c7` | `floor` | 1 |

The acquisition side corrected one room, the ground floor and the heat pump as extraction
version 3; their rows fall once its replay has landed in Silver.
