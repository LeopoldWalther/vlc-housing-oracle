# FEATURE-028 — Apply from CI: a stored plan of one commit, applied by a second click

**Status:** 🔵 Planned · **Effort:** M (~10h) · **Priority:** Medium
**Branch root:** `feature/apply-from-ci` · **Created:** 2026-12-25 · **Updated:** 2026-12-26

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
        component. Setting a new image changes none: the policies name task-definition families,
        not revisions.

## Scope

- **In scope:** `source_commit` as a variable and in the consumer's description; a check that a plan
    changes no IAM; a reading role and an applying role; two manual workflows; the runbook and the
    architecture page.
- **Out of scope:** an apply on every push; a scheduled drift check; the acquisition stack's own
    deployment; a backfill or labeller run started from CI; any IAM change from CI.
- **Users / consumers:** the operator who deploys.

## Dependencies

- **Needs:** FEATURE-019 — the image is a digest and every switch a variable.
- **Unblocks:** nothing; FEATURE-021's deployment is easier with it and does not wait for it.

## Open assumptions

- **Assumption:** the role's trust can be limited to one branch of one repository through the
    token's subject. — **Evidence:** the existing role already pins the repository's immutable ids
    in that claim. — **If wrong:** the role cannot be assumed; nothing is deployed.
- **Assumption:** the listed write permissions are enough for an image change and for each switch. —
    **Evidence:** unvalidated. — **If wrong:** an apply stops with an access error. Terraform keeps
    what it had done in the state, the operator finishes from the workstation, and the missing
    action is added.

## Design

- **Primary approach:** split what CI may do from what the operator does. Images, switches and the
    consumer's code go through CI. A plan that touches IAM is refused there and applied from a
    workstation, which happens when a component is added. So no standing role can raise its own or
    another role's permissions.
    - **Plan workflow** (manual; inputs: commit of this repository, image digest, and
        `consumer_enabled`, true by default). It checks out the commit, refuses one that `main`
        does not contain, plans with `source_commit`, runs the IAM check on the plan's JSON, and
        stores the plan as an artifact for one day. The plan's text is in the job's log.
    - **Apply workflow** (manual; input: the number of the plan run). It accepts only a successful
        run of the plan workflow, takes that run's artifact and commit, and applies the file.
        Terraform refuses it when the state has moved since.
    - **Values.** What the tfvars hold today becomes one secret of the private repository. The image
        and the consumer switch are inputs, so a deployment edits no secret.
    - **Roles.** The reader may read the state and describe the stack, and may write the state's lock
        file only. The applier may in addition write the state and change this stack's ECS,
        Lambda, SQS, EventBridge, Scheduler, SNS, CloudWatch, Glue database, log group and
        security group by name, and pass the stack's existing roles. It has no `iam:` write action.
        Both are trusted for `main` of the private repository alone and are created by the operator
        in the shared Terraform there.
    - **The IAM check** is `dev/tools/check_plan.py` in this repository: it reads
        `terraform show -json` and exits 1 with the addresses of all `aws_iam_*` resources that
        would change.
- **Boundaries and data flow:** this repository holds the variable, the check and the runbook; the
    workflows and the roles are in the acquisition repository, under its own review.
- **Contracts and invariants:** `source_commit` is 40 hex digits without a default. What is applied is
    the file that was read.
- **OOP / SOLID:** none; one pure function over a parsed plan.
- **Patterns:** None.
- **Deliberately rejected complexity:** an applying role that writes IAM under a permissions boundary
    (more to get right, for a change made a few times a year); encryption of the artifact beyond
    GitHub's own; a wrapper for the workstation.

## Approach

### Phase 1 — This repository

- [ ] **1.1 `source_commit`.** RED: `tests/test_deployment_pins.py` asserts that `variables.tf`
    declares it without a default, that its pattern accepts 40 hex digits and refuses a short one,
    and that the consumer's `description` contains it; none exists today. GREEN: the variable and
    the attribute. `terraform validate` passes.
- [ ] **1.2 The IAM check.** RED: `tests/test_check_plan.py` with synthetic plan JSON: an image change
    exits 0; a created, changed, replaced or deleted `aws_iam_role_policy` exits 1 and is named;
    an IAM resource without a change passes; a file that is not a plan exits 2. The module does
    not exist today. GREEN: the function and its command line.

### Phase 2 — The acquisition repository (its own plan and review)

- [ ] **2.1 Roles (operator, needs the owner's approval, $0).** The reader and the applier.
    Validation: IAM's policy simulator denies the applier `iam:PutRolePolicy` and
    `iam:CreateRole`, and any write to landing.
- [ ] **2.2 Plan workflow.** Validation: a run on the deployed commit and digest shows the consumer's
    description as the only change; a commit outside `main` is refused.
- [ ] **2.3 Apply workflow.** Validation: a failed plan run and a run of another workflow are refused.

### Phase 3 — First use

- [ ] **3.1 First deployment (needs the owner's approval, at most $0.01).** Validation: the
    function's description names the commit, and the next Silver run ends with exit code 0.
- [ ] **3.2 Runbook and architecture page.** "Deploying" names the two workflows and the workstation
    for IAM changes and emergencies: a clean checkout of `main`, no git-ignored `*override.tf`
    file (`git status` does not list them and Terraform loads them), a saved plan. The
    architecture page no longer says that every apply is by hand.

## Files

- **Create:** `dev/tools/check_plan.py` — refuses a plan that changes IAM.
- **Change:** `infra/silver/variables.tf`, `infra/silver/queue.tf` — `source_commit`;
    `docs/silver-rebuild.md`, `docs/architecture.html` — how a deployment runs.
- **Tests:** `tests/test_deployment_pins.py`, `tests/test_check_plan.py`.

## Test strategy

- **Unit:** the pattern, and the check on small synthetic plans.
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
- [ ] The applying role has no IAM write action, and a plan that changes IAM is refused in CI.
- [ ] Every behavior was implemented test-first and focused plus affected suites pass
- [ ] Configured lint, format, Terraform, leak-guard and workflow checks pass
- [ ] No speculative scope, secrets, personal data, or generated clutter is introduced

## Open questions & risks

Decided by the owner on 2026-12-26: IAM changes stay on the workstation, as designed. The
alternative was an applying role that writes IAM under a permissions boundary: no manual case left,
about four more hours and the most powerful standing role in the account.

- **Risk:** the check misses a resource type that grants rights without being `aws_iam_*`, such as a
    queue policy. — *Mitigation:* the applier's permissions name this stack's resources only; the
    plan is read before it is applied.

## Progress log

- **2026-12-25** — Plan created after the review of FEATURE-019 (H1) and the owner's decision to
    apply from CI.
- **2026-12-26** — The owner confirmed that IAM changes stay on the workstation; no question is open.
