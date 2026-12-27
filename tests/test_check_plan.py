"""The check of a Terraform plan: CI may change the task definitions and the consumer only."""

import json
import tempfile
import unittest
from pathlib import Path

from dev.tools.check_plan import main, refused_changes

# Stands for an account value: whatever the check prints, it is never a value of the plan.
MARKER = "invented-account-value"

TASK_DEFINITION = "aws_ecs_task_definition"
FUNCTION = "aws_lambda_function"
MAPPING = "aws_lambda_event_source_mapping"


def change(resource_type: str, *actions: str, mode: str = "managed") -> dict[str, object]:
    """Return one entry of ``resource_changes`` as ``terraform show -json`` writes it."""
    return {
        "address": f"{resource_type}.example",
        "mode": mode,
        "type": resource_type,
        "change": {
            "actions": list(actions),
            "before": {"value": MARKER},
            "after": {"value": MARKER},
        },
    }


def plan(*changes: dict[str, object]) -> dict[str, object]:
    return {"format_version": "1.2", "resource_changes": list(changes)}


class TestRefusedChanges(unittest.TestCase):
    def test_a_new_image_is_accepted(self) -> None:
        self.assertEqual(
            [],
            refused_changes(
                plan(
                    change(TASK_DEFINITION, "delete", "create"),
                    change(TASK_DEFINITION, "create", "delete"),
                    change(FUNCTION, "update"),
                )
            ),
        )

    def test_a_turned_consumer_switch_and_new_tags_are_accepted(self) -> None:
        self.assertEqual(
            [],
            refused_changes(plan(change(MAPPING, "update"), change(TASK_DEFINITION, "update"))),
        )

    def test_what_does_not_change_is_accepted_whatever_it_is(self) -> None:
        self.assertEqual(
            [],
            refused_changes(
                plan(
                    change("aws_iam_role_policy", "no-op"),
                    change("aws_iam_policy_document", "read", mode="data"),
                )
            ),
        )

    def test_every_other_type_is_refused_and_named(self) -> None:
        for resource_type in (
            "aws_iam_role_policy",
            "aws_sqs_queue_policy",
            "aws_cloudwatch_event_rule",
            "aws_scheduler_schedule",
            "aws_cloudwatch_metric_alarm",
        ):
            for actions in (["create"], ["update"], ["delete"], ["delete", "create"], ["forget"]):
                with self.subTest(type=resource_type, actions=actions):
                    self.assertEqual(
                        [f"{resource_type}.example: {', '.join(actions)}"],
                        refused_changes(plan(change(resource_type, *actions))),
                    )

    def test_the_consumer_is_changed_in_place_only(self) -> None:
        for resource_type in (FUNCTION, MAPPING):
            for actions in (["create"], ["delete"], ["delete", "create"]):
                with self.subTest(type=resource_type, actions=actions):
                    self.assertEqual(1, len(refused_changes(plan(change(resource_type, *actions)))))

    def test_a_task_definition_is_neither_added_nor_dropped(self) -> None:
        for action in ("create", "delete"):
            with self.subTest(action=action):
                self.assertEqual(1, len(refused_changes(plan(change(TASK_DEFINITION, action)))))


class TestMain(unittest.TestCase):
    def run_main(self, content: str) -> tuple[int, str]:
        """Run the command on a file with ``content``; return exit status and output."""
        lines: list[str] = []
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text(content, encoding="utf-8")
            status = main([str(path)], out=lines.append)
        return status, "\n".join(lines)

    def test_an_accepted_plan_exits_0(self) -> None:
        status, output = self.run_main(json.dumps(plan(change(FUNCTION, "update"))))

        self.assertEqual(0, status)
        self.assertNotIn(MARKER, output)

    def test_a_refused_plan_exits_1_and_names_only_the_refused_resources(self) -> None:
        status, output = self.run_main(
            json.dumps(plan(change(FUNCTION, "update"), change("aws_iam_role_policy", "update")))
        )

        self.assertEqual(1, status)
        self.assertIn("aws_iam_role_policy.example: update", output)
        self.assertNotIn(FUNCTION, output)
        self.assertNotIn(MARKER, output)

    def test_what_is_no_plan_exits_2(self) -> None:
        for content in (
            "",
            MARKER,
            "[]",
            "{}",
            '{"format_version": "1.2"}',
            '{"resource_changes": []}',
            json.dumps({"format_version": "1.2", "resource_changes": [{"address": MARKER}]}),
        ):
            with self.subTest(content=content):
                status, output = self.run_main(content)

                self.assertEqual(2, status)
                self.assertNotIn(MARKER, output)

    def test_a_missing_file_exits_2(self) -> None:
        self.assertEqual(2, main(["does-not-exist.json"], out=lambda _line: None))


if __name__ == "__main__":
    unittest.main()
