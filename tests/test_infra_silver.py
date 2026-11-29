"""The Silver stack's Terraform, read as text: the values the runbook and the alarms rely on.

No terraform binary and no AWS: CI's terraform-validate job checks the syntax, these tests check
the few values whose meaning is a decision (FEATURE-016).
"""

import re
import unittest
from pathlib import Path

INFRA = Path(__file__).resolve().parents[1] / "infra" / "silver"


def block(file_name: str, header: str) -> str:
    """The block that opens with ``header {`` in ``infra/silver/<file_name>``, braces included.

    ``header`` is the block's head as written, e.g. ``resource "aws_sqs_queue" "silver"`` or
    ``variable "region"``. The block ends at the brace that balances its opening one;
    interpolations (``${...}``) are balanced, so they need no special care.
    """
    text = (INFRA / file_name).read_text(encoding="utf-8")
    opening = re.search(rf"^{re.escape(header)} \{{", text, re.MULTILINE)
    if opening is None:
        raise AssertionError(f"no block {header} in infra/silver/{file_name}")
    depth = 0
    for position in range(opening.end() - 1, len(text)):
        depth += {"{": 1, "}": -1}.get(text[position], 0)
        if depth == 0:
            return text[opening.start() : position + 1]
    raise AssertionError(f"the block {header} in infra/silver/{file_name} is not closed")


def setting(text: str, name: str) -> str:
    """The value of the top-level ``name = value`` line of a block, as written."""
    match = re.search(rf"^\s*{re.escape(name)}\s*=\s*(.+?)\s*$", text, re.MULTILINE)
    if match is None:
        raise AssertionError(f"no setting {name} in:\n{text}")
    return match.group(1)


class TestBlockHelper(unittest.TestCase):
    def test_it_cuts_a_named_block(self) -> None:
        found = block("ecs.tf", 'resource "aws_ecs_cluster" "silver"')

        self.assertTrue(found.startswith('resource "aws_ecs_cluster" "silver" {'))
        self.assertTrue(found.endswith("}"))
        self.assertEqual(found.count("{"), found.count("}"))

    def test_an_absent_block_fails_naming_it(self) -> None:
        with self.assertRaisesRegex(AssertionError, 'aws_ecs_cluster" "absent'):
            block("ecs.tf", 'resource "aws_ecs_cluster" "absent"')


class TestLogs(unittest.TestCase):
    def test_the_silver_tasks_log_is_kept_90_days(self) -> None:
        log_group = block("ecs.tf", 'resource "aws_cloudwatch_log_group" "silver"')

        self.assertEqual("90", setting(log_group, "retention_in_days"))


if __name__ == "__main__":
    unittest.main()
