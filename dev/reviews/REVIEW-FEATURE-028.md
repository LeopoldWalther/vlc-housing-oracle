# Review — FEATURE-028: Apply from CI: a stored plan of one commit, applied by a second click

**Reviewer:** `reviewer` · **Date:** 2026-12-27 · **Plan:** [FEATURE-028](../plans/FEATURE-028-apply-from-ci.md)
**Verdict:** ✅ Approved (re-review; the first pass of 2026-12-26, below, was ⚠️ Changes Recommended)

## Re-review (2026-12-27)

The owner decided M2: CI changes the task definitions, the consumer and its event source mapping only.

| Finding | Disposition | Where |
| --- | --- | --- |
| H1 | Fixed | Task 1.1, with a test over every policy document of the stack |
| M1 | Fixed | The artifact holds plan and zip; task 2.3 applies a change of the consumer's code |
| M2 | Fixed | Task 1.3 allows three types; the applier writes nothing else and deletes no function |
| M3 | Fixed | `silver_image` and `source_commit` are arguments of every plan and in no file |
| M4 | Fixed | Task 1.2 changes the runbook with the variable, and a test reads its plan commands |
| L1 | Adopted if AWS accepts it | Task 2.1 |

One correction made here: `source_commit` is in the consumer's description, so a plan that turns only
`consumer_enabled` also updates the consumer when the checkout is not the deployed commit. The
runbook's comment "the event source mapping only" is corrected in task 1.2.

All gates that failed below pass for the revised plan. The technical plan has the 5 tasks of this
repository; Phase 2 is planned and reviewed in the acquisition repository, and tasks 3.1 and 3.2 wait
for it. Effort M (~10h), about 4 of them here, confidence Med. Accepted residual risk: the applier's
exact actions are proven only by the first apply; the workstation finishes one that stops.

**Next step:** `/implementer FEATURE-028`, tasks 1.1 to 1.3.

## Summary of the first pass

The outcome is feasible and the split between CI and workstation is right, but as written CI would
refuse every image deployment: a plan with a new image also plans a change of the consumer's IAM
policy. One line of Terraform removes that, proven with a plan against the live state. The stored
plan also lacks a file the apply needs. Both have small fixes; one narrowing of scope needs the
owner.

## Evidence checked

- **Plan and dependencies:** FEATURE-019 Phase 1 and task 2.1 are on `main` since 2026-12-26; its
    task 2.2 is open.
- **Code, tests, data, and configuration:** `infra/silver/*.tf`, `.terraform.lock.hcl` (tracked,
    providers exact), the implementation notes of FEATURE-016 and FEATURE-017, the acquisition
    repository's OIDC role and build workflow (read only).
- **Evidence reviewed, all on 2026-12-26:**
    - `terraform plan -lock=false` against the live state, read-only, addresses and actions only.
        With the image of `main`: both task definitions replaced, the consumer updated, and
        `aws_iam_role_policy.consumer` updated, its policy "known after apply". The notes of two
        earlier deployments record the same.
    - The same plan on a copy whose consumer policy names the family through `local.name`: the
        IAM change is gone. It stays away together with each of `consumer_enabled`,
        `labeller_enabled`, `trigger_enabled`, `catch_up_enabled`, `run_time_limit_seconds` and
        `census_sections`. `trigger_enabled` also plans `aws_sqs_queue_policy.silver`.
    - A saved plan with an `archive_file`, applied in a second directory after `init`: fails with
        "no such file or directory" for the zip. The zip built on macOS and in the Linux
        Terraform image has the same SHA-256.
    - The private repository has one collaborator and no branch protection (its GitHub plan has
        none), and its token subjects carry the immutable ids, so a trust limited to
        `...:ref:refs/heads/main` can be written.
- **Unverified assumptions:** whether AWS accepts `job_workflow_ref` as a trust condition: AWS's
    page seems to list it, GitHub's says custom claims are unavailable. Verified, if used, when the
    role is created. The applier's exact actions are proven only by the first apply.

## Gate result

| Gate | Result | Evidence / required action |
| --- | --- | --- |
| Outcome and scope are measurable and bounded | Pass | — |
| Repository and dependency assumptions match reality | Fail | H1: an image change does plan an IAM change |
| Supporting evidence is reproducible and sufficient | Fail | H1, M1 |
| Design is the simplest adequate option | Fail | M2: a list of allowed types is smaller and closes the plan's own open risk |
| TDD slices and validation commands are executable | Pass | After H1 a RED test for the policy is added |
| Data integrity, data sourcing, privacy, and security are addressed | Pass | M2 narrows the applier further |
| Operations, recovery, migration, and cost are addressed | Fail | M3, M4 |

## Strengths

- No standing role can write IAM, and the workstation remains a way out.
- The stored file is applied, not a second plan; Terraform refuses it once the state has moved.
- The workflows sit in the private repository, where a plan's text may be read.

## Findings

### 🔴 H1 — Every image deployment plans an IAM change and would be refused

- **Problem:** the plan says setting a new image changes no IAM. The policies do name families, but
    the consumer's reads the family from the task-definition resource. When that resource is
    replaced, Terraform defers the policy document and plans an update of
    `aws_iam_role_policy.consumer`, which comes out unchanged at the apply.
- **Evidence:** `infra/silver/queue.tf:89`; the plans above; `FEATURE-017-labeller-run-safety.md`
    ("the consumer's policy came out unchanged").
- **Impact:** `check_plan.py` refuses the one thing the feature is for. Letting the check pass an
    unknown policy would open the hole it closes.
- **Recommendation:** name the family through `local.name`, as `labels.tf:15` does for the labeller. A
    new task before the check, with a RED test that no `aws_iam_policy_document` reads an
    attribute of `aws_ecs_task_definition`.
- **Owner / verification:** Architect; a read-only plan with a new image lists no `aws_iam_*`.

### 🟡 M1 — The stored plan does not contain the consumer's zip

- **Problem:** the apply runs on another machine, and the data source that builds the zip ran at the
    plan. The plan file holds the zip's path and hash, not its content.
- **Evidence:** the reproduction above; `infra/silver/queue.tf:53`.
- **Impact:** an apply that changes the consumer's code fails halfway, after the task definitions.
- **Recommendation:** the artifact holds the plan file and `.terraform/silver-consumer.zip`, restored to
    the same path. Task 2.3's validation includes a change of the consumer's code.
- **Disposition required:** fix.

### 🟡 M2 — Name what CI may change, not what it may not

- **Problem:** the check refuses `aws_iam_*` and leaves queue and topic policies, which grant rights
    too, as an open risk. The applier may change queues, topics, the Glue database and the security
    group, which no routine deployment touches. Not every action can be limited by name either:
    `ecs:DeregisterTaskDefinition` takes no resource.
- **Evidence:** the plans above: an image, the consumer's code, `consumer_enabled`, the labeller's switch
    and the task's settings change three resource types only.
- **Impact:** a larger standing role than needed, and a check that misses the next type.
- **Recommendation:** `check_plan.py` accepts changes of `aws_ecs_task_definition`,
    `aws_lambda_function` and `aws_lambda_event_source_mapping` and refuses every other type. The
    applier writes those three and the state, passes the roles these resources already have, and
    nothing else. Everything else, the two starters (`trigger_enabled`, `catch_up_enabled`) and
    alarms included, is applied from the workstation.
- **Disposition required:** the owner accepts that the starters and alarms stay on the workstation.

### 🟡 M3 — Two copies of the settings: a workstation apply would roll the image back

- **Problem:** once CI deploys images, the `silver_image` in the workstation's tfvars is old. The next
    IAM change from there also sets the old image. The secret and the tfvars can drift the same way.
- **Evidence:** the values come from git-ignored tfvars; the design adds a secret beside them.
- **Impact:** production runs older code after an unrelated apply, seen only by a careful reader of the
    plan.
- **Recommendation:** `silver_image` and `source_commit` are in neither copy; both are arguments of every
    plan and have no default, so forgetting them stops the plan. The runbook reads the running
    image from the task definition for a workstation apply, and replaces the secret from the
    tfvars file whenever that file changes.
- **Disposition required:** fix.

### 🟡 M4 — The runbook is wrong from task 1.1 to task 3.2

- **Problem:** `source_commit` without a default makes every documented plan ask for a value, but the
    runbook changes only in task 3.2, after another repository's work.
- **Evidence:** the plan commands in `docs/silver-rebuild.md`, "Applying a change" and "A manual backfill
    in AWS".
- **Impact:** the backfill procedure stops at a prompt.
- **Recommendation:** task 1.1 adds `-var source_commit="$(git rev-parse HEAD)"` to those commands and a
    clean checkout of `main` as their precondition.
- **Disposition required:** fix.

### 🟢 L1 — Any workflow on `main` may assume the applier

- **Evidence:** the trust names the branch. The build workflow there may request a token too and uses one
    action by tag.
- **Suggestion:** add the apply workflow's `job_workflow_ref` to the trust if AWS accepts it, and pin the
    action by commit, which that repository's own FEATURE-027 plans.
- **Benefit:** an error in another workflow cannot reach the stack.

## Alternatives considered

- **Keep only the workstation, with a check** — about three hours. Rejected by the owner on 2026-12-25.
- **One workflow that plans and applies** — no artifact, so no M1, but nobody reads the plan. Stick with
    two.

## Risks

| Risk | Likelihood | Impact | Mitigation | Owner / signal |
| --- | --- | --- | --- | --- |
| The applier lacks an action | Med | Low | Finish from the workstation, add the action | Operator; the apply fails |
| A change in Terraform defers an IAM document again | Low | Low | The check refuses, the test of H1 names it | CI |

## Effort check

- **Plan estimate:** M (~10h)
- **Reviewer estimate:** M (~10h) — confidence Med
- **Why it differs / hidden complexity:** H1 and M4 add an hour here; the smaller role saves one there.

## Reuse & conflicts

- **Reuse:** the token exchange written out in the acquisition repository's build workflow, without a
    third-party action.
- **Conflict / coordinate with:** FEATURE-019 task 2.2 and FEATURE-018 task 3.1 are applied by hand before
    this; the fix of H1 can ride with a later apply. Phase 2 needs a plan in the acquisition
    repository.

## Technical-plan readiness

- **Artifact:** withheld until H1 and M1 to M4 are in the plan.

## Approval criteria

- **Blockers (must fix):** H1
- **Required dispositions:** M1, M3, M4 fix; M2 owner's decision
- **Optional:** L1
- **Accepted residual risk:** none yet
- **Technical plan:** withheld pending re-review

## Next step

The owner decides M2. The Architect then revises the plan and the review is repeated.
