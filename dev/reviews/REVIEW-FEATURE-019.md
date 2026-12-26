# Review — FEATURE-019: Pinned deployment: one commit, one digest, one reviewed plan

**Reviewer:** `reviewer` · **Date:** 2026-12-25 · **Plan:** [FEATURE-019](../plans/FEATURE-019-pinned-deployment.md)
**Verdict:** ✅ Approved (re-review of the reduced plan; the first pass, below, was ⚠️ Changes Recommended)

## Re-review (2026-12-25)

The owner confirmed the split. The revised plan keeps the pins, the rehearsal and the backfill
switch; the apply from CI is FEATURE-028 and gets its own review.

| Finding | Disposition | Where |
| --- | --- | --- |
| H1 | Fixed | Tasks 2.1, 2.2 and 2.4 of the old plan are gone; no task depends on a local command |
| M1 | Fixed | Task 1.3 raises `.python-version` to 3.12.16; the lock is generated in that image |
| M2 | Fixed | Task 2.2 waits for FEATURE-016 task 4.4's walk and is one apply with FEATURE-018 task 3.1 |
| M3 | Fixed | Task 1.6 |
| L1 | Fixed | The technical plan names sections and attributes, not lines |

All gates that failed below pass for the reduced plan. The technical plan has 8 tasks in one chain,
because most of them change the same test module. Effort M (~6h), confidence High. Accepted residual
risk: Fargate has not started a task by digest yet; task 2.2 shows it, and a failure touches no
table.

**Next step:** run `/implementer FEATURE-019`. The sections below are the first pass, unchanged.

## Summary

Phase 1, the pins, is sound: its three open assumptions were tried and hold, with one correction
to the Python version. Phase 2 no longer matches the owner's decision of 2026-12-25 to apply from
CI instead of from a workstation, which changes its architecture, its security boundary and the
repository it lives in. The Architect splits the plan; no technical plan is emitted until then.

## Evidence checked

- **Plan and dependencies:** FEATURE-019, FEATURE-012 (task 4.3 open), FEATURE-016 (task 4.4
  open), FEATURE-018 (task 3.1 open), FEATURE-020 and FEATURE-021; `main` at `fe52107`.
- **Code, tests, data, and configuration:** `Dockerfile`, `.dockerignore`, `.gitignore`, both
  workflows, `tests/test_tooling_pins.py`, `infra/silver/*.tf`, `docs/silver-rebuild.md`,
  `docs/architecture.html`. The eight `uses:` lines, the floating base image, the tag form in the
  validation and the CLI switch of the backfill are as the plan says.
  `git check-ignore -q handoff/probe` exits 1, the RED state of task 1.1.
- **Evidence reviewed:**
    - *Lock:* `pip freeze` in `python:3.12.12-slim`, by index digest, gives the same 43 lines on
      linux/arm64 and linux/amd64. An image built with `-c constraints.txt` and the comparison
      passes; with one line of the lock removed the build fails.
    - *Digest:* the registry answers for the commit tag with an image index that names one
      linux/arm64 image. Docker pulled the published image by that digest.
    - *Rehearsal:* that image, by digest, with 2 GB of memory, no network and a SQLite catalog,
      ran a backfill of the synthetic landing (15 runs, exit 0, peak 871 MiB); the incremental run
      after it found nothing pending. This says nothing about memory on the real landing.
    - *Terraform overrides:* a git-ignored `x_override.tf` changed a variable's default in a plan.
    - *GitHub:* its documentation, read on 2026-12-25, offers required reviewers on the Free, Pro
      and Team plans for public repositories only.
- **Unverified assumptions:** Fargate starting a task by digest. Owner: operator, in task 1.6. A
  failure stops at the image pull and touches no table.

## Gate result

| Gate | Result | Evidence / required action |
| --- | --- | --- |
| Outcome and scope are measurable and bounded | Fail | Phase 2 describes another deployment than the one decided (H1) |
| Repository and dependency assumptions match reality | Fail | The Python version (M1), the order of deployments (M2) |
| Supporting evidence is reproducible and sufficient | Pass | Lock, digest and rehearsal tried, see above |
| Design is the simplest adequate option | Pass | For Phase 1; Phase 2 is open (H1) |
| TDD slices and validation commands are executable | Pass | For Phase 1; the Dependabot task is missing (M3) |
| Data integrity, data sourcing, privacy, and security are addressed | Fail | The role and the logs of an apply from CI are not designed (H1) |
| Operations, recovery, migration, and cost are addressed | Pass | For Phase 1, once M2 is taken in |

## Strengths

- Each pin is kept by a test, and the image build itself proves the lock complete.
- Phase 1 ships on its own and is needed by every way of deploying.
- The rehearsal reuses the published image and the existing command; it adds no code.

## Owner decisions (2026-12-25)

| Question | Decision |
| --- | --- |
| How to deploy | Apply from CI, not the recommended local command |
| Where to rehearse | Locally, in the image |
| Who renews the pins | Dependabot, grouped and monthly |
| Hashes in the lock | No |

## Findings

### 🔴 H1 — Phase 2 is designed for another deployment than the one decided

- **Problem:** tasks 2.1, 2.2 and 2.4 build a guard on a workstation. An apply from CI needs a
  design the plan only names as a rejected alternative.
- **Evidence:** the plan's scope excludes it. This repository's Actions logs are public and a plan
  prints account and bucket names, so the workflow belongs in the private acquisition repository.
  That repository already exchanges an OIDC token for a role, but one that may only push images.
  `infra/silver` holds six IAM roles with their policies, so an applying role must write IAM.
- **Impact:** without a design the Implementer would choose the permissions of the most powerful
  role in the account.
- **Recommendation:** split the feature.
    1. FEATURE-019 keeps Phase 1, the rehearsal, and `consumer_enabled` instead of the CLI switch.
       None of these depends on who applies.
    2. An own plan covers the apply from CI and settles:
        - **Approval.** A private repository has no required reviewers on the Free, Pro and Team
          plans. Simplest adequate form: two manual workflows, one that plans and stores the plan,
          one that applies exactly the plan of a named run.
        - **Permissions.** Two roles, one that reads for the plan and one that applies. The second
          is limited to this stack's names, carries a permissions boundary for the IAM roles it
          writes, and trusts one repository, one branch and one workflow.
        - **Inputs.** A commit of this repository's `main`, checked by the workflow; where the
          values of the git-ignored tfvars live; that a stored plan holds them in clear.
        - **Fallback.** Whether an apply from a workstation remains for emergencies. If it does,
          its check must also refuse git-ignored `*override.tf` files: `git status --porcelain`
          does not list them and Terraform loads them.
        - **`source_commit`,** which the workflow then sets.
- **Owner / verification:** Architect, with the owner's yes to the split; the re-review checks that
  no Phase 2 task depends on the local command.

### 🟡 M1 — Pinning the base image to `.python-version` would downgrade production

- **Problem:** task 1.3 takes the version from `.python-version`, which is 3.12.12.
- **Evidence:** the published image runs Python 3.12.16; `python:3.12-slim` and
  `python:3.12.16-slim` have the same index digest today.
- **Impact:** the pin would take four patch releases, and their fixes, out of production.
- **Recommendation:** raise `.python-version` to 3.12.16 in the same task. The build for CI's
  Ubuntu 24.04 exists. A developer installs it first: pyenv refuses a version it does not have.
- **Disposition required:** fix.

### 🟡 M2 — Task 1.6 must wait for the cost measurement, and can carry FEATURE-018

- **Problem:** the plan lists no dependency on open work.
- **Evidence:** FEATURE-016 task 4.4 measures one full weekly walk on the image now deployed;
  FEATURE-018 task 3.1 deploys a new image after it.
- **Impact:** an earlier deployment spoils the measurement; two in a row are needless work.
- **Recommendation:** task 1.6 runs after FEATURE-016 task 4.4's walk and is the same apply as
  FEATURE-018 task 3.1 if Phase 1 is merged by then. Merging task 1.5 makes a plan with the old
  tag fail, so set the digest in the tfvars before any other apply.
- **Disposition required:** fix.

### 🟡 M3 — The Dependabot task is missing

- **Problem:** the owner chose it; the plan has it only as a question.
- **Evidence:** no `.github/dependabot.yml`. Task 1.3's test ties the base image to
  `.python-version`, which Dependabot does not change.
- **Impact:** a new Python patch release would arrive as a red pull request nobody expects.
- **Recommendation:** add a task with `github-actions` and `docker`, monthly and grouped, minor and
  major Python versions ignored. State in the runbook that a patch release needs
  `.python-version`, and a new lock if the comparison fails, in the same pull request.
- **Disposition required:** fix.

### 🟢 L1 — References have moved

- **Evidence:** the image is at `labels.tf:127`, the validation at `variables.tf:33`, the backfill
  switch at `docs/silver-rebuild.md:819` and `:831`. The labeller is already deployed, so
  FEATURE-012 task 4.3 no longer waits for this plan. The labeller's definition is named in the
  consumer's environment, as the progress log says, not in a target (task 1.6).
- **Suggestion:** name sections instead of lines when the plan is revised.
- **Benefit:** the Implementer does not search.

## Alternatives considered

- **The local command (the plan's recommendation)** — about 3 hours, no role that may write IAM.
  Trade-off: no log of who applied what, and nothing enforces it. Verdict: not chosen by the owner;
  it remains the cheaper fallback if the role's permissions prove too wide.
- **Apply from this public repository** — it would have required reviewers. Trade-off: the plan
  the reviewer has to read would be public. Verdict: rejected.

## Risks

| Risk | Likelihood | Impact | Mitigation | Owner / signal |
| --- | --- | --- | --- | --- |
| The applying role is taken over through a workflow | Low | High | Trust limited to one workflow and branch, permissions boundary, actions by commit | Architect, in the new plan |
| Fargate refuses the digest reference | Low | Low | Set the platform manifest's digest or the previous image | Operator; failure mail |
| A real backfill needs more than the laptop offers | Low | Low | Compare with the run line's `peak_rss_mib` in AWS | Operator |

## Effort check

- **Plan estimate:** M (~9h)
- **Reviewer estimate:** M (~6h) for the reduced FEATURE-019 — confidence High; about 8 to 12 hours
  for the apply from CI — confidence Low
- **Why it differs / hidden complexity:** least privilege for a role that writes IAM takes several
  refused applies to get right.

## Reuse & conflicts

- **Reuse:** the OIDC provider and the token exchange of the acquisition repository.
- **Conflict / coordinate with:** FEATURE-016 task 4.4 and FEATURE-018 task 3.1 (M2).

## Technical-plan readiness

- **Artifact:** withheld
- **Missing:** the split of H1 and the corrections M1 to M3 in the feature plan.

## Approval criteria

- **Blockers (must fix):** H1
- **Required dispositions:** M1, M2 and M3, all to be fixed in the plan
- **Optional:** L1
- **Accepted residual risk:** none
- **Technical plan:** withheld pending re-review

## Next step

The owner confirms the split. The Architect then reduces FEATURE-019, takes in M1 to M3, and writes
the plan for the apply from CI; `/reviewer FEATURE-019` follows and can approve the reduced plan.
