# Review — FEATURE-025: One AWS tag convention, and the budget leaves the Silver stack

**Reviewer:** `reviewer` · **Date:** 2026-12-05 · **Plan:** [FEATURE-025](../plans/FEATURE-025-tag-convention.md)
**Verdict:** ✅ Approved

## Summary

The plan is feasible as written: the new default tags change every resource in place, and the
`removed` blocks hand the budget and both cost-allocation activations over without a destroy,
both reproduced against the deployed state. One documentation correction (M1) is carried into the
technical plan; nothing blocks implementation.

## Evidence checked

- **Plan and dependencies:** `dev/plans/FEATURE-025-tag-convention.md` (updated 2026-12-05 with
    the order agreed with the account-wide repository); FEATURE-016 deployed 2026-12-01
    (`infra/silver/budget.tf`, `variables.tf:118-134`).
- **Code, tests, data, and configuration:**
    - `infra/silver/providers.tf:13-19`: three default tags, `project`, `layer`, `managed_by`.
    - `infra/silver/budget.tf`: `aws_budgets_budget.platform` and
        `aws_ce_cost_allocation_tag.budget` (`for_each`, instances `Project` and `project`).
    - `infra/silver/alerts.tf:11`: `var.alert_email` is still needed by the SNS subscription;
        the budget's two notifications are its only other use.
    - `tests/test_infra_silver.py:187-238` (`TestBudget`): four tests that pin the resources
        and both variables; the `block()` helper cuts labelled blocks only, so a `removed`
        block needs a regular expression over the file.
    - `docs/silver-rebuild.md:713-715, 741-742, 753-754, 818`: Tags bullet, two settings rows,
        the Cost Explorer sentence, the budget row of the alarm table.
        `docs/architecture.html:1173` says a tag-filtered budget mails; that stays true.
    - Terraform v1.14.6 (`removed` with `lifecycle { destroy = false }` needs 1.7).
- **Evidence reviewed:**
    - The architect's spike (2026-12-03), new default tags only: `0 to add, 36 to change,
        0 to destroy`.
    - Reproduced and extended on 2026-12-05 on a scratch copy of `infra/silver` against the
        deployed state: new default tags, `budget.tf` replaced by the two `removed` blocks,
        both variables deleted from `variables.tf` and the variables file. Result:
        `0 to add, 33 to change, 0 to destroy`; `aws_budgets_budget.platform`,
        `aws_ce_cost_allocation_tag.budget["Project"]` and `["project"]` each "will no longer be
        managed by Terraform, but will not be destroyed". The scratch run ended with an
        `archive_file` error because the copy sat outside the repository (the consumer's
        archive reads `../../src`); the plan's resource changes were complete before it. The
        copy and its variables file were deleted.
    - What it does not prove: the apply itself; it is the plan the operator checks in 2.1.
- **Unverified assumptions:** none beyond the apply.

## Gate result

| Gate | Result | Evidence / required action |
| --- | --- | --- |
| Outcome and scope are measurable and bounded | Pass | Five tags, two `removed` blocks, two variables gone |
| Repository and dependency assumptions match reality | Pass | Paths and line numbers above |
| Supporting evidence is reproducible and sufficient | Pass | Both plans reproduced against the deployed state |
| Design is the simplest adequate option | Pass | Literals in the provider; `removed` instead of `state rm` |
| TDD slices and validation commands are executable | Pass | Text tests with the existing helpers; commands exist |
| Data integrity, data sourcing, privacy, and security are addressed | Pass | M1 keeps the private repository's name out of tracked files |
| Operations, recovery, migration, and cost are addressed | Pass | No destroy; order agreed; $0 |

## Strengths

- The budget leaves this stack through `removed` blocks in code, reviewed like any change,
    instead of a hand-run `terraform state rm`.
- The plan names the one dangerous action, an apply of the old `budget.tf`, and forbids it.

## Findings

### 🟡 M1 — The runbook must not name the account-wide repository

- **Problem:** task 1.3 has the runbook name the account-wide repository as the budget's owner.
    That repository is private.
- **Evidence:** CLAUDE.md, "Data Sourcing and Publication": this repository is public; the
    owner's rule keeps private repositories' names out of tracked files.
- **Impact:** a private repository's name in a public runbook.
- **Recommendation:** the runbook says "the owner's private repository for account-wide
    resources", without a name; the same in the implementation note and commit messages.
- **Disposition required:** fixed in the technical plan (task 1.3 criterion and notes).

### 🟢 L1 — Delete the `removed` blocks later

- **Evidence:** once applied, the blocks do nothing; Terraform accepts them as long as the
    addresses are absent from state.
- **Suggestion:** the next feature that changes `infra/silver` may delete `budget.tf`.
- **Benefit:** one file less; safe to skip.

## Alternatives considered

- **`terraform state rm` by hand** — no code change. Trade-off: invisible in review and history,
    and an apply of the unchanged `budget.tf` afterwards would recreate a second budget. Verdict:
    stick with `removed`.

## Risks

| Risk | Likelihood | Impact | Mitigation | Owner / signal |
| --- | --- | --- | --- | --- |
| An apply with the old `budget.tf` resets the filter | Low | Med | No apply of `infra/silver` before 2.1 | Operator; the plan shows a budget change |
| No state owns the budget between 2.1 and the import | Med | Low | `removed` leaves it in AWS; the import follows | Owner; the account-wide plan shows 4 imports |
| A task started before 2.1 keeps the old tags | High | Low | Tasks run minutes; the next one carries the new tags | Operator; `describe-tasks --include TAGS` |

## Effort check

- **Plan estimate:** S (~3h)
- **Reviewer estimate:** S (~2.5h) — confidence High
- **Why it differs / hidden complexity:** none; the deployment was rehearsed.

## Reuse & conflicts

- **Reuse:** `tests/test_infra_silver.py` helpers `block()` and `setting()`.
- **Conflict / coordinate with:** FEATURE-016 tasks 4.2 to 4.4 (records and the cost statement)
    touch `docs/silver-rebuild.md` and its implementation note; FEATURE-016's open 4.2 record
    should state that the budget's filter changed hands. No open branch touches `infra/silver`.

## Technical-plan readiness

- **Artifact:** `dev/plans/technical/FEATURE-025-technical-plan.yaml`
- **Tasks:** 4; dependency graph and critical path verified yes
- **TDD contract:** RED failures and commands verified yes
- **File boundaries:** create/modify paths contained in allowed files; overlaps absent yes
- **Git workflow:** base, integration, task ancestry, and publish policy unambiguous yes
- **Required checks:** `python-lint-and-test`, `terraform-validate`, `workflow-consistency`

## Approval criteria

- **Blockers (must fix):** none
- **Required dispositions:** M1 fixed in the technical plan
- **Optional:** L1
- **Accepted residual risk:** the gap between 2.1 and the account-wide import
- **Technical plan:** emitted

## Next step

Run `/implementer FEATURE-025`.
