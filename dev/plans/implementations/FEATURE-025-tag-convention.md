# FEATURE-025 — One AWS tag convention: implementation note

**Plan:** [FEATURE-025](../FEATURE-025-tag-convention.md) · **Review:**
[REVIEW-FEATURE-025](../../reviews/REVIEW-FEATURE-025.md) · **Recorded:** 2026-12-07

Counts only; no identifier, bucket or account name appears in this note.

## Deployment (task 2.1)

On 2026-12-06 the merge commit `fe718aa` was applied with the owner's approval, after the
operator deleted `monthly_budget_usd` and `budget_tag_filters` from the git-ignored variables file.

| Check | Result |
|---|---|
| Plan before the apply | 0 to add, 35 to change, 0 to destroy; no replacement |
| Removed from state, not destroyed | `aws_budgets_budget.platform`, `aws_ce_cost_allocation_tag.budget["Project"]`, `["project"]` |
| Other changes in the plan | tags and `tags_all`, and nine policy documents read only at apply |
| Apply | 0 added, 26 changed, 0 destroyed; the nine policies came out unchanged |
| A fresh plan afterwards | no changes |
| This stack's state | holds neither the budget nor an activation |
| The budget in AWS | still exists, now owned by the private repository for account-wide resources |
| Tags of a resource (the Silver queue) | exactly `Project`, `Repository`, `Environment`, `ManagedBy`, `Component` |
| First Silver task after the apply that could be read (2026-12-07, 06:30 CET) | the same five keys, `Project=vlc-housing` |

The account-wide repository had imported the budget and the activations before this apply, so
for a few hours both states held them; this stack never applied the old `budget.tf` in that time.
It keeps the old `project` filter in the budget until 2027-01-01, so December's costs under the
old key stay in the month's budget.

## Deviation from the technical plan

- The Claude API key's parameter, created by hand and only named by this stack, had no tags.
  It was tagged with the convention and `ManagedBy=manual` by one CLI call with the owner's
  approval, and the runbook's section on the key now names that step.
