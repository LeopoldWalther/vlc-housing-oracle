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
        self.assertIn("labeller", description)

    def test_the_failure_mail_names_exit_code_124_for_silver_only(self) -> None:
        mail = block("alerts.tf", 'resource "aws_cloudwatch_event_target" "task_failed"')
        silver = re.search(r'"Exit codes of the Silver task: (.*)",', mail).group(1)
        labeller = re.search(r'"Exit codes of the labeller: (.*)",', mail).group(1)

        self.assertIn("124 = ended at its run-time limit", silver)
        self.assertNotIn("124", labeller)
        self.assertIn("redaction version", labeller)


def nested(text: str, head: str) -> list[str]:
    """Every block that opens with ``head {`` inside ``text``, braces included."""
    blocks = []
    for opening in re.finditer(rf"^\s*{re.escape(head)} \{{", text, re.MULTILINE):
        depth = 0
        for position in range(opening.end() - 1, len(text)):
            depth += {"{": 1, "}": -1}.get(text[position], 0)
            if depth == 0:
                blocks.append(text[opening.start() : position + 1])
                break
    return blocks


class TestHeartbeat(unittest.TestCase):
    def test_the_pending_runs_alarm_mails_when_silver_falls_silent_for_two_days(self) -> None:
        alarm = block("alerts.tf", 'resource "aws_cloudwatch_metric_alarm" "pending_runs"')

        self.assertEqual("2", setting(alarm, "evaluation_periods"))
        self.assertEqual("2", setting(alarm, "datapoints_to_alarm"))
        self.assertEqual('"breaching"', setting(alarm, "treat_missing_data"))
        self.assertEqual('"GreaterThanThreshold"', setting(alarm, "comparison_operator"))
        self.assertEqual("0", setting(alarm, "threshold"))

    def test_a_silent_day_counts_as_one_pending_run(self) -> None:
        # CloudWatch ignores treat_missing_data while the wider range it reads for a one-day
        # period holds real data points, so the alarm fills missing days itself.
        alarm = block("alerts.tf", 'resource "aws_cloudwatch_metric_alarm" "pending_runs"')
        queries = nested(alarm, "metric_query")
        filled = [
            query for query in queries if re.search(r'expression\s*=\s*"FILL\(m, 1\)"', query)
        ]
        if not filled:
            raise AssertionError("no metric_query with FILL(m, 1)")
        metric = next(query for query in queries if setting(query, "id") == '"m"')

        self.assertEqual("true", setting(filled[0], "return_data"))
        self.assertEqual('"PendingRuns"', setting(metric, "metric_name"))
        self.assertEqual("local.name", setting(metric, "namespace"))
        self.assertEqual('"Minimum"', setting(metric, "stat"))
        self.assertEqual("86400", setting(metric, "period"))
        self.assertNotRegex(
            alarm.split("metric_query")[0], r"\n  (metric_name|namespace|statistic|period) "
        )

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
    """Fargate cost follows the running task's tags, so the consumer passes the definition's on."""

    TAG_ON_CREATE = (
        r'actions\s*=\s*\["ecs:TagResource"\]\s*'
        r'resources\s*=\s*\["arn:\$\{local\.partition\}:ecs:\$\{var\.region\}:'
        r'\$\{local\.account_id\}:task/\$\{aws_ecs_cluster\.silver\.name\}/\*"\]\s*'
        r'condition\s*\{\s*test\s*=\s*"StringEquals"\s*'
        r'variable\s*=\s*"ecs:CreateAction"\s*values\s*=\s*\["RunTask"\]'
    )

    def test_the_consumer_may_tag_every_task_it_starts_on_the_cluster(self) -> None:
        # Every task on the cluster, so the labeller's tasks are covered as well as Silver's.
        policy = block("queue.tf", 'data "aws_iam_policy_document" "consumer"')

        self.assertRegex(policy, self.TAG_ON_CREATE)


class TestPoliciesAndNewImages(unittest.TestCase):
    """A new image replaces the task definitions; no policy may wait for the outcome."""

    def test_no_policy_document_reads_a_task_definition(self) -> None:
        # Terraform defers a document that does, and then plans an update of its policy with every
        # new image. A deployment from CI may change no IAM and would be refused (FEATURE-028).
        documents = [
            (path.name, header)
            for path in sorted(INFRA.glob("*.tf"))
            for header in re.findall(
                r'^(data "aws_iam_policy_document" "\w+") \{',
                path.read_text(encoding="utf-8"),
                re.MULTILINE,
            )
        ]

        self.assertTrue(documents, "infra/silver has policy documents")
        for file_name, header in documents:
            with self.subTest(file=file_name, header=header):
                self.assertNotIn("aws_ecs_task_definition", block(file_name, header))


class TestOldRevisionsStay(unittest.TestCase):
    """CI replaces task definitions; the right to deregister one covers every family (FEATURE-028)."""

    def test_replacing_a_task_definition_deregisters_nothing(self) -> None:
        for file_name, name in (("ecs.tf", "silver"), ("labels.tf", "labeller")):
            with self.subTest(name):
                definition = block(file_name, f'resource "aws_ecs_task_definition" "{name}"')

                self.assertEqual("true", setting(definition, "skip_destroy"))


class TestLabellerStart(unittest.TestCase):
    """The consumer starts the labeller after a successful Silver run; no event rule does."""

    def test_no_rule_target_or_starter_role_is_left(self) -> None:
        labels = (INFRA / "labels.tf").read_text(encoding="utf-8")

        for header in (
            'resource "aws_cloudwatch_event_rule" "labeller"',
            'resource "aws_cloudwatch_event_target" "labeller"',
            'resource "aws_iam_role" "labeller_start"',
            'resource "aws_iam_role_policy" "labeller_start"',
            'data "aws_iam_policy_document" "labeller_start"',
            'data "aws_iam_policy_document" "events_assume"',
        ):
            with self.subTest(header=header):
                if header in labels:
                    raise AssertionError(f"{header} still in labels.tf")

    def test_the_consumer_names_the_labeller_only_while_it_is_enabled(self) -> None:
        consumer = block("queue.tf", 'resource "aws_lambda_function" "consumer"')

        self.assertEqual(
            'var.labeller_enabled ? aws_ecs_task_definition.labeller.arn : ""',
            setting(consumer, "LABELLER_TASK_DEFINITION"),
        )
        self.assertEqual(
            'var.labeller_enabled ? aws_ecs_task_definition.labeller.family : ""',
            setting(consumer, "LABELLER_TASK_FAMILY"),
        )

    def test_the_consumer_may_start_the_labeller_and_pass_its_roles(self) -> None:
        policy = block("queue.tf", 'data "aws_iam_policy_document" "consumer"')

        self.assertRegex(
            policy,
            r'actions\s*=\s*\["ecs:RunTask"\]\s*resources\s*=\s*\[local\.labeller_definitions\]\s*'
            r'condition\s*\{\s*test\s*=\s*"ArnEquals"\s*variable\s*=\s*"ecs:cluster"',
        )
        self.assertRegex(
            policy,
            r'actions\s*=\s*\["iam:PassRole"\]\s*resources\s*=\s*\['
            r"aws_iam_role\.labeller_task\.arn,\s*aws_iam_role\.labeller_execution\.arn\]",
        )

    def test_the_enabling_variable_says_the_consumer_starts_the_labeller(self) -> None:
        variable = block("variables.tf", 'variable "labeller_enabled"')

        self.assertIn("consumer", setting(variable, "description"))


class TestWriteOnce(unittest.TestCase):
    def test_the_labeller_may_write_an_answer_or_record_only_if_absent(self) -> None:
        policy = block("labels.tf", 'data "aws_iam_policy_document" "labeller_task"')
        writes = re.search(
            r'statement \{\s*sid\s*=\s*"WriteAnswersAndBatchRecordsOnce"(.*?)\n  \}', policy, re.S
        )

        self.assertIsNotNone(writes, "no statement WriteAnswersAndBatchRecordsOnce")
        self.assertRegex(writes.group(1), r'actions\s*=\s*\["s3:PutObject"\]')
        self.assertRegex(
            writes.group(1),
            r'condition\s*\{\s*test\s*=\s*"StringEquals"\s*'
            r'variable\s*=\s*"s3:if-none-match"\s*values\s*=\s*\["\*"\]',
        )
        unconditional = [
            statement
            for statement in re.findall(r"statement \{(.*?)\n  \}", policy, re.S)
            if "s3:PutObject" in statement and "s3:if-none-match" not in statement
        ]
        self.assertEqual([], unconditional)

    def test_the_labeller_reads_answers_and_records_in_a_statement_of_its_own(self) -> None:
        policy = block("labels.tf", 'data "aws_iam_policy_document" "labeller_task"')

        self.assertRegex(
            policy,
            r'sid\s*=\s*"ReadAnswersAndBatchRecords"\s*actions\s*=\s*\["s3:GetObject"\]',
        )


class TestBudgetRemoved(unittest.TestCase):
    """The budget and its tag activations left for the account-wide stack, without a destroy."""

    def test_both_resources_are_dropped_from_state_without_a_destroy(self) -> None:
        budget_tf = (INFRA / "budget.tf").read_text(encoding="utf-8")

        for address in ("aws_budgets_budget.platform", "aws_ce_cost_allocation_tag.budget"):
            with self.subTest(address=address):
                self.assertRegex(
                    budget_tf,
                    rf"removed\s*\{{\s*from\s*=\s*{re.escape(address)}\s*"
                    r"lifecycle\s*\{\s*destroy\s*=\s*false\s*\}\s*\}",
                )
        self.assertNotRegex(budget_tf, r"(?m)^resource ")

    def test_the_budget_variables_are_gone_and_the_alert_address_stays(self) -> None:
        variables = (INFRA / "variables.tf").read_text(encoding="utf-8")

        for name in ("monthly_budget_usd", "budget_tag_filters"):
            with self.subTest(name=name):
                self.assertNotIn(f'variable "{name}"', variables)
        self.assertIn('variable "alert_email"', variables)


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
