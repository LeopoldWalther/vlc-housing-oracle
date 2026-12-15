# Review — FEATURE-016: Alarms for silence, a run-time limit and run telemetry

**Reviewer:** `reviewer` · **Date:** 2026-11-27 · **Plan:** [FEATURE-016](../plans/FEATURE-016-silence-alarms.md)
**Verdict:** ✅ Approved

## Summary

The five changes are feasible, small and built on what exists; the plan's analysis of why today's
`PendingRuns` alarm cannot fire is correct. One omission would have defeated the budget's core
outcome: Silver and labeller tasks are started without their tags, so their Fargate cost, the
platform's largest AWS line, would not count against a tag-filtered budget. The correction is
unambiguous and is a new task (3.3). Both owner questions were answered on 2026-11-27, so the
technical plan is emitted with the corrections below.

## Evidence checked

- **Plan and dependencies:** `dev/plans/FEATURE-016-silence-alarms.md`; FEATURE-015 (PR #37,
  open on 2026-11-27) restructured `main`, added exit code 3 and rewrote the mail legend; its
  technical plan's notes reserve exit code 124 for this feature and say this feature starts after
  FEATURE-015 is merged.
- **Code, tests, data, and configuration** (on `feature/run-guards/integration`, which holds
  FEATURE-015):
  - `infra/silver/alerts.tf:119-132`: `pending_runs` is `Minimum`, 3,600 s, six of six,
    `notBreaching`, exactly as the plan states.
  - `infra/silver/queue.tf`: visibility timeout 960 s (`:22`), `maxReceiveCount` 3 (`:25`),
    Lambda timeout 900 s (`:147`); `src/silver/consumer.py` `DEADLINE_MARGIN_MS = 60_000`.
    The consumer's role has `ecs:RunTask`, `ecs:ListTasks`, `ecs:DescribeTasks` and
    `iam:PassRole`, no `ecs:StopTask` and no `ecs:TagResource` (`queue.tf:85-130`).
  - `infra/silver/ecs.tf:48` and `queue.tf:62`: log retention 30 days; `ecs.tf:175-176`:
    1 vCPU, 2,048 MiB.
  - `infra/silver/providers.tf`: default tag `project = "vlc-housing-oracle"`; AWS provider
    pinned `>= 5.0, < 6.0`, locked at 5.100.0, which has `aws_budgets_budget` and
    `aws_ce_cost_allocation_tag`.
  - `src/silver/consumer.py` `_start_task`: `run_task` passes no `propagateTags` and no
    `tags`; `infra/silver/labels.tf:216-233`: the labeller's `ecs_target` sets no
    `propagate_tags`.
  - `src/enrichment/evaluate.py:108-113`: `main` takes `clock: Callable[[], float]`, the model
    the plan names. `tests/test_silver_incremental.py:228`
    (`test_a_run_interrupted_before_the_ingest_log_is_repeated_to_the_same_result`) is the
    interrupted-run test the plan cites at `:206`.
  - `tests/test_tooling_pins.py` exists; no test reads `infra/` today.
  - `$1.21` a day for a hung task: 24 h × ($0.0454 Fargate ARM64 1 vCPU/2 GB per FEATURE-004's
    table + $0.005 public IPv4) = $1.21. Confirmed.
- **Evidence reviewed** (read-only AWS calls, no charge of note):
  - `aws cloudwatch describe-alarms` in eu-central-1: **10 metric alarms** exist across both
    stacks; us-east-1 holds none.
  - One of them, deployed by the acquisition stack, has `Period` 86,400, `EvaluationPeriods` 7,
    `TreatMissingData` `breaching`. An alarm over several daily periods is therefore accepted by
    CloudWatch in this account.
- **Unverified assumptions:**
  - The budget's `TagKeyValue` filter accepts values of two different tag keys and counts a cost
    carrying either (OR). Owner: implementer at 4.2 (`terraform apply` refuses or accepts it);
    the budget's figure is compared with the bill after one month (success criterion).
  - `ApproximateAgeOfOldestMessage` is reported while messages wait behind a disabled mapping.
    Verified by the drill in 4.3; if wrong, the heartbeat still mails within three days.
  - Untaggable costs (custom metrics, Logs Insights scans, some request and transfer charges)
    stay outside the budget. Small at today's volume; measured by the success criterion.

## Gate result

| Gate | Result | Evidence / required action |
| --- | --- | --- |
| Outcome and scope are measurable and bounded | Pass | Success criteria are observable; exclusions explicit. |
| Repository and dependency assumptions match reality | Pass after corrections | M1 (task tags), M3 (exit code 3), L1 (line references). |
| Supporting evidence is reproducible and sufficient | Pass | Alarm count and the multi-day alarm read from the account. |
| Design is the simplest adequate option | Pass | Rejected alternatives are argued; no new metric or dependency. |
| TDD slices and validation commands are executable | Pass after corrections | M2 (`os._exit`, stack dump without `faulthandler`). |
| Data integrity, data sourcing, privacy, and security are addressed | Pass | No table change; the line holds counts only; one narrow new IAM right (M1). |
| Operations, recovery, migration, and cost are addressed | Pass after corrections | M4 (alarm cost), L2 (Cost Explorer reads). |

## Strengths

- The heartbeat reuses the existing metric and alarm name and needs no new priced object; its
  correctness does not depend on period alignment, because every healthy day holds a zero.
- The run-time limit is inside the command, so the operator's backfill, which replaces the whole
  command, keeps running without one; the inequality is pinned by a test instead of a comment.
- The rejected alternatives (more receives, an entry-point `timeout`, `StopTask`, a metric
  filter) are each argued against a concrete cost or failure.

## Findings

### 🟡 M1 — Tasks are started without their tags, so the budget would miss Fargate

- **Problem:** Fargate cost is attributed to the tags of the task, not of its task definition or
  cluster. Neither starter propagates tags.
- **Evidence:** `src/silver/consumer.py` `_start_task` calls `run_task` without
  `propagateTags`; `infra/silver/labels.tf:221-232` `ecs_target` without `propagate_tags`; the
  runbook's manual backfill `aws ecs run-task` has no `--propagate-tags`.
- **Impact:** the tag-filtered budget would leave out the Silver and labeller tasks, about
  $0.47 of the platform's ~$1.20 a month, and the success criterion (within 10 % of the bill)
  would fail.
- **Recommendation:** new task 3.3: the consumer passes `propagateTags="TASK_DEFINITION"`; the
  labeller's target sets `propagate_tags = "TASK_DEFINITION"`; both roles gain
  `ecs:TagResource` on tasks of the Silver cluster, conditioned on `ecs:CreateAction` =
  `RunTask` (ECS authorises tagging on create separately); the runbook's backfill command gains
  `--propagate-tags TASK_DEFINITION`. This corrects the plan's "the consumer's code does not
  change" and "no new IAM right". The acquisition stack's tasks need the same; a handoff for
  that repository is given with this review.
- **Disposition required:** fixed in the technical plan (task 3.3).

### 🟡 M2 — `sys.exit` in a timer thread ends the thread, not the run

- **Problem:** the plan's limit "calls the exit with 124" from a `threading.Timer` callback.
  `sys.exit` there raises `SystemExit` in the timer thread only; the run continues.
- **Evidence:** Python semantics of `SystemExit` outside the main thread.
- **Impact:** the limit would never end a hung run.
- **Recommendation:** the default exit is `os._exit`, after the callback has written the
  message and every thread's stack to standard error and flushed it. Stacks are written with
  `traceback.print_stack` over `sys._current_frames()`, not `faulthandler`, which needs a real
  file descriptor and cannot be tested against a redirected stream. `os._exit` skips `finally`,
  so no telemetry line follows a limit, as the plan already states.
- **Disposition required:** fixed in the technical plan (conventions, task 2.1).

### 🟡 M3 — FEATURE-015 changed the refused exit code and owns `main`'s structure

- **Problem:** task 1.2 expects a refused run to exit 1; since FEATURE-015 it exits 3. The plan
  says "Needs: none".
- **Evidence:** `src/silver/rebuild.py` `main` on the integration branch: `REFUSALS`,
  `EXIT_REFUSED = 3`, `remaining = None` until the commits are listed; the alarm legend in
  `alerts.tf` is split per task.
- **Impact:** the RED test would assert the wrong code; a branch based on today's `main` would
  conflict with PR #37 everywhere this feature edits.
- **Recommendation:** this feature starts from `main` after PR #37 is merged. `outcome`
  `refused` goes with exit 3, `failed` with an unhandled error (exit 1); `pending_runs` in the
  line is `null` when the commits could not be listed, as `PendingRuns` is then not published.
  The legend gains 124 in the Silver line only.
- **Disposition required:** fixed in the technical plan (git workflow, conventions, task 1.2).

### 🟡 M4 — The free ten alarms are already used

- **Problem:** the cost table calls the queue-age alarm "fourth alarm of this stack, inside the
  free ten".
- **Evidence:** 10 metric alarms exist in eu-central-1 across both stacks.
- **Impact:** the queue-age alarm costs $0.10 a month, the plan's stated upper bound.
- **Recommendation:** keep it; the owner chose on 2026-11-27 to keep the alarm at $0.10 a month.
  The cost table of the runbook (task 4.4) states it.
- **Disposition required:** accepted by the owner.

### 🟢 L1 — Line references have moved

- **Evidence:** after FEATURE-015, `rebuild.py:861-863` is now around `:919-921`; the cost
  paragraph of `docs/silver-rebuild.md` is at `:789-796`; the architecture page's limits are at
  `:1218-1219` and its cost table at `:1196-1200`; the interrupted-run test is at `:228`.
- **Suggestion:** the technical plan names sections and strings, not line numbers.
- **Benefit:** the Implementer does not chase stale lines.

### 🟢 L2 — Activating cost-allocation tags in Terraform reads the Cost Explorer API

- **Evidence:** `aws_ce_cost_allocation_tag` is read on every plan and apply through the Cost
  Explorer API, which is billed per request ($0.01 at the time of the plan).
- **Suggestion:** keep it in Terraform (the repository defines cloud resources as code) and state
  "about $0.02 per plan or apply" in the runbook; the cheaper alternative is to activate the two
  tags once by hand in the Billing console.
- **Benefit:** no surprise line on the bill the budget reports.

## Alternatives considered

- **Activate the cost-allocation tags by hand, not in Terraform** — saves about $0.02 per plan.
  Trade-off: an account setting outside code. Verdict: stick with the plan; document the cost
  (L2).
- **One account-wide budget without a tag filter** — counts untaggable costs and other
  projects. Trade-off: no longer "per project", which the owner decided on 2026-11-23. Verdict:
  stick with the plan.

## Risks

| Risk | Likelihood | Impact | Mitigation | Owner / signal |
| --- | --- | --- | --- | --- |
| The budget filter refuses two tag keys | Low | Med | Fallback in the plan: one shared tag in both stacks' default tags | Implementer at 4.2: the apply's error |
| Untaggable cost makes the budget under-report | Med | Low | Success criterion compares with the bill after a month | Owner, after the first full month |
| A healthy run grows past 1,800 s | Low | Med | Mail names exit 124; the query shows the trend; the backfill has no limit | Operator: the weekly query |
| Native code holds the interpreter lock and the timer cannot fire | Low | Med | DuckDB and the S3 clients release it; the budget is the last line | Owner: the budget mail |
| The acquisition stack's tasks stay untagged | Med | Low | Handoff to that repository; the success criterion shows the gap | Owner |
| The drill holds Silver back for up to three days | Certain | Low | Run it in an idle part of the week; enabling the mapping catches up | Operator at 4.3 |

## Effort check

- **Plan estimate:** M (~10h)
- **Reviewer estimate:** M (~13h) — confidence Med
- **Why it differs / hidden complexity:** the tag propagation task (M1) with its IAM change and
  consumer test, and a small Terraform text-reading harness that no test has had so far.

## Reuse & conflicts

- **Reuse:** `src/enrichment/evaluate.py` (`clock` parameter); `tests/test_tooling_pins.py`
  (pinning by regular expression over a file's text); `tests/test_silver_cli.py` (`run_main`,
  `FakeCloudWatch`); `tests/test_silver_consumer.py` (`FakeEcs`).
- **Conflict / coordinate with:** FEATURE-015 (PR #37) edits the same `main`, `consumer.py` and
  `alerts.tf`: merged first. FEATURE-017 owns the labeller's telemetry and exit codes.
  The acquisition repository's task starts (tag propagation).

## Technical-plan readiness

- **Artifact:** `dev/plans/technical/FEATURE-016-technical-plan.yaml`
- **Tasks:** 14; dependency graph acyclic, critical path verified.
- **TDD contract:** RED failures named per behavior task; commands exist.
- **File boundaries:** create/modify paths are in `allowed_files`; no overlap with forbidden paths.
- **Git workflow:** integration branch from `main` after PR #37 is merged; task order fixed.
- **Required checks:** `python-lint-and-test`, `terraform-validate`, `workflow-consistency`.

## Approval criteria

- **Blockers (must fix):** none.
- **Required dispositions:** M1 fixed (task 3.3); M2 fixed (conventions, 2.1); M3 fixed
  (workflow, conventions, 1.2); M4 accepted by the owner ($0.10 a month).
- **Optional:** L1 applied; L2 applied as a runbook sentence in 4.1.
- **Owner decisions of 2026-11-27:** a queued run is ended at 1,800 s; the queue-age alarm is
  kept at $0.10 a month. The budget's amount is a variable without a default, set by the owner
  in the git-ignored variables file at 4.2 after reading the bill by service.
- **Accepted residual risk:** untaggable cost outside the budget; the acquisition stack's
  tasks untagged until that repository follows the handoff.
- **Technical plan:** emitted.

## Next step

Run `/implementer FEATURE-016` after PR #37 is merged.

## Addendum 2026-12-15 — the heartbeat after the first drill

- **Finding (High, confirmed in production).** The drill of task 4.3 (2026-12-08 to 12-11)
    left the heartbeat `OK` for three days without a `PendingRuns` data point. Cause, per the
    CloudWatch documentation on missing data: the alarm reads more periods than it evaluates,
    and while that range holds at least as many real data points as evaluation periods,
    `treat_missing_data` is ignored. The plan's claim "missing data counts as a breach" was
    unverified and is wrong for this alarm; the test of 3.1 asserted configuration, not
    behaviour.
- **Fix accepted (task 3.5).** The alarm evaluates `FILL(m, 1)` over `PendingRuns`, `Minimum`,
    one day. Evidence: `GetMetricData` with that expression over the drill's days returns 0, 1,
    1, 0, so two consecutive breaching days exist and the alarm would have fired. The cost is
    unchanged (one metric per alarm). Rejected: hourly periods with 48 of 48 (works, harder to
    read); a wall-clock evaluation window (avoids the wider range, but its Terraform support is
    unverified).
- **Residual risk.** That the alarm transitions on the filled values is shown only by the
    repeated drill after 4.5; until then the queue-age alarm covers a disabled mapping.
- **Tasks:** 3.5 (code, test, runbook row) and 4.5 (deploy, $0) added; 4.3 now depends on 4.5.
- **Verdict:** ✅ Approved for 3.5 and 4.5.
