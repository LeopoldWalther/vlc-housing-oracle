# FEATURE-018 — Feature wordings by digest: implementation notes

**Plan:** [FEATURE-018](../FEATURE-018-feature-wording-digests.md) ·
**Technical plan:** [YAML](../technical/FEATURE-018-technical-plan.yaml)

## Registry (tasks 1.1 to 1.3)

- The pin over the 100 source rows was the same before and after the move to
  `src/silver/source_patterns.csv`: no digest changed its target or label value.
- The registry also holds 13 invented wordings, `SYNTHETIC_PATTERNS`; none is a source wording.

## Tree and leak guard (tasks 2.1 and 2.2)

| Check | Result |
|---|---|
| Source wordings of three or more words in tracked files | 0 |
| Shorter ones that stay | ordinary Spanish in tests and one review, one and two words |
| The guard over `feature_patterns.py` and the runbook as they were on `main` before | 54 lines reported: the 49 wordings of three or more words, the three furnishing ones a second time, two lines of the runbook |
| Run time of the guard over the whole tree, laptop | 1.7 s |

## Deployment (task 3.1)

Open: after the weekly walk that FEATURE-016 task 4.4 measures has ended.
