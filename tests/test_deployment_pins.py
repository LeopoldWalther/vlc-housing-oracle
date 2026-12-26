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


def silver_image_pattern() -> re.Pattern[str]:
    """Return the regular expression Terraform validates ``silver_image`` with."""
    text = VARIABLES.read_text(encoding="utf-8")
    block = text.split('variable "silver_image" {', 1)[1].split("\n}\n", 1)[0]
    match = re.search(r'regex\("(.+)", var\.silver_image\)', block)
    if match is None:
        raise AssertionError("silver_image has no regex validation")
    # HCL and Python agree on this pattern once the string's escaped backslashes are undone.
    return re.compile(match.group(1).replace("\\\\", "\\"))


class TestSilverImageIsADigest(unittest.TestCase):
    def test_a_digest_is_accepted(self) -> None:
        self.assertRegex(f"{IMAGE}@{DIGEST}", silver_image_pattern())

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
                self.assertNotRegex(reference, silver_image_pattern())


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


if __name__ == "__main__":
    unittest.main()
