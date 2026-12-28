"""Refuse a Terraform plan that changes more than CI may (FEATURE-028).

Usage: ``terraform show -json tfplan > plan.json && python dev/tools/check_plan.py plan.json``

CI deploys images and the consumer. Whatever else a plan changes, IAM above all, is applied from a
workstation. The exit status is 0 for an accepted plan, 1 for a refused one and 2 for a file that
is not a plan. Only addresses and actions are printed: a plan holds account values in clear.
"""

import json
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

IN_PLACE = ("update",)
REPLACEMENTS = (("delete", "create"), ("create", "delete"))

# What the applying role may write. A new image replaces a task definition; the consumer and its
# queue mapping only ever change in place.
ALLOWED_CHANGES: Mapping[str, tuple[tuple[str, ...], ...]] = {
    "aws_ecs_task_definition": (IN_PLACE, *REPLACEMENTS),
    "aws_lambda_function": (IN_PLACE,),
    "aws_lambda_event_source_mapping": (IN_PLACE,),
}


def refused_changes(plan: Mapping[str, Any]) -> list[str]:
    """Return ``address: actions`` of every managed change CI may not make.

    ``plan`` is the parsed output of ``terraform show -json`` for a plan file.
    """
    refused = []
    for resource in plan["resource_changes"]:
        actions = tuple(resource["change"]["actions"])
        if resource["mode"] == "data" or actions == ("no-op",):
            continue
        if actions not in ALLOWED_CHANGES.get(resource["type"], ()):
            refused.append(f"{resource['address']}: {', '.join(actions)}")
    return refused


def main(arguments: list[str], *, out: Callable[[str], None] = print) -> int:
    """Check the plan file named by the one argument; return the exit status."""
    if len(arguments) != 1:
        out("usage: check_plan.py <output of terraform show -json>")
        return 2
    try:
        plan = json.loads(Path(arguments[0]).read_text(encoding="utf-8"))
        # A state file has a format_version too, but no resource_changes.
        plan["format_version"]
        refused = refused_changes(plan)
    except (OSError, ValueError, KeyError, TypeError) as error:
        # The type only: the message of a KeyError or a decoding error may quote the file.
        out(f"not a Terraform plan in JSON ({type(error).__name__})")
        return 2
    for line in refused:
        out(line)
    if refused:
        out(f"{len(refused)} change(s) CI may not make: apply this plan from a workstation.")
        return 1
    out("The plan changes only what CI may change.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
