# FEATURE-019 — Pinned deployment: implementation notes

**Plan:** [FEATURE-019](../FEATURE-019-pinned-deployment.md) ·
**Technical plan:** [YAML](../technical/FEATURE-019-technical-plan.yaml)

## Pins (tasks 1.1 to 1.6)

- Commits and base-image digest were looked up on 2026-12-26 and equal the review's values.
- pyenv 2.6.17 does not know Python 3.12.16. Its build definition from the pyenv repository
    can be given as a file: `pyenv install <path>/3.12.16`.

| Check | Result |
|---|---|
| Test suite on Python 3.12.16, packages from the lock | passes |
| Image build with the lock | passes, Python 3.12.16 |
| Image build with one line of the lock removed | fails, names the package |
| Packages on amd64 (CI) under the lock | the lock's 43 and ruff |
| The runbook's command for a new lock | reproduces `constraints.txt` |
| The runbook's lookup of a digest for a built commit | prints the image index's digest |

## Rehearsal (task 2.1)

Run on 2026-12-26 with the commands of the runbook's "Rehearsing in the image", on synthetic
landing, a synthetic census vintage and an empty answer directory instead of the three synced
prefixes. The image was built locally from this branch, so it was named by tag; pulling and running
the published image by its index digest was proven in the review.

| Check | Result |
|---|---|
| Backfill without a network, 2 GB, inputs read-only | exit 0, 15 runs, peak 534 MiB |
| Row counts against a backfill outside the image | equal for all 14 tables |
| An input that is missing | exit 3, the path is named |

## Deployment (task 2.2)

Open: after the weekly walk that FEATURE-016 task 4.4 measures has ended, in one apply with
FEATURE-018 task 3.1. Until then every plan needs the digest of the deployed image in the tfvars.
