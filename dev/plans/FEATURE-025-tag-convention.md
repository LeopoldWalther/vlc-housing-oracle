# FEATURE-025 — One AWS tag convention, and the budget leaves the Silver stack

**Status:** 🟢 Complete · **Effort:** S (~3h) · **Priority:** Medium
**Branch root:** `feature/tag-convention` · **Created:** 2026-12-03 · **Updated:** 2026-12-07

> Authored by `architect`. Reviewed by `reviewer` (see `dev/reviews/REVIEW-FEATURE-025.md`).
> Implemented by `implementer` from `dev/plans/technical/FEATURE-025-technical-plan.yaml`.

## Objective

Every resource of the Silver stack carries the owner's tag convention of 2026-12-03, shared by all
of the owner's VLC repositories, and the account-wide pieces FEATURE-016 put here, the platform
budget and the activation of cost-allocation tags, are handed to the owner's repository for
account-wide resources without being destroyed on the way.

## Context

- **Current state:**
    - `infra/silver/providers.tf:13-19` sets three default tags on every resource:
        `project = "vlc-housing-oracle"`, `layer = "silver"`, `managed_by = "terraform"`.
        No resource sets its own tags; no `Name` tag exists in the stack.
    - FEATURE-016 added `infra/silver/budget.tf`, deployed 2026-12-01: `aws_budgets_budget.platform`
        with a `TagKeyValue` filter from `var.budget_tag_filters` (`map(string)`), and
        `aws_ce_cost_allocation_tag.budget`, one instance per filter key, today `Project` and
        `project`. `var.monthly_budget_usd` sets the amount. Both variables live in the
        git-ignored variables file.
    - The Silver consumer and the labeller's rule pass the task definition's tags on to every
        task they start (FEATURE-016 task 3.3), so a running task carries whatever the
        definition carries.
    - `tests/test_infra_silver.py` class `TestBudget` pins the budget by reading the `.tf` files
        as text; nothing pins the default tags. `docs/silver-rebuild.md` documents both budget
        variables, the Cost Explorer reads of each plan and the budget's alarm row.
- **Problem:**
    - The owner decided on 2026-12-03 that every VLC repository tags its resources `Project`,
        `Repository`, `Environment`, `ManagedBy` and optionally `Component` (PascalCase,
        case-sensitive), with no other cost or ownership keys. This stack uses three keys that
        the convention retires.
    - A cost-allocation tag's activation is one switch per key for the whole account, and the
        budget spans every VLC repository. Neither belongs to the Silver stack: the owner
        created a private repository for account-wide resources on 2026-12-03, which takes over
        the budget and every activation (including `Environment`, activated by CLI that day and
        managed by no stack).
- **Constraints:** resource names do not change and nothing is replaced or destroyed; every
    apply needs the owner's approval; the repository is public, so the other repositories'
    names and tag values stay out of every tracked file; the other repositories switch on
    their own schedule, and this plan does not touch them.

## Scope

- **In scope:** the five default tags; removing the budget, the activations and their two
    variables from this stack's configuration and state without destroying them in AWS; the
    runbook and the deployment.
- **Out of scope:** the account-wide repository's own code (it imports the budget and the
    activations, adds the transition filter and drops the old filters there); per-resource
    `Component` values; the other repositories' tags.
- **Kept:** `alert_email`, which the alert topic's subscription still needs (`alerts.tf:11`).
- **Users / consumers:** the owner reading cost by tag; the account-wide repository.

## Dependencies

- **Needs:** FEATURE-016 deployed (done 2026-12-01).
- **Order agreed with the account-wide repository on 2026-12-05:** this stack applies first and
    drops the budget and its activations from its state; the account-wide repository then
    applies its four imports (planned there: 4 imports, 0 destroys). Until 2.1, no apply of
    `infra/silver` may run with the old `budget.tf`: it would reset the budget's filter, which
    that repository has already set to `Project=vlc-housing`.
- **Unblocks:** the budget filter `Project=vlc-housing` alone, owned by the account-wide
    repository; this stack's Cost Explorer reads on every plan end.

## Open assumptions

- **Assumption:** changing the default tags updates every resource in place and replaces
    nothing. — **Evidence:** on 2026-12-03 `providers.tf` was edited locally to the five new
    tags and `terraform plan` run against the deployed state, then the file was restored:
    `0 to add, 36 to change, 0 to destroy`. The changes are `tags` and `tags_all` on every
    tagged resource, including both ECS task definitions and the budget; nine IAM, queue and
    topic policies show `(known after apply)` only because their policy documents depend on the
    re-tagged roles. FEATURE-016's apply showed the same pattern, and Terraform left those
    policies untouched. — **If wrong:** the deployment task stops at the plan.
- **Assumption:** a `removed` block with `lifecycle { destroy = false }` (Terraform 1.7+, here
    1.14.6) drops a resource, every `for_each` instance included, from state without a
    destroy. — **Evidence:** Terraform's documented behaviour; unvalidated here. — **If wrong:**
    the plan of 2.1 shows `destroy`, the operator stops and uses `terraform state rm` on the
    three addresses instead.

## Design

- **Primary approach:**
    - `providers.tf` default tags become exactly: `Project = "vlc-housing"`,
        `Repository = "LeopoldWalther/vlc-housing-oracle"`, `Environment = "prod"`,
        `ManagedBy = "terraform"`, `Component = "silver"`. They stay literals in the provider:
        they are not account-specific, and a variable would only invite drift.
    - `budget.tf` is replaced by two `removed` blocks, for `aws_budgets_budget.platform` and
        `aws_ce_cost_allocation_tag.budget`, each with `lifecycle { destroy = false }`, and a
        comment naming where they went. `monthly_budget_usd` and `budget_tag_filters` are
        deleted from `variables.tf`; the operator deletes them from the git-ignored file.
    - The `removed` blocks stay until the next feature that touches `infra/silver`, which may
        delete them once the state no longer holds the addresses.
- **Boundaries and data flow:** Terraform only; no Python, no data, no contract changes.
- **Contracts and invariants:** tag keys and values exactly as the convention; no resource
    name changes; no destroy in AWS; at most one Terraform state owns the budget and each
    activation.
- **OOP / SOLID:** none; configuration only.
- **Patterns:** none.
- **Deliberately rejected complexity:** a tags module shared across repositories; keeping the
    budget here with a `map(list(string))` filter for the transition (the account-wide
    repository holds it instead, where the transition belongs).

## Approach

### Phase 1 — The code

- [x] **1.1 The convention's default tags.** RED: a test reads the provider block and expects
    exactly the five keys with their values and none of `project`, `layer`, `managed_by`; it
    fails on today's tags. GREEN: change `providers.tf`. REFACTOR: a comment names the
    convention and that its keys are case-sensitive; `terraform fmt -check` and `validate`.
- [x] **1.2 The budget leaves the stack.** RED: `TestBudget` becomes a test that `budget.tf`
    holds a `removed` block with `destroy = false` for each of the two resources, no
    `resource` block, and that `variables.tf` declares neither budget variable; it fails on
    today's `budget.tf`. GREEN: rewrite `budget.tf`, delete the two variables. REFACTOR:
    `terraform validate`.
- [x] **1.3 Documentation.** `docs/silver-rebuild.md`: the tag convention in the Tags bullet;
    the two settings rows, the Cost Explorer sentence and the budget row of the alarm table
    removed, with one line naming the account-wide repository as the budget's owner; the
    architecture page if it names the budget. Validation: leak guard and workflow validator.

### Phase 2 — Deployment (operator, with approval)

- [x] **2.1 Apply.** Delete the two budget variables from the git-ignored file, run
    `terraform plan`, check it shows no add, no destroy and no replace, only tag changes, the
    deferred policies and the two `removed` addresses; apply with approval; check one
    resource's tags and that the next Silver task carries `Project=vlc-housing`
    (`aws ecs describe-tasks --include TAGS`). A second plan shows no changes. Record counts
    only in the implementation note. Tell the account-wide repository that the stack carries
    the convention in prod, which ends the `project=vlc-housing-oracle` budget filter there.

## Files

- **Change:** `infra/silver/providers.tf` — the five default tags.
- **Change:** `infra/silver/budget.tf` — two `removed` blocks instead of the resources.
- **Change:** `infra/silver/variables.tf` — `monthly_budget_usd` and `budget_tag_filters` deleted.
- **Change:** `docs/silver-rebuild.md`, possibly `docs/architecture.html` — the convention, the
    budget's new home.
- **Tests:** `tests/test_infra_silver.py` — default tags; the `removed` blocks.
- **Create (2.1):** `dev/plans/implementations/FEATURE-025-tag-convention.md` — the record.

## Test strategy

- **Unit:** text tests over the `.tf` files with the existing `block()` and `setting()`
    helpers: the exact tag map, the absence of retired keys, both `removed` blocks with
    `destroy = false`, no budget resource or variable.
- **Contract / fixtures:** N/A.
- **Integration:** `terraform validate`; the plan of task 2.1 against the deployed state.
- **Retries / idempotency / evolution:** a second plan after 2.1 shows no changes.
- **Configured quality checks:** `python -m unittest discover -s tests -t . -v`,
    `ruff check src tests dev && ruff format --check src tests dev`,
    `terraform -chdir=infra/silver fmt -check && terraform -chdir=infra/silver validate`,
    `python dev/tools/check_leaks.py`, `python dev/tools/validate_workflow.py`.
- **Manual:** the tags of one resource and one task after 2.1; the budget still exists in the
    console after 2.1.

## Operational and compliance impact

- **Data sourcing / legal:** N/A.
- **Privacy / security:** `Repository` names this public repository only. No IAM condition
    reads a tag, so no permission changes.
- **Observability:** the budget's mail keeps coming, now from the account-wide repository's
    budget. The Silver alarms are unchanged.
- **Failure and recovery:** a tag change is reversible by reverting `providers.tf` and applying.
    A budget lost by mistake is recreated by the account-wide repository's apply.
- **Migration / compatibility:** Cost Explorer's history before the switch stays under the old
    keys; the old `project` activation stays active, owned by the account-wide repository.

## Estimated monthly cloud cost

$0/month — no resources added. This stack's plans stop reading the Cost Explorer API, about
$0.02 a plan saved.

- **Cost drivers & cheaper alternatives:** none.
- **External / non-AWS costs:** none.
- **Budget check:** yes.

## Success criteria

- [x] Every resource of the stack carries exactly `Project`, `Repository`, `Environment`,
    `ManagedBy` and `Component` with the convention's values; the plan of 2.1 replaced and
    destroyed nothing
- [x] A Silver task started after 2.1 carries `Project=vlc-housing`
- [x] The budget and both activations still exist after 2.1, and this stack's state holds
    neither
- [x] Every behavior was implemented test-first and focused plus affected suites pass
- [x] Configured lint, format, infrastructure, leak and workflow checks pass
- [x] The runbook describes the convention and where the budget lives
- [x] No speculative scope, secrets, personal data, or generated clutter is introduced

## Open questions & risks

- **Risk:** between 2.1 and the account-wide repository's import no state owns the budget and
    the activations. — *Mitigation:* `removed` leaves them unchanged in AWS; the import follows
    2.1 directly.
- **Risk:** an apply of the old `budget.tf` resets the budget's filter. — *Mitigation:* no
    apply of `infra/silver` before 2.1; 2.1's plan must show the budget only as removed from
    state.

## Progress log

- **2026-12-03** — Plan written after the owner's tag decision; the default-tag change was
    checked with a local plan against the deployed state (in place, nothing replaced). Same
    day: the owner created a repository for account-wide resources, and the budget and the
    cost-allocation activations move there instead of being reshaped here.
- **2026-12-05** — Handoff from the account-wide repository: this stack removes first, its four
    imports follow.
- **2026-12-06** — Implemented and merged; applied to prod with no destroy, the budget and the
    activations dropped from state; the API key's parameter tagged by hand.
- **2026-12-07** — The first readable Silver task after the apply carries `Project=vlc-housing`.
    Complete; see `dev/plans/implementations/FEATURE-025-tag-convention.md`.
