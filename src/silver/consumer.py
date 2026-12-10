"""Lambda consumer of the Silver queue: keep at most one Silver task running, then wait for it.

The SQS FIFO queue has one message group, so this handler never runs twice at once. That makes
"adopt or start" race-free: a Silver task that is already running, because an earlier invocation
timed out or an operator started a backfill, is waited for instead of joined by a second one.
The message body is never read; the task finds its work by the set difference itself.

A failed task (exit code 1, or one that never ran) raises, so the batch is redelivered and
retried until the queue moves it to the dead-letter queue. A refused run (exit code 3) returns:
its input or its tables are wrong, so a retry would be refused again; its alarm mails once.

After a successful run (exit code 0) the consumer starts the labeller, unless one is listed as
running, and does not wait for it. The same single message group makes this list-then-start
race-free: no other invocation can start a labeller between the list and the start. A labeller
that cannot be started raises, so the batch is redelivered: Silver then finds nothing pending
and the start is tried again.

Packaged as a plain zip: the standard library and boto3 (provided by the Lambda runtime) only.
"""

import logging
import os
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass

POLL_SECONDS = 15
# Raise this long before the Lambda deadline, so the failure is ours and the batch is redelivered
# rather than lost with a killed invocation.
DEADLINE_MARGIN_MS = 60_000
# The Silver command's exit code for a refused run; this zip cannot import the command, so a test
# pins the two equal.
EXIT_REFUSED = 3

LOGGER = logging.getLogger(__name__)


class TaskFailed(Exception):
    """The Silver task stopped with a non-zero exit code, or a task could not be started."""


class TaskStillRunning(Exception):
    """The Lambda deadline is near and the Silver task still runs; the redelivery adopts it."""


@dataclass(frozen=True)
class ConsumerConfig:
    cluster: str
    task_definition: str
    task_family: str
    subnets: tuple[str, ...]
    security_group: str
    assign_public_ip: str
    # Empty while the labeller is disabled: then no labeller is started.
    labeller_task_definition: str = ""
    labeller_task_family: str = ""

    @classmethod
    def from_environ(cls, environ: Mapping[str, str]) -> "ConsumerConfig":
        return cls(
            cluster=environ["SILVER_CLUSTER"],
            task_definition=environ["SILVER_TASK_DEFINITION"],
            task_family=environ["SILVER_TASK_FAMILY"],
            subnets=tuple(s for s in environ["SILVER_SUBNETS"].split(",") if s),
            security_group=environ["SILVER_SECURITY_GROUP"],
            assign_public_ip=environ.get("SILVER_ASSIGN_PUBLIC_IP", "ENABLED"),
            labeller_task_definition=environ.get("LABELLER_TASK_DEFINITION", ""),
            labeller_task_family=environ.get("LABELLER_TASK_FAMILY", ""),
        )


def handler(
    event: Mapping,
    context,
    *,
    ecs=None,
    environ: Mapping[str, str] | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> dict:
    """Adopt the running Silver task or start one, wait for it, and fail loudly unless it succeeds.

    After a success, start one labeller unless one runs; the result names it, or holds None.
    """
    config = ConsumerConfig.from_environ(os.environ if environ is None else environ)
    if ecs is None:
        import boto3

        ecs = boto3.client("ecs")
    task_arn = _running_task(ecs, config, config.task_family) or _start_task(
        ecs, config, config.task_definition, "Silver"
    )
    while True:
        task = ecs.describe_tasks(cluster=config.cluster, tasks=[task_arn])["tasks"][0]
        if task["lastStatus"] == "STOPPED":
            outcome = _outcome(task_arn, task)
            labeller = _start_labeller(ecs, config) if outcome["exit_code"] == 0 else None
            return outcome | {"labeller_task": labeller}
        if context.get_remaining_time_in_millis() < DEADLINE_MARGIN_MS:
            raise TaskStillRunning(f"{task_arn} still runs at the Lambda deadline")
        sleep(POLL_SECONDS)


def _start_labeller(ecs, config: ConsumerConfig) -> str | None:
    if not (config.labeller_task_definition and config.labeller_task_family):
        return None
    if _running_task(ecs, config, config.labeller_task_family):
        return None
    return _start_task(ecs, config, config.labeller_task_definition, "labeller")


def _running_task(ecs, config: ConsumerConfig, family: str) -> str | None:
    # desiredStatus RUNNING includes tasks still being provisioned, so a task this consumer just
    # started in a timed-out invocation is found too.
    arns = ecs.list_tasks(cluster=config.cluster, family=family, desiredStatus="RUNNING")[
        "taskArns"
    ]
    return arns[0] if arns else None


def _start_task(ecs, config: ConsumerConfig, task_definition: str, name: str) -> str:
    response = ecs.run_task(
        cluster=config.cluster,
        taskDefinition=task_definition,
        launchType="FARGATE",
        count=1,
        startedBy="silver-queue-consumer",
        # Fargate cost is attributed to the running task's tags, not its definition's: without
        # them the platform's tag-filtered budget would miss the task.
        propagateTags="TASK_DEFINITION",
        networkConfiguration={
            "awsvpcConfiguration": {
                "subnets": list(config.subnets),
                "securityGroups": [config.security_group],
                "assignPublicIp": config.assign_public_ip,
            }
        },
    )
    if response.get("failures") or not response.get("tasks"):
        raise TaskFailed(f"RunTask started no {name} task: {response.get('failures')}")
    return response["tasks"][0]["taskArn"]


def _outcome(task_arn: str, task: Mapping) -> dict:
    exit_code = task["containers"][0].get("exitCode") if task.get("containers") else None
    if exit_code is None:
        raise TaskFailed(f"{task_arn} stopped without running: {task.get('stoppedReason')}")
    if exit_code == EXIT_REFUSED:
        # A warning, so the line reaches the log under the runtime's default level.
        LOGGER.warning("Silver task %s refused its run (exit code 3); not retried", task_arn)
        return {"task": task_arn, "exit_code": EXIT_REFUSED}
    if exit_code != 0:
        raise TaskFailed(f"{task_arn} stopped with exit code {exit_code}")
    return {"task": task_arn, "exit_code": 0}
