# FEATURE-028 — Apply from CI: implementation notes

**Plan:** [FEATURE-028](../FEATURE-028-apply-from-ci.md) ·
**Technical plan:** [YAML](../technical/FEATURE-028-technical-plan.yaml)

## This repository (tasks 1.1 to 1.4)

`dev/tools/check_plan.py` was run on 2026-12-27 on three plans of this branch against the live state,
read-only and without a lock; nothing was applied and the plan files were deleted.

| Plan | Changes | Check |
|---|---|---|
| New image, `source_commit` | both task definitions, the consumer | exit 0 |
| The same with `consumer_enabled=false` | also the event source mapping | exit 0 |
| The same with `trigger_enabled` turned | also the event rule and the queue policy | exit 1, names both |

None of them plans a change of IAM; before task 1.1 each planned the consumer's policy.

- A task definition that is only created or only deleted is refused as well: a new image replaces it,
    and a new or dropped component comes with IAM anyway.
- A `silver_image` left in a tfvars file does no harm, the argument wins; it is still best removed.

## Open

Phase 2, the roles and workflows, needs its own plan in the acquisition repository. Tasks 3.1 and
3.2 follow it, after one apply from the workstation that brings tasks 1.1, 1.2 and 1.4 to AWS. Only a definition already applied with `skip_destroy` is kept when CI
replaces it.
