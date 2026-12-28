# FEATURE-028 — Apply from CI: a stored plan of one commit, applied by a second click

**Status:** 🟡 In progress · **Effort:** M (~10h) · **Priority:** Medium
**Branch root:** `feature/apply-from-ci` · **Created:** 2026-12-25 · **Updated:** 2026-12-27

> Authored by `architect`. Reviewed by `reviewer` (see `dev/reviews/REVIEW-FEATURE-028.md`).
> Implemented by `implementer` from `dev/plans/technical/FEATURE-028-technical-plan.yaml`.

## Objective

A routine deployment of the Silver stack comes from a named commit of `main` and not from a
workstation: one workflow plans and stores the plan, a second one applies exactly that plan. The
role that applies cannot write IAM.

## Context

- **Current state:** `infra/silver` is planned and applied by hand (`docs/silver-rebuild.md`,
    "First deployment"); the values come from a git-ignored tfvars file. The consumer's zip is
    built at plan time from the working tree (`infra/silver/queue.tf`). CI validates offline and
    holds no AWS credential. The private acquisition repository already exchanges GitHub's OIDC
    token for a role that may push images and nothing else.
- **Problem:** an apply uploads whatever the checkout holds, committed or not, and nothing records
    which commit that was.
- **Constraints:**
    - This repository is public and so are its Actions logs; a plan prints account and bucket
        names. The workflows therefore live in the private acquisition repository.
    - Required reviewers do not exist for private repositories on GitHub's Free, Pro and Team
        plans (its documentation, read on 2026-12-25). The approval is a second manual start.
    - Of the last 19 commits to `infra/silver`, the ones that change IAM are those that add a new
        component. A new image changes no right, but today it plans one: the consumer's policy reads
        the family's name from the task definition, which a new image replaces, so Terraform plans
        an update of `aws_iam_role_policy.consumer` (`infra/silver/queue.tf`, review H1). With the
        name taken from `local.name` that is gone, in a read-only plan of 2026-12-26.
    - A new image, the consumer's code, `consumer_enabled`, `labeller_enabled` and the tasks'
        settings change three resource types: task definitions, the function and its event source
        mapping.

## Scope

- **In scope:** the consumer's policy without a reference to a task definition; `source_commit` as a
    variable and in the consumer's description; a check that a plan changes only what CI may
    change; a reading role and an applying role; two manual workflows; the runbook and the
    architecture page.
- **Out of scope:** an apply on every push; a scheduled drift check; the acquisition stack's own
    deployment; a backfill or labeller run started from CI; every change outside the three types
    from CI: IAM, both starters (`trigger_enabled`, `catch_up_enabled`), alarms, queues.
- **Users / consumers:** the operator who deploys.

## Dependencies

- **Needs:** FEATURE-019 — the image is a digest and every switch a variable.
- **Unblocks:** nothing; FEATURE-021's deployment is easier with it and does not wait for it.

## Open assumptions

- **Assumption:** the role's trust can be limited to one branch of one repository through the
    token's subject. — **Evidence:** the existing role already pins the repository's immutable ids
    in that claim. — **If wrong:** the role cannot be assumed; nothing is deployed.
- **Assumption:** the listed write permissions are enough for an image change and for both switches. —
    **Evidence:** unvalidated. — **If wrong:** an apply stops with an access error. Terraform keeps
    what it had done in the state, the operator finishes from the workstation, and the missing
    action is added.

## Design

- **Primary approach:** split what CI may do from what the operator does. Images, the consumer's code,
    `consumer_enabled`, `labeller_enabled` and the tasks' settings go through CI. A plan that
    changes anything else is refused there and applied from a workstation. So no standing role can
    raise its own or another role's permissions.
    - **Plan workflow** (manual; inputs: commit of this repository, image digest, and
        `consumer_enabled`, true by default). It checks out the commit, refuses one that `main`
        does not contain, plans with `source_commit`, runs the check on the plan's JSON, and only
        then stores an artifact for one day: the plan file and
        `.terraform/silver-consumer.zip`, whose path and hash, not content, the plan holds. The
        plan's text is in the job's log.
    - **Apply workflow** (manual; input: the number of the plan run). It accepts only a successful
        run of the plan workflow on the private repository's `main`, checks out that run's commit,
        initializes with the tracked lock file, puts both files back to their paths and applies the
        plan. Terraform refuses it when the state has moved since.
    - **Values.** What the tfvars and the backend file hold becomes two secrets of the private
        repository. `silver_image` and `source_commit` are in neither the tfvars nor the secret:
        both are arguments of every plan, without a default, so a workstation apply cannot set an
        old image unseen. When the tfvars change, the operator replaces the secret from the file.
    - **Roles.** The reader may read the state and describe the stack, and may write the state's lock
        file only. The applier may in addition write the state, register, tag and deregister task
        definitions, update the consumer's code and configuration, update its event source mapping,
        and pass the roles these resources already have. It creates and deletes no function, and has
        no `iam:` write action. Both are trusted for `main` of the private repository alone, the
        applier for the apply workflow alone if AWS accepts `job_workflow_ref`, and both are
        created by the operator in the shared Terraform there.
    - **The check** is `dev/tools/check_plan.py` in this repository. It reads `terraform show -json`
        and accepts an update or replacement of `aws_ecs_task_definition` and an update in place of
        `aws_lambda_function` and `aws_lambda_event_source_mapping`. For any other change of a
        managed resource it exits 1 and prints address and actions, never a value.
    - **The workstation** follows the runbook: a clean checkout of `main`, the running image read from
        the task definition unless it is the thing to change, a saved plan.
- **Boundaries and data flow:** this repository holds the policy, the variable, the check and the
    runbook; the workflows and the roles are in the acquisition repository, under its own review.
- **Contracts and invariants:** `source_commit` is 40 hex digits without a default. What is applied is
    the file that was read.
- **OOP / SOLID:** none; one pure function over a parsed plan.
- **Patterns:** None.
- **Deliberately rejected complexity:** an applying role that writes IAM under a permissions boundary
    (more to get right, for a change made a few times a year); encryption of the artifact beyond
    GitHub's own; a wrapper for the workstation.

## Approach

### Phase 1 — This repository

- [x] **1.1 The consumer's policy names the family itself.** RED: `tests/test_infra_silver.py` asserts
    that no `aws_iam_policy_document` of `infra/silver` refers to `aws_ecs_task_definition`; the
    consumer's does. GREEN: `local.name`, as `labels.tf` does for the labeller. The rendered policy
    is the same.
- [x] **1.2 `source_commit`, and a runbook that passes it.** RED: `tests/test_deployment_pins.py`
    asserts that `variables.tf` declares it without a default, that its pattern accepts 40 hex
    digits and refuses a short one, that the consumer's `description` contains it, and that every
    `terraform … plan` of the runbook passes `source_commit` and `silver_image`; none does today.
    GREEN: the variable, the attribute, and the runbook: both arguments, a clean checkout of
    `main` without a `*override.tf` file (git ignores them, Terraform loads them), how to read the
    running image, and that `silver_image` leaves the tfvars. `terraform validate` passes.
- [x] **1.3 The check.** RED: `tests/test_check_plan.py` with synthetic plan JSON: an image change
    exits 0; a changed role policy, queue policy, rule or alarm exits 1 and is named; so does a deleted
    or replaced function; a resource without a change and a data source that is read pass; a file
    that is not a plan exits 2; no value of the plan is printed. The module does not exist today.
    GREEN: the function and its command line.
- [x] **1.4 Old revisions stay registered.** RED: `tests/test_infra_silver.py` asserts
    `skip_destroy = true` on both task definitions; neither has it. GREEN: both. AWS cannot limit
    `ecs:DeregisterTaskDefinition` to a family, so the applier gets no such right. The setting has to
    be applied from the workstation before the first apply from CI: Terraform deletes by the
    state's value.

### Phase 2 — The acquisition repository (its own plan and review)

- [ ] **2.1 Roles (operator, needs the owner's approval, $0).** The reader and the applier.
    Validation: IAM's policy simulator denies the applier `iam:PutRolePolicy`, `iam:CreateRole`,
    `sqs:SetQueueAttributes`, `events:PutRule`, `lambda:DeleteFunction` and any write to landing.
- [ ] **2.2 Plan workflow.** Validation: a run on the deployed commit and digest shows the consumer's
    description as the only change; a commit outside `main` and a plan with `trigger_enabled`
    turned are refused, and a refused plan stores no artifact.
- [ ] **2.3 Apply workflow.** Validation: a failed plan run and a run of another workflow are
    refused; a plan that changes the consumer's code applies on a fresh runner, which proves the
    zip.

### Phase 3 — First use

- [ ] **3.1 First deployment (needs the owner's approval, at most $0.01).** It follows one apply
    from the workstation that brings 1.1, 1.2 and 1.4 to AWS. Validation: the function's description
    names the commit, and the next Silver run ends with exit code 0.
- [ ] **3.2 Runbook and architecture page.** "Applying a change" names the two workflows for the three
    types, the workstation for everything else and for emergencies, and how the secret follows the
    tfvars. The architecture page no longer says that every apply is by hand.

## Files

- **Create:** `dev/tools/check_plan.py` — refuses a plan that changes more than CI may.
- **Change:** `infra/silver/variables.tf`, `infra/silver/queue.tf` — `source_commit`, the policy;
    `docs/silver-rebuild.md`, `docs/architecture.html` — how a deployment runs.
- **Tests:** `tests/test_infra_silver.py`, `tests/test_deployment_pins.py`,
    `tests/test_check_plan.py`.

## Test strategy

- **Unit:** the policy's text, the pattern, the runbook's commands, and the check on small synthetic
    plans.
- **Integration:** the first runs of both workflows (tasks 2.2, 2.3 and 3.1).
- **Retries / idempotency / evolution:** a plan applied twice is refused by Terraform as stale.
- **Configured quality checks:** `python -m unittest discover -s tests -t . -v`,
    `ruff check src tests dev`, `ruff format --check src tests dev`,
    `python dev/tools/check_leaks.py`, `python dev/tools/validate_workflow.py`,
    `terraform -chdir=infra/silver fmt -check` and `validate`.
- **Manual:** Phase 2 and task 3.1.

## Operational and compliance impact

- **Data sourcing / legal:** N/A.
- **Privacy / security:** a stored plan holds account values in clear; it stays in the private
    repository and is deleted after a day. No credential is stored: the token is exchanged per run.
    Who can write to `main` there can change the consumer's code and the tasks, and so act with
    the stack's existing roles, but cannot widen them.
- **Observability:** the workflow's history says who deployed what and when; the consumer's
    description names the commit.
- **Failure and recovery:** a refused plan changes nothing. The workstation remains the way out when
    GitHub is down.
- **Migration / compatibility:** the state, its key and its lock are unchanged, so both ways of
    applying exclude each other.

## Estimated monthly cloud cost

$0/month — IAM roles and the OIDC provider are free. The workflows use a few of the private
repository's included Actions minutes. The cheaper alternative in work is a check on the
workstation, about three hours; the owner decided against it on 2026-12-25.

## Success criteria

- [ ] A new image reaches AWS without a workstation, from a commit of `main` the function names.
- [ ] What is applied is the stored plan of a named run.
- [ ] The applying role has no IAM write action, and a plan that changes anything but the three
    types is refused in CI.
- [ ] Every behavior was implemented test-first and focused plus affected suites pass
- [ ] Configured lint, format, Terraform, leak-guard and workflow checks pass
- [ ] No speculative scope, secrets, personal data, or generated clutter is introduced

## Open questions & risks

Decided by the owner on 2026-12-26: IAM changes stay on the workstation, as designed. The
alternative was an applying role that writes IAM under a permissions boundary: no manual case left,
about four more hours and the most powerful standing role in the account.

Decided by the owner on 2026-12-27: CI changes the task definitions, the consumer and its event source
mapping only; the two starters, alarms and everything else stay on the workstation.

- **Risk:** the applier lacks an action that is seen only at an apply. — *Mitigation:* the operator
    finishes from the workstation and adds it.
- **Risk:** the secret is older than the tfvars. — *Mitigation:* the plan shows the difference before
    anything is applied; the runbook replaces the secret with every change of the file.

## Progress log

- **2026-12-25** — Plan created after the review of FEATURE-019 (H1) and the owner's decision to
    apply from CI.
- **2026-12-26** — The owner confirmed that IAM changes stay on the workstation; no question is open.
- **2026-12-27** — Revised after the review: the consumer's policy (H1), the zip in the artifact (M1),
    three allowed types (M2, the owner's decision), image and commit as arguments (M3), the runbook
    in task 1.2 (M4).
- **2026-12-28** — Phase 1 merged. The review of Phase 2's own plan added task 1.4, and the plan workflow
    looks the digest up under the commit's image tag instead of taking it as an input.
