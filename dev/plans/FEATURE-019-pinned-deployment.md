# FEATURE-019 — Pinned deployment: every input by content, every switch a variable

**Status:** 🟡 In progress · **Effort:** M (~6h) · **Priority:** Medium
**Branch root:** `feature/pinned-deployment` · **Created:** 2026-11-22 · **Updated:** 2026-12-26

> Authored by `architect`. Reviewed by `reviewer` (see `dev/reviews/REVIEW-FEATURE-019.md`).
> Implemented by `implementer` from `dev/plans/technical/FEATURE-019-technical-plan.yaml`.

## Objective

What runs in AWS is identified by content, not by a name that can be moved: the image by digest,
the build's actions by commit, the base image and every Python package by exact version. Every
switch the runbook turns is a Terraform variable, and a backfill is rehearsed in the image it will
run in. The feature costs nothing a month.

## Context

- **Current state:**
    - One variable names the image of both task definitions (`infra/silver/ecs.tf:188`,
        `infra/silver/labels.tf:113`). Its validation accepts a commit tag of 7 to 40 hex digits
        or a digest (`infra/silver/variables.tf:22`); the runbook tells the operator to set the
        tag (`docs/silver-rebuild.md:680`).
    - The image workflow pushes the tags `<commit>` and `latest` on every push to `main`
        (`.github/workflows/image.yml:52`); a second run on the same commit moves the tag.
    - The base image is the floating `python:3.12-slim` (`Dockerfile:6`) while CI runs 3.12.12.
        `requirements.txt` pins four packages exactly; what they pull in is resolved at build
        time (`Dockerfile:18`, `.github/workflows/ci.yml:33`).
    - `tests/test_tooling_pins.py` pins the ruff version, the commands CI must run and the runner
        image of `ci.yml`. It reads no `uses:` line, no Dockerfile and not `image.yml`.
    - `handoff/` is untracked and not ignored: `git status` lists it and `.gitignore` has no
        entry, so `git add -A` stages it and only the leak guard stands in the way
        (`dev/tools/check_leaks.py:59`).
    - Deployment is `terraform plan` and `apply` by hand (`docs/silver-rebuild.md:706`). The
        queue consumer's zip is built at plan time from the file in the working tree
        (`infra/silver/queue.tf:53`). CI validates offline only (`.github/workflows/ci.yml:72`).
- **Problem:** a tag, a major version and a floating base image let the deployed bytes change
    under an unchanged configuration. The backfill procedure turns a Terraform-managed attribute
    by CLI, so an apply in between turns it back. That an apply uploads whatever `consumer.py`
    the checkout holds is FEATURE-028's problem.
- **Corrections to the review, checked in the code:**
    - Four third-party actions are pinned to a major tag, not three (`image.yml:32`, `:40`,
        `:47`, `ci.yml:68`); with GitHub's own two there are eight `uses:` lines.
    - This repository has one Lambda, not two (`infra/silver/queue.tf:138`).
    - Exactly one procedure toggles by CLI: the backfill disables and enables the event source
        mapping (`docs/silver-rebuild.md:727`, `:739`) although `consumer_enabled` exists for it
        (`infra/silver/variables.tf:55`, `infra/silver/queue.tf:172`); the rollback section
        allows the same (`:846`). Every other switch is already a variable (`:584`, `:714`,
        `:777`), and the remaining CLI steps touch nothing Terraform manages.
    - A plan file is already used for the first deployment (`:709`); later steps say "apply".
    - Backfill and rollback have written procedures (`:717`, `:844`), and the equality check
        already runs a local backfill of the same landing (`:749`). What is missing is a
        rehearsal before the production run. The names are literals, as the review says
        (`infra/silver/ecs.tf:21`, `infra/silver/main.tf:5`, `src/silver/rebuild.py:42`).
- **Constraints:** the repository is public and holds no AWS credential (`image.yml:3`); its
    Actions logs are public too. One operator, few deployments a month, a bill under $1.

## Scope

- **In scope:** digest-only image reference; actions by commit SHA; base image by digest; a lock
    of transitive versions; Dependabot for actions and base image; `handoff/` ignored; the
    backfill switch as a variable; a local rehearsal in the image about to be deployed; the
    runbook.
- **Out of scope:** who applies and from which commit (FEATURE-028); a second environment and
    hashes in the lock (decided against, see below); a push job that alone holds
    `packages: write` (`image.yml:16`; fork pull requests get a read-only token, and after task
    1.2 the code that sees the token is fixed); generic leak-guard rules; alarms for a switch
    left off (FEATURE-016); the acquisition repository's half of A5 (planned there).
- **Users / consumers:** the operator who deploys; readers of the public repository.

## Dependencies

- **Needs:** nothing for Phase 1 and task 2.1. Task 2.2 needs the weekly walk that FEATURE-016 task
    4.4 measures to have ended, and is the same apply as FEATURE-018 task 3.1.
- **Unblocks:** FEATURE-028 (the workflow is told a digest and pins its own actions);
    FEATURE-021 — its move to landing v4 is a new image plus a backfill, the first change that is
    rehearsed this way.

## Open assumptions

- **Assumption:** Fargate pulls the public image by its index digest. — **Evidence:** the commit
    tag the task runs today already resolves to an image index, and Docker pulls the published
    image by that digest (review, 2026-12-25); not yet run on Fargate. — **If wrong:** the task
    fails to start, the failure mail follows, no table is touched; the platform manifest's digest
    or the previous image restores it.

Settled by the review of 2026-12-25: `pip freeze` in the pinned base image is a complete lock
(43 packages, the same on arm64 and amd64), and the image runs a backfill of synthetic landing
against a SQLite catalog with 2 GB of memory.

## Design

- **Primary approach:** pin by content and let tests keep the pins. No production code changes.
    - **Image.** The validation accepts `...-silver@sha256:<64 hex>` only. The workflow stops
        pushing `latest`, which nothing reads, and writes commit and digest to the job summary
        for the operator to copy. The commit tag stays for looking an image up.
    - **Build inputs.** Actions by commit, the base image by digest. The base image keeps the
        Python that production runs today, 3.12.16, so `.python-version` rises to it: pinning the
        image to 3.12.12 would take four patch releases out of production. `constraints.txt` is
        the output of `pip freeze` in that base image after installing `requirements.txt`; the
        Dockerfile and CI install with `-c constraints.txt`, and the image build compares
        `pip freeze` with the file, so a bumped package without a new lock fails its pull request.
    - **Renewal.** Dependabot opens one grouped pull request a month for the actions and one for
        the base image, never for a new minor or major Python. A new patch release turns red until
        `.python-version` names it too, which the runbook says. Python packages stay by hand,
        because the lock is regenerated in the image.
    - **Switches.** The backfill is planned with `-var consumer_enabled=false`; the plan after
        it, without the argument, turns the consumer on again. No file edit can be forgotten.
    - **Rehearsal.** Before a backfill or an image with a rule change is applied, the operator
        runs that image by digest on a laptop: synced landing mounted, a SQLite catalog, the
        task's 2 GB as memory limit, `--mode backfill`, and compares counts with the current
        tables. It is the equality check, moved in front of the deployment.
- **Boundaries and data flow:** unchanged. No rule, table or contract is touched.
- **Contracts and invariants:** `silver_image` is a digest. No `transformation_version` changes
    and no backfill is needed: nothing a rule writes changes.
- **OOP / SOLID:** none; there is no new code beside tests.
- **Patterns:** None.
- **Deliberately rejected complexity:** `terraform test` with a mocked provider (a new harness
    for one pattern a Python test can read from `variables.tf`); a lock tool and hashes.

## Approach

### Phase 1 — Pins (ships on its own)

- [x] **1.1 `handoff/` is ignored.** RED: `tests/test_tooling_pins.py` asserts that
    `git check-ignore -q handoff/probe` exits 0; it exits 1 today. GREEN: `/handoff/` in
    `.gitignore`. The leak guard then stops reading the directory, which is correct: it can no
    longer be staged by accident.
- [x] **1.2 Actions by commit.** RED (same module, as 1.3 and 1.4): every `uses:` in `ci.yml`
    and `image.yml` ends in `@<40 hex>`; all eight fail today. GREEN: the commit each current
    tag points to, with the release as a trailing comment.
- [x] **1.3 Base image by digest.** RED: the `FROM` line is `python:<version>-slim@sha256:<64
    hex>` with the version of `.python-version`; today it has neither. GREEN: `.python-version`
    becomes 3.12.16, the version production runs, and the `FROM` line names the index digest of
    that tag, read from the registry. A developer installs 3.12.16 before pulling this change.
- [x] **1.4 Lock of transitive versions.** RED: `constraints.txt` exists, every line is
    `name==version`, the four pins of `requirements.txt` appear with the same version, and the
    Dockerfile and `ci.yml` install with `-c constraints.txt`; the file is missing today.
    GREEN: generate it in the base image of 1.3, allow it in `.dockerignore`, add the `-c`
    argument twice, and add the build step that compares `pip freeze` with the file. Validation:
    `docker build .` passes, and fails after one line of the lock is removed.
- [x] **1.5 The image by digest only.** RED: `tests/test_deployment_pins.py` reads the
    validation pattern of `silver_image` from `variables.tf` and asserts that it accepts a
    digest reference and refuses a 40-digit tag and `latest`; the tag is accepted today. A
    second assertion: `image.yml` pushes no `latest` and writes the digest to the job summary.
    GREEN: the pattern, the variable's description, the workflow's tags, summary step and header
    comment; the runbook's image bullet and settings row ("Running in AWS",
    "Settings") say digest and how to look one up for a commit already built. `terraform validate` passes.
- [x] **1.6 Dependabot.** RED (`tests/test_tooling_pins.py`): `.github/dependabot.yml` names the
    ecosystems `github-actions` and `docker`, both monthly and grouped, and ignores minor and
    major updates of `python`; the file is missing today. GREEN: the file, and a paragraph in the
    runbook on renewing the pins: a patch release needs `.python-version`, and a new lock if the
    comparison fails, in the same pull request.

### Phase 2 — Switches, rehearsal and the first deployment by digest

- [x] **2.1 Runbook.** RED: `tests/test_deployment_pins.py` asserts that
    `docs/silver-rebuild.md` names no `update-event-source-mapping`, `disable-rule`,
    `enable-rule` or `update-schedule`; the first is there today. GREEN: the backfill and rollback
    sections plan with `-var consumer_enabled=false` to a file and apply that file; every apply in
    the runbook is of a saved plan; a section "Rehearsing in the image", written after running it
    once on synthetic landing.
- [ ] **2.2 Deploy by digest (operator, needs the owner's approval, at most $0.01).** Not before
    the walk of FEATURE-016 task 4.4 has ended; one apply together with FEATURE-018 task 3.1.
    Copy the reference from the image run's summary into the git-ignored tfvars, plan to a file,
    read it (two task definitions, the consumer's environment), apply. Validation: the next Silver
    task stops with exit code 0 and its description shows the digest. Roll back by setting the
    previous image's digest.

## Files

- **Create:** `constraints.txt` — exact versions of everything `requirements.txt` installs;
    `.github/dependabot.yml` — who renews the pins.
- **Change:** `.gitignore`, `.dockerignore`, `.python-version`, `Dockerfile`,
    `.github/workflows/ci.yml`, `.github/workflows/image.yml` — the pins;
    `infra/silver/variables.tf` — digest-only pattern; `docs/silver-rebuild.md` — image, switches,
    rehearsal, renewal.
- **Tests:** `tests/test_tooling_pins.py` (build inputs, ignore rule, Dependabot),
    `tests/test_deployment_pins.py` (Terraform pattern, workflow tags, runbook).

## Test strategy

- **Unit:** text-level pins in the style of `tests/test_tooling_pins.py`; the pattern is
    read from `variables.tf` and applied to accepted and refused examples. Synthetic strings
    only, no real digest.
- **Integration:** `docker build .` in the image workflow on every pull request, which now also
    proves the lock complete.
- **Retries / idempotency / evolution:** a second plan with the same digest shows no change.
- **Configured quality checks:** `python -m unittest discover -s tests -t . -v`,
    `ruff check src tests dev`, `ruff format --check src tests dev`,
    `python dev/tools/check_leaks.py`, `python dev/tools/validate_workflow.py`,
    `terraform -chdir=infra/silver fmt -check` and `validate`.
- **Manual:** task 2.2; one rehearsal on synthetic landing in task 2.1.

## Operational and compliance impact

- **Data sourcing / legal:** N/A.
- **Privacy / security:** the image's supply chain is fixed by content, and the token that may
    publish packages is seen only by pinned code. `handoff/` cannot be staged by accident. No
    credential enters the repository.
- **Observability:** the task description shows the image digest. Drift is seen at the next
    plan, not before.
- **Failure and recovery:** a wrong digest fails at task start and touches no table; the
    previous digest restores it.
- **Migration / compatibility:** the operator's tfvars move from tag to digest once (task 2.2);
    from the merge of task 1.5 until then a plan is refused with the validation's message, so
    another apply in between sets the digest of the deployed image first.

## Estimated monthly cloud cost

$0/month — no resources added or changed; two task definitions get a new revision. Rehearsing in a
second namespace of the account would cost under $0.01 a month, a second instance of the stack up
to about $1.40. The registry is free for a public image.

## Success criteria

- [ ] Both task definitions name the image by digest, and a tag is refused by validation.
- [ ] No `uses:` line, base image or installed package can change without a commit, and
    `git status` no longer lists `handoff/`.
- [ ] Dependabot is configured for the actions and the base image, monthly and grouped.
- [ ] The runbook turns no Terraform-managed attribute by CLI and applies only saved plans.
- [ ] Every behavior was implemented test-first and focused plus affected suites pass
- [ ] Configured lint, format, Terraform, leak-guard and workflow checks pass
- [ ] No speculative scope, secrets, personal data, or generated clutter is introduced

## Open questions & risks

Decided by the owner on 2026-12-25: apply from CI, planned as FEATURE-028; rehearse locally in the
image; Dependabot renews the pins; no hashes in the lock.

- **Risk:** a rehearsal on a laptop does not show the memory a backfill of the real landing needs on
    Fargate. — *Mitigation:* compare with `peak_rss_mib` in the run line of the last backfill.

## Progress log

- **2026-11-22** — Plan created from the architecture review of 2026-11-22 (items A5 public
    half, A7, E first and second bullet), each claim checked against the code.
- **2026-12-10** — FEATURE-017 removes the labeller's event rule and target (review L2): the
    consumer starts the labeller and names its task definition in its environment
    (`LABELLER_TASK_DEFINITION`, empty while the labeller is disabled). Read the labeller's
    definition there, not from a target.
- **2026-12-25** — Revised after the review (H1, M1 to M3, L1): the deployment from a commit moved to
    FEATURE-028, because the owner chose to apply from CI; the base image keeps Python 3.12.16;
    Dependabot became task 1.6; the first deployment by digest waits for FEATURE-016 task 4.4.
- **2026-12-26** — Phase 1 and task 2.1 implemented. Task 2.2, the first deployment by digest, is
    open.
