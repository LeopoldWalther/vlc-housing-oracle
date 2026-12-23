# Review — FEATURE-018: Feature wordings by digest

**Reviewer:** `reviewer` · **Date:** 2026-12-23 · **Plan:** [FEATURE-018](../plans/FEATURE-018-feature-wording-digests.md)
**Verdict:** ✅ Approved

## Summary

The registry can move to digests without changing a row of Silver, because both rules already join
on the digest. The leak guard as planned would have missed most wordings without a sign of it (M1)
and would have needed DuckDB to start (M2). Both have one clear correction inside the plan's scope;
the technical plan carries them. This review quotes no wording and names them by digest prefix.

## Evidence checked

- **Plan and dependencies:** the plan needs nothing; FEATURE-022 waits for it. Read on `main` at
  `f8a0f6a`.
- **Code, tests, data, and configuration:** `src/silver/feature_patterns.py`, the three SQL files
  that use a wording, `dev/tools/check_leaks.py`, the four test modules, `src/synthetic/landing.py`,
  `Dockerfile`, `.github/workflows/ci.yml`, the alarm in `infra/silver/alerts.tf`, the runbook.
- **Evidence reviewed:** a throwaway scan over the 218 tracked files, decoded as UTF-8, with every
  window of one to ten words: 1.6 million windows in 6.7 s on a laptop. Of the 99 clear wordings, 15
  have one word, 35 two and 49 three or more; 33 of those 49 hold a non-ASCII character and one has
  eleven words. The scan reported no wording of three or more words outside the files of M3.
- **The pin of task 1.1:** computed from today's registry, 100 rows; the value is in the technical
  plan.
- **Unverified assumptions:** that multi-word wordings identify the source. It is left unsearched on
  purpose, as the plan says; if wrong, the tree is merely tidier.

## Gate result

| Gate | Result | Evidence / required action |
| --- | --- | --- |
| Outcome and scope are measurable and bounded | Pass | With the objective worded as in M4 |
| Repository and dependency assumptions match reality | Pass | Corrected by M1, M2 and M3 |
| Supporting evidence is reproducible and sufficient | Pass | The scan replaces the plan's unmeasured run-time assumption |
| Design is the simplest adequate option | Pass | One data file read by two readers |
| TDD slices and validation commands are executable | Pass | Task 2.3 folded into 2.2 (L1) |
| Data integrity, data sourcing, privacy, and security are addressed | Pass | The pin proves that no digest changes its target |
| Operations, recovery, migration, and cost are addressed | Pass | Deployment becomes a task (M5); $0 a month |

## Strengths

- The characterisation pin comes before the move, so the conversion is proven and not read by eye.
- The clear wordings stay readable in the private `feature_pattern` table; no private side file.

## Findings

### 🟡 M1 — The guard decodes files as latin-1, so most wordings would never match

- **Problem:** the phrase pass would run on text decoded as latin-1. A non-ASCII character then
  becomes two, and the window's digest differs from the registry's, which is taken over UTF-8.
- **Evidence:** `main` in `dev/tools/check_leaks.py` decodes `latin-1`; 33 of the 49 wordings the
  pass is meant to find hold a non-ASCII character. The plan's RED phrase would not show it.
- **Impact:** a green guard that finds a third of what it promises.
- **Recommendation:** the phrase pass reads the file as UTF-8 and skips a file that is not UTF-8;
  the token pass keeps latin-1. The RED phrase holds a non-ASCII character and goes through `main`.
- **Disposition required:** fixed in the technical plan, task 2.2.

### 🟡 M2 — The guard cannot import the registry module

- **Problem:** the plan feeds the guard with a dictionary of `src/silver/feature_patterns.py`. That
  module imports DuckDB and PyArrow, and the command runs with `dev/tools` on its path, not `src`.
- **Evidence:** the guard runs today on a Python without DuckDB; importing the module there ends in
  `ModuleNotFoundError`.
- **Impact:** the guard would fail to start before a commit outside the virtual environment.
- **Recommendation:** the 100 source rows live in `src/silver/source_patterns.csv`
  (`pattern_sha256,target,label_value,meaning`), read by the registry and, with the standard
  library only, by the guard. `meaning` is an English gloss, filled only for `unread`. The image
  copies `src/` whole, so the file ships. `label_value` replaces a digest-keyed furnishing map.
- **Disposition required:** fixed in the technical plan, tasks 1.3 and 2.2.

### 🟡 M3 — One file with a wording is missing from the plan's list

- **Evidence:** the comment of `src/silver/sql/feature_wording.sql` holds one wording of three words
  as its example. The wording also stands in the runbook, the generator and tests.
- **Impact:** task 2.2 would end red on a file its task may not change.
- **Recommendation:** task 2.1 gives the comment an invented example; the macro is not touched.
- **Disposition required:** fixed in the technical plan.

### 🟡 M4 — The objective says every wording; the guard covers three words and more

- **Problem:** 50 wordings have one or two words. Ordinary words cannot be banned from the tree, yet
  the FEATURE-010 technical plan holds all 99 wordings as one list with their targets.
- **Impact:** with only the longer ones replaced, that list would still show half the registry.
- **Recommendation:** in the two FEATURE-010 records every registry wording is replaced, whatever its
  length. Elsewhere one- and two-word phrases are ordinary Spanish and may stay in a test. The
  success criterion on tests reads "of three or more words"; the generator's feature strings hold
  none at all.
- **Disposition required:** fixed in the technical plan, tasks 1.2 and 2.1.

### 🟡 M5 — No task deploys the image that the last criterion measures

- **Evidence:** the plan names the first AWS run after deployment as a criterion and has no task for
  it.
- **Recommendation:** an operator task 3.1: deploy with approval, compare `UnknownFeaturePatterns`
  with the run before. It waits until the weekly walk that FEATURE-016 task 4.4 measures has ended,
  so that one image covers the whole measurement.
- **Disposition required:** fixed in the technical plan.

### 🟢 L1 — Smaller corrections

- **Window length:** one wording has eleven words (`68ca6ef7`). Windows run from three to twelve.
- **Task 2.3** tests what 2.2 builds; it becomes a criterion of 2.2.
- **Invented wordings are in the production registry.** A test asserts that they are disjoint from
  the source digests. A real feature equal to one would not count as unknown, so the invented ones
  are phrases no portal would print.
- **Two normalisations.** The guard repeats `feature_wording` in Python; a test compares both over
  numbers with separators, case, outer spaces and non-ASCII text.

## Alternatives considered

- **Digests in a Python module without third-party imports** — keeps dictionaries. Trade-off: the
  guard must add the repository root to its path and execute product code. Verdict: the data file.
- **No phrase check** — two hours less. Trade-off: the next wording added in clear, the habit the
  runbook teaches today, is seen by nobody. Verdict: keep the check.

## Risks

| Risk | Likelihood | Impact | Mitigation | Owner / signal |
| --- | --- | --- | --- | --- |
| A digest loses its target in the move | Low | Med | The pin of 1.1 | Implementer / the pin's test |
| The guard fires on ordinary Spanish of three words | Low | Low | The finding names the line; rephrase it | Author / CI |
| The pull request's own diff shows the removed wordings | Certain | Low | Same exposure as the existing history; part of the owner's question below | Owner |

## Effort check

- **Plan estimate:** S (~6h)
- **Reviewer estimate:** S (~6h) — confidence High
- **Why it differs / hidden complexity:** the data file and the encoding add little; 2.3 is folded.

## Reuse & conflicts

- **Reuse:** `registry_rows` and `register_feature_registry` keep their names and output shape.
- **Conflict / coordinate with:** FEATURE-022 moves the module afterwards; FEATURE-016 task 4.4 for
  the time of the deployment.

## Technical-plan readiness

- **Artifact:** `dev/plans/technical/FEATURE-018-technical-plan.yaml`
- **Tasks:** 6; one chain, critical path verified yes
- **TDD contract:** RED failures and commands verified yes
- **File boundaries:** create and modify paths contained in allowed files; overlaps absent yes
- **Git workflow:** base, integration, task ancestry, and publish policy unambiguous yes
- **Required checks:** `python-lint-and-test`, `workflow-consistency`

## Approval criteria

- **Blockers (must fix):** none
- **Required dispositions:** M1 to M5, all fixed in the technical plan
- **Optional:** L1, taken over
- **Accepted residual risk:** a digest of a short phrase can be guessed; the aim is that a search
  does not find it
- **Technical plan:** emitted

The question of the git history stays with the owner and blocks nothing; it is answered after this
feature is merged.

## Next step

Run `/implementer FEATURE-018`.
