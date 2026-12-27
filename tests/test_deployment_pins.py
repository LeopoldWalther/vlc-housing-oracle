"""What runs in AWS is named by content, and what the operator does goes through Terraform.

Read as text: the pattern Terraform validates ``silver_image`` with, the image workflow and the
runbook. The digests here are synthetic.
"""

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
VARIABLES = REPO_ROOT / "infra" / "silver" / "variables.tf"
IMAGE_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "image.yml"
RUNBOOK = REPO_ROOT / "docs" / "silver-rebuild.md"

IMAGE = "ghcr.io/example-owner/vlc-housing-oracle-silver"
DIGEST = "sha256:" + "0123456789abcdef" * 4


def variable_block(name: str) -> str:
    """Return the block that declares the Terraform variable ``name``."""
    _, found, rest = VARIABLES.read_text(encoding="utf-8").partition(f'variable "{name}" {{')
    if not found:
        raise AssertionError(f"variables.tf declares no {name}")
    return rest.split("\n}\n", 1)[0]


def validation_pattern(name: str) -> re.Pattern[str]:
    """Return the regular expression Terraform validates the variable ``name`` with."""
    match = re.search(rf'regex\("(.+)", var\.{name}\)', variable_block(name))
    if match is None:
        raise AssertionError(f"{name} has no regex validation")
    # HCL and Python agree on this pattern once the string's escaped backslashes are undone.
    return re.compile(match.group(1).replace("\\\\", "\\"))


class TestSilverImageIsADigest(unittest.TestCase):
    def test_a_digest_is_accepted(self) -> None:
        self.assertRegex(f"{IMAGE}@{DIGEST}", validation_pattern("silver_image"))

    def test_anything_that_can_be_moved_is_refused(self) -> None:
        for reference in (
            f"{IMAGE}:abcdef0",
            f"{IMAGE}:{'a' * 40}",
            f"{IMAGE}:latest",
            f"{IMAGE}:{'a' * 40}@{DIGEST}",
            f"{IMAGE}@{DIGEST[:-1]}",
            IMAGE,
        ):
            with self.subTest(reference=reference):
                self.assertNotRegex(reference, validation_pattern("silver_image"))


class TestSourceCommit(unittest.TestCase):
    def test_every_plan_has_to_name_it(self) -> None:
        self.assertNotRegex(variable_block("source_commit"), r"(?m)^\s*default\s*=")

    def test_only_a_full_commit_id_is_accepted(self) -> None:
        pattern = validation_pattern("source_commit")

        self.assertRegex("0123456789abcdef0123456789abcdef01234567", pattern)
        for value in ("abcdef0", "a" * 39, "a" * 41, "A" * 40, "main", ""):
            with self.subTest(value=value):
                self.assertNotRegex(value, pattern)

    def test_the_consumer_shows_it(self) -> None:
        queue = (VARIABLES.parent / "queue.tf").read_text(encoding="utf-8")
        consumer = queue.split('resource "aws_lambda_function" "consumer" {', 1)[1]
        consumer = consumer.split("\n}\n", 1)[0]

        self.assertRegex(consumer, r"(?m)^\s*description\s*=.*\$\{var\.source_commit\}")


class TestImageWorkflow(unittest.TestCase):
    def setUp(self) -> None:
        self.workflow = IMAGE_WORKFLOW.read_text(encoding="utf-8")

    def test_only_the_commit_tag_is_pushed(self) -> None:
        self.assertEqual(
            ["${{ env.IMAGE }}:${{ github.sha }}"],
            re.findall(r"\$\{\{ env\.IMAGE \}\}:.+", self.workflow),
        )

    def test_a_push_writes_commit_and_digest_to_the_job_summary(self) -> None:
        steps = [
            step for step in self.workflow.split("\n      - ") if "GITHUB_STEP_SUMMARY" in step
        ]

        self.assertEqual(1, len(steps), "one step writes the job summary")
        self.assertIn("if: github.event_name == 'push'", steps[0])
        self.assertIn("steps.build.outputs.digest", steps[0])
        self.assertIn("GITHUB_SHA", steps[0])
        self.assertIn("        id: build\n", self.workflow)


class TestRunbook(unittest.TestCase):
    def test_no_switch_terraform_manages_is_turned_by_command(self) -> None:
        # The next apply would turn it back, or a forgotten one would stay unseen in the code.
        runbook = RUNBOOK.read_text(encoding="utf-8")

        for command in (
            "update-event-source-mapping",
            "enable-rule",
            "disable-rule",
            "update-schedule",
        ):
            with self.subTest(command=command):
                self.assertNotIn(command, runbook)

    def test_every_plan_names_the_commit_and_the_image(self) -> None:
        # Neither has a default nor a place in the tfvars, where an old value would roll back.
        runbook = RUNBOOK.read_text(encoding="utf-8").replace("\\\n", " ")
        plans = re.findall(r"(?m)^\s*terraform(?: -chdir=\S+)? plan\b.*$", runbook)

        self.assertTrue(plans, "the runbook has plan commands")
        for plan in plans:
            with self.subTest(plan=plan):
                self.assertIn('-var source_commit="$COMMIT"', plan)
                self.assertIn('-var silver_image="$IMAGE"', plan)


if __name__ == "__main__":
    unittest.main()
