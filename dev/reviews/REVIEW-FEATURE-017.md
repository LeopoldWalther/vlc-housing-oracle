# Review — FEATURE-017: Labeller run safety: a served version, one run at a time, stable answers

**Reviewer:** `reviewer` · **Date:** 2026-12-09 · **Plan:** [FEATURE-017](../plans/FEATURE-017-labeller-run-safety.md)
**Verdict:** ✅ Approved

## Summary

All six weaknesses the plan names are still true in the code. The design closes each one with
the smallest local change, and the one unverified assumption about AWS is now settled. FEATURE-015
and FEATURE-016 merged after the plan was written and moved several of the cited lines. FEATURE-016
also made the consumer and the labeller's starter pass the definition's tags. Four bounded
corrections (M1 to M4) follow from that and are carried into the technical plan. The owner
answered the plan's open questions at review, each with the plan's recommendation.

## Evidence checked

- **Plan and dependencies:**
    - `dev/plans/FEATURE-017-labeller-run-safety.md` (2026-11-22).
    - FEATURE-012 phases 1 to 4.2 merged; its task 4.3 is open, and `labeller_enabled` is false
        in the deployed configuration, so no labeller has run in AWS.
    - FEATURE-015 (run guards, Silver's half of the redaction guard) and FEATURE-016 (task tags,
        alarms) are deployed.
- **Code, tests, data, and configuration:**
    - `src/enrichment/prompt.py:9`: `LABEL_VERSION = "tl3"`, imported by
        `src/silver/rebuild.py:30` and set as the join variable at `rebuild.py:774`. The plan
        cites `:708`.
    - `src/silver/sql/listing_text_label.sql:9`: the newest answer wins
        (`ORDER BY labeled_at DESC`).
    - `src/enrichment/text_labels.py`:
        - `_answer_part` (`:135-153`) keeps only succeeded requests with a label; `_counts`
            counts the invalid ones.
        - `collect_batches` (`:176-207`) writes one part per ended batch.
        - `submit_pending` (`:210-240`) writes the record after `batches.submit`.
        - `stored_answers` (`:280-291`) reads every part under the location, of every version.
        - `_writer` (`:317-327`) checks existence, then writes through `pyarrow.fs`.
        - The command (`:400-440`) reads no `redaction_version`.
    - `src/silver/rebuild.py:49-50`: `TRANSFORMATION_VERSION` and `REDACTION_VERSION` live in
        `rebuild.py`, which imports `stored_answers` (`:31`). A labeller import of the redaction
        version would close an import cycle, so the move to `src/silver/versions.py` is needed.
    - `src/enrichment/prompt.py:16-27`: both labels are required by the tool schema. A row with
        both labels null therefore means "answered, not valid" without ambiguity.
    - `src/silver/consumer.py`:
        - One message group, so invocations never overlap (`:3-5`).
        - `_running_task` lists by family with `desiredStatus="RUNNING"`, which includes tasks
            still being provisioned.
        - `_start_task` passes `propagateTags="TASK_DEFINITION"` (FEATURE-016).
        - Exit 3 returns; any other non-zero exit raises.
    - `infra/silver/labels.tf`:
        - `:60-64`: the labeller's `PutObject` is unconditional.
        - `:148-164`: the start rule.
        - `:181-226`: the starter role, with `ecs:TagResource` limited to `RunTask`.
        - `:228-250`: the target, with `propagate_tags` and the same network as Silver.
    - `infra/silver/queue.tf`:
        - `:85-130`: the consumer may `RunTask` the Silver family only, and `PassRole` Silver's
            two roles only.
        - Its `TagResource` statement already covers every task on the cluster.
    - Tests:
        - `tests/test_infra_silver.py` (FEATURE-016) holds the `block()` and `setting()` helpers.
        - `TestTaskTags` there pins the labeller starter's `TagResource` right, which this
            feature removes.
        - `TestTexts` pins that the dead-letter alarm names "three" causes.
    - `infra/silver/alerts.tf:106`: the dead-letter description names three causes; none is a
        failed labeller start.
    - Coordination: FEATURE-019 (planned) reads "the labeller's target", which this feature
        removes.
- **Evidence reviewed:**
    - The pinned `boto3` 1.43.114 models `IfNoneMatch` on `PutObject` (checked in the installed
        service model).
    - AWS's service authorization reference for S3 (`servicereference.us-east-1.amazonaws.com`,
        read 2026-12-09) lists `s3:if-none-match` and `s3:if-match` as condition keys of
        `PutObject`. When the header is absent, the key is absent, so a `StringEquals` condition
        on `"*"` does not match and the write is denied. What this does not prove: the behaviour
        of one real request, which task 4.3's first record shows.
- **Unverified assumptions:**
    - The answer store holds no duplicate. This is plausible: no labeller has run in AWS. Task 4.2
        counts the objects before the apply.

## Gate result

| Gate | Result | Evidence / required action |
| --- | --- | --- |
| Outcome and scope are measurable and bounded | Pass | Six success criteria, each observable in a test or in 4.2/4.3 |
| Repository and dependency assumptions match reality | Pass with corrections | M1: stale line references; FEATURE-015/016 changes folded in |
| Supporting evidence is reproducible and sufficient | Pass | Condition key and `IfNoneMatch` verified above |
| Design is the simplest adequate option | Pass | List-then-start in a non-overlapping consumer; no lease, no second queue |
| TDD slices and validation commands are executable | Pass with corrections | M3: infrastructure tests join `test_infra_silver.py` |
| Data integrity, data sourcing, privacy, and security are addressed | Pass | Write-once enforced twice; superseded redaction never sent |
| Operations, recovery, migration, and cost are addressed | Pass with corrections | M2 keeps the cost tags; M4 names the new dead-letter cause |

## Strengths

- **Serving is separated from writing.** A new label version can no longer empty the table, and
    the switch happens at an observable signal (`pending: 0`, `batches open: 0`).
- **Write-once is enforced twice.** The code sends a conditional write, and the role refuses any
    other kind.
- **No migration is needed.** The argument for no new `transformation_version` holds: the table is
    rebuilt whole, and the old and new rules differ only for duplicates and invalid answers, which
    the store does not hold.

## Findings

### 🟡 M1 — Cited lines moved after FEATURE-015 and FEATURE-016

- **Problem:** the plan cites lines as of 2026-11-22. Since then FEATURE-015 and FEATURE-016 have
    changed `rebuild.py`, `consumer.py`, `labels.tf` and `alerts.tf`.
- **Evidence:** `rebuild.py:774` (cited as `:708`) and `:307` (cited as `:247`). The consumer now
    has exit code 3 and `propagateTags`. `labels.tf` has `propagate_tags` and a `TagResource`
    statement.
- **Impact:** an implementer working from the old lines would edit by guesswork.
- **Recommendation:** the technical plan names functions and resources, not line numbers.
- **Disposition required:** fixed in the technical plan.

### 🟡 M2 — The consumer's labeller start must carry the definition's tags

- **Problem:** task 3.1 starts the labeller from the consumer but does not say that the start
    must pass the tags. Task 3.2 removes the starter role, whose `TagResource` right `TestTaskTags`
    pins.
- **Evidence:**
    - `consumer.py`: `_start_task` passes `propagateTags`.
    - `labels.tf`: the target sets `propagate_tags`.
    - `tests/test_infra_silver.py`, `TestTaskTags`.
    - FEATURE-016 and FEATURE-025: the budget sees Fargate only through the running task's tags.
- **Impact:** labeller tasks would run untagged, and their cost would fall out of the
    tag-filtered budget.
- **Recommendation:**
    - The labeller's `run_task` passes `propagateTags="TASK_DEFINITION"` and
        `startedBy="silver-queue-consumer"`.
    - `test_the_labeller_starter_may_tag_the_tasks_it_starts` is removed with the role.
    - The consumer's existing `TagResource` statement covers labeller tasks, since they run on
        the same cluster; a test pins that.
- **Disposition required:** fixed in tasks 3.1 and 3.2.

### 🟡 M3 — Infrastructure tests belong in `tests/test_infra_silver.py`

- **Problem:** task 3.2 creates `tests/test_infra_labeller.py`, modelled on
    `test_tooling_pins.py`.
- **Evidence:** `tests/test_infra_silver.py` has existed since FEATURE-016, with the `block()` and
    `setting()` helpers and the labeller's tag tests.
- **Impact:** a second module with its own text helpers.
- **Recommendation:** add the tests as classes in `tests/test_infra_silver.py`.
- **Disposition required:** fixed in task 3.2.

### 🟡 M4 — A failed labeller start becomes a fourth dead-letter cause

- **Problem:** if the labeller start fails, the consumer raises after Silver succeeded. If that
    keeps happening, the batch is dead-lettered, and the alarm's text names only Silver's causes.
- **Evidence:** `alerts.tf:106`; `TestTexts.test_the_dead_letter_alarm_names_its_three_causes`.
- **Impact:** the alarm mail would send the operator to the Silver task log, which shows success.
- **Recommendation:** the description adds that the labeller could not be started, and to read
    the consumer's log. The test keeps its three assertions and adds one for "labeller". The
    labeller failure mail's exit-1 causes add the redaction refusal (task 1.3).
- **Disposition required:** fixed in task 3.2.

### 🟢 L1 — A failed start re-runs Silver once

- **Observation:** the redelivered batch starts a new Silver run before it retries the labeller.
    That run finds nothing pending (2 s, exit 0, as in FEATURE-016's run lines).
- **Suggestion:** accept it; it is cheaper than a second code path.

### 🟢 L2 — FEATURE-019 reads the labeller's target

- **Suggestion:** when FEATURE-019 is implemented, read the consumer's environment for the
    labeller's definition instead. A note goes into FEATURE-019's progress log in task 4.1.

## Alternatives considered

- **Keep the rule and add a lock:** the alternatives the plan rejected (a lease in S3, a second
    queue) still cost more than one list call in a consumer that never overlaps itself.

## Owner decisions at review (2026-12-09)

- The served version is a constant changed by a commit, not a setting.
- An invalid answer is final for its label version.
- A row of another redaction version refuses the whole run (exit 1), after ended batches are
    collected.
- No new `transformation_version`: settled by the reviewer from the argument above.

## Risks

| Risk | Likelihood | Impact | Mitigation | Owner / signal |
| --- | --- | --- | --- | --- |
| A crash between submit and record pays one batch twice | Low | Low ($0.22 at the cap) | Accepted in FEATURE-012; 4.3 proves the write path on one text | Operator; exit 1 mail |
| The role's condition denies the first record | Low | Low | 4.3 runs one text; the condition is then removed and the code's write stays | Operator; access denied in the task log |
| An operator starts a second labeller by hand | Low | Low | Runbook: list running tasks first; the writes keep labels stable | Operator |

## Effort check

- **Plan estimate:** M (~10h)
- **Reviewer estimate:** M (~10h); confidence Medium
- **Why it differs / hidden complexity:** M2 and M4 add about half an hour, and reusing the
    helpers (M3) saves about as much.

## Reuse & conflicts

- **Reuse:**
    - `block()` and `setting()` in `tests/test_infra_silver.py`.
    - The fake ECS client in `tests/test_silver_consumer.py`.
    - The fake S3 client spelling in `tests/test_silver_cli.py`.
- **Conflict / coordinate with:**
    - The FEATURE-016 silence drill runs until 2026-12-11. No apply of `infra/silver` before it
        ends, so task 4.2 waits.
    - FEATURE-019 (L2). FEATURE-022 changes the same modules later.

## Technical-plan readiness

- **Artifact:** `dev/plans/technical/FEATURE-017-technical-plan.yaml`
- **Tasks:** 11; dependency graph and critical path verified yes
- **TDD contract:** RED failures and commands verified yes
- **File boundaries:** create/modify paths contained in allowed files; overlaps absent yes
- **Git workflow:** base, integration, task ancestry, and publish policy unambiguous yes
- **Required checks:** `python-lint-and-test`, `terraform-validate`, `workflow-consistency`

## Approval criteria

- **Blockers (must fix):** none
- **Required dispositions:** M1 to M4 fixed in the technical plan
- **Optional:** L1 accepted, L2 noted
- **Accepted residual risk:** the crash between submit and record
- **Technical plan:** emitted

## Next step

Run `/implementer FEATURE-017`.

## Addendum 2026-12-15 — a batch of another organization

- **Finding (High, found before a run).** The API key was replaced by one of the Console
    organization that holds the Team plan's API credit. Batches are scoped to an organization,
    so the open batch submitted with the old key is unknown to the new one: `retrieve` raises
    `NotFoundError`, which `collect_batches` does not catch, and every run would exit with a
    traceback before submitting anything. No data is lost, but the labeller is stuck.
- **Fix accepted (task 4.4).** `ClaudeApiBatches.state` maps `NotFoundError`, and only it, to
    an ended batch whose results cannot be read, the existing path for results past their
    retention: a part without a row closes the batch and its texts are submitted again.
    Rejected: collecting with the old key first (needs the old key back in the Parameter Store
    and two more manual steps; it remains the cheaper path when the old key is at hand, and the
    runbook says so).
- **Residual risk.** A wrong key pointed at the right organization still fails with an
    authentication error, as before; a key of a wrong organization closes every open batch and
    pays for its texts again. The run's report shows such batches as collected with no label.
- **Tasks:** 4.4 (code, test, runbook) and 4.5 (deploy and one text) added.
- **Verdict:** ✅ Approved for 4.4 and 4.5.
