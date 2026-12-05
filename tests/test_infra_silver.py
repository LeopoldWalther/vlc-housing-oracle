"""The Silver stack's Terraform, read as text: the values the runbook and the alarms rely on.

No terraform binary and no AWS: CI's terraform-validate job checks the syntax, these tests check
the few values whose meaning is a decision (FEATURE-016).
"""

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
INFRA = REPO_ROOT / "infra" / "silver"
CONSUMER = REPO_ROOT / "src" / "silver" / "consumer.py"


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


class TestRunTimeLimit(unittest.TestCase):
    def variable(self) -> str:
        try:
            return block("variables.tf", 'variable "run_time_limit_seconds"')
        except AssertionError:
            raise AssertionError("the variable run_time_limit_seconds is not declared") from None

    def test_the_task_passes_the_limit(self) -> None:
        task = block("ecs.tf", 'resource "aws_ecs_task_definition" "silver"')

        self.assertRegex(task, r'"--run-time-limit",\s*tostring\(var\.run_time_limit_seconds\)')

    def test_the_limit_is_1800_seconds_and_positive(self) -> None:
        variable = self.variable()

        self.assertEqual("1800", setting(variable, "default"))
        self.assertRegex(variable, r"condition\s*=\s*var\.run_time_limit_seconds\s*>\s*0")

    def test_a_queued_run_ends_inside_the_consumers_window(self) -> None:
        # The consumer waits for its task up to the Lambda timeout less its margin, and the queue
        # delivers a batch maxReceiveCount times; a run at its limit, plus five minutes to start
        # and stop the task, must end before the batch goes to the dead-letter queue.
        limit = int(setting(self.variable(), "default"))
        timeout = int(
            setting(block("queue.tf", 'resource "aws_lambda_function" "consumer"'), "timeout")
        )
        receives = int(
            setting(block("queue.tf", 'resource "aws_sqs_queue" "silver"'), "maxReceiveCount")
        )
        margin_ms = int(
            re.search(
                r"^DEADLINE_MARGIN_MS = ([\d_]+)$",
                CONSUMER.read_text(encoding="utf-8"),
                re.MULTILINE,
            ).group(1)
        )

        self.assertLessEqual(limit + 300, receives * (timeout - margin_ms // 1000))


class TestTexts(unittest.TestCase):
    def test_the_dead_letter_alarm_names_its_three_causes(self) -> None:
        alarm = block("alerts.tf", 'resource "aws_cloudwatch_metric_alarm" "dead_letter"')
        description = setting(alarm, "alarm_description")

        if "run-time limit" not in description:
            raise AssertionError("'run-time limit' not found in the dead_letter block")
        self.assertIn("three", description.lower())
        self.assertIn("backfill", description)

    def test_the_failure_mail_names_exit_code_124_for_silver_only(self) -> None:
        mail = block("alerts.tf", 'resource "aws_cloudwatch_event_target" "task_failed"')
        silver = re.search(r'"Exit codes of the Silver task: (.*)",', mail).group(1)
        labeller = re.search(r'"Exit codes of the labeller: (.*)",', mail).group(1)

        self.assertIn("124 = ended at its run-time limit", silver)
        self.assertNotIn("124", labeller)


class TestHeartbeat(unittest.TestCase):
    def test_the_pending_runs_alarm_mails_when_silver_falls_silent_for_two_days(self) -> None:
        alarm = block("alerts.tf", 'resource "aws_cloudwatch_metric_alarm" "pending_runs"')

        self.assertEqual("86400", setting(alarm, "period"))
        self.assertEqual("2", setting(alarm, "evaluation_periods"))
        self.assertEqual("2", setting(alarm, "datapoints_to_alarm"))
        self.assertEqual('"breaching"', setting(alarm, "treat_missing_data"))
        self.assertEqual('"Minimum"', setting(alarm, "statistic"))
        self.assertEqual("0", setting(alarm, "threshold"))

    def test_its_description_names_both_readings(self) -> None:
        alarm = block("alerts.tf", 'resource "aws_cloudwatch_metric_alarm" "pending_runs"')
        description = setting(alarm, "alarm_description")

        self.assertIn("not starting", description)
        self.assertIn("failing or being refused", description)


class TestQueueAge(unittest.TestCase):
    def test_a_queued_run_that_waits_six_hours_mails(self) -> None:
        try:
            alarm = block("alerts.tf", 'resource "aws_cloudwatch_metric_alarm" "queue_age"')
        except AssertionError:
            raise AssertionError("no resource aws_cloudwatch_metric_alarm.queue_age") from None

        self.assertEqual('"AWS/SQS"', setting(alarm, "namespace"))
        self.assertEqual('"ApproximateAgeOfOldestMessage"', setting(alarm, "metric_name"))
        self.assertRegex(alarm, r"QueueName\s*=\s*aws_sqs_queue\.silver\.name")
        self.assertEqual('"Maximum"', setting(alarm, "statistic"))
        self.assertEqual("300", setting(alarm, "period"))
        self.assertEqual("1", setting(alarm, "evaluation_periods"))
        self.assertEqual('"GreaterThanThreshold"', setting(alarm, "comparison_operator"))
        self.assertEqual("21600", setting(alarm, "threshold"))
        self.assertEqual('"notBreaching"', setting(alarm, "treat_missing_data"))
        self.assertEqual("[aws_sns_topic.alerts.arn]", setting(alarm, "alarm_actions"))


class TestTaskTags(unittest.TestCase):
    """Fargate cost follows the running task's tags, so both starters pass the definition's on."""

    TAG_ON_CREATE = (
        r'actions\s*=\s*\["ecs:TagResource"\]\s*'
        r'resources\s*=\s*\["arn:\$\{local\.partition\}:ecs:\$\{var\.region\}:'
        r'\$\{local\.account_id\}:task/\$\{aws_ecs_cluster\.silver\.name\}/\*"\]\s*'
        r'condition\s*\{\s*test\s*=\s*"StringEquals"\s*'
        r'variable\s*=\s*"ecs:CreateAction"\s*values\s*=\s*\["RunTask"\]'
    )

    def test_the_labeller_target_propagates_the_definitions_tags(self) -> None:
        target = block("labels.tf", 'resource "aws_cloudwatch_event_target" "labeller"')

        self.assertEqual('"TASK_DEFINITION"', setting(target, "propagate_tags"))

    def test_the_consumer_may_tag_the_tasks_it_starts(self) -> None:
        policy = block("queue.tf", 'data "aws_iam_policy_document" "consumer"')

        self.assertRegex(policy, self.TAG_ON_CREATE)

    def test_the_labeller_starter_may_tag_the_tasks_it_starts(self) -> None:
        policy = block("labels.tf", 'data "aws_iam_policy_document" "labeller_start"')

        self.assertRegex(policy, self.TAG_ON_CREATE)


class TestBudget(unittest.TestCase):
    """One tag-filtered budget covers both repositories; its amount and tags stay untracked."""

    def test_one_monthly_cost_budget_filtered_by_the_tag_variable(self) -> None:
        budget = block("budget.tf", 'resource "aws_budgets_budget" "platform"')

        self.assertEqual('"${local.name}-platform"', setting(budget, "name"))
        self.assertEqual('"COST"', setting(budget, "budget_type"))
        self.assertEqual('"MONTHLY"', setting(budget, "time_unit"))
        self.assertEqual('"USD"', setting(budget, "limit_unit"))
        self.assertEqual("tostring(var.monthly_budget_usd)", setting(budget, "limit_amount"))
        self.assertRegex(budget, r'cost_filter\s*\{\s*name\s*=\s*"TagKeyValue"')
        self.assertIn(
            'values = [for key, value in var.budget_tag_filters : format("user:%s$%s", key, value)]',
            budget,
        )

    def test_it_mails_at_80_percent_actual_and_100_percent_forecast(self) -> None:
        budget = block("budget.tf", 'resource "aws_budgets_budget" "platform"')
        notifications = re.findall(r"notification \{(.*?)\n  \}", budget, re.DOTALL)

        found = {(setting(n, "notification_type"), setting(n, "threshold")) for n in notifications}
        self.assertEqual({('"ACTUAL"', "80"), ('"FORECASTED"', "100")}, found)
        for notification in notifications:
            self.assertEqual('"PERCENTAGE"', setting(notification, "threshold_type"))
            self.assertEqual('"GREATER_THAN"', setting(notification, "comparison_operator"))
            self.assertEqual(
                "[var.alert_email]", setting(notification, "subscriber_email_addresses")
            )

    def test_each_filter_tag_is_activated_for_cost_allocation(self) -> None:
        tag = block("budget.tf", 'resource "aws_ce_cost_allocation_tag" "budget"')

        self.assertEqual("var.budget_tag_filters", setting(tag, "for_each"))
        self.assertEqual("each.key", setting(tag, "tag_key"))
        self.assertEqual('"Active"', setting(tag, "status"))

    def test_the_amount_and_the_tags_have_no_default_and_are_validated(self) -> None:
        for name in ("monthly_budget_usd", "budget_tag_filters"):
            with self.subTest(name=name):
                variable = block("variables.tf", f'variable "{name}"')

                self.assertNotRegex(variable, r"(?m)^\s*default\s*=")
                self.assertIn("validation {", variable)
        self.assertRegex(
            block("variables.tf", 'variable "monthly_budget_usd"'),
            r"condition\s*=\s*var\.monthly_budget_usd\s*>\s*0",
        )
        self.assertRegex(
            block("variables.tf", 'variable "budget_tag_filters"'),
            r"condition\s*=\s*length\(var\.budget_tag_filters\)\s*>\s*0",
        )


class TestDefaultTags(unittest.TestCase):
    """Every resource carries the owner's tag convention, shared by every VLC repository."""

    def test_the_provider_tags_follow_the_convention_and_nothing_else(self) -> None:
        provider = block("providers.tf", 'provider "aws"')
        tags_map = re.search(r"default_tags\s*\{\s*tags\s*=\s*\{(.*?)\}", provider, re.DOTALL)
        self.assertIsNotNone(tags_map, "no default_tags in providers.tf")

        tags = dict(re.findall(r'^\s*(\w+)\s*=\s*"([^"]*)"', tags_map.group(1), re.MULTILINE))
        self.assertEqual(
            {
                "Project": "vlc-housing",
                "Repository": "LeopoldWalther/vlc-housing-oracle",
                "Environment": "prod",
                "ManagedBy": "terraform",
                "Component": "silver",
            },
            tags,
        )
        for retired in ("project", "layer", "managed_by"):
            with self.subTest(retired=retired):
                self.assertNotRegex(provider, rf"(?m)^\s*{retired}\s*=")


if __name__ == "__main__":
    unittest.main()
