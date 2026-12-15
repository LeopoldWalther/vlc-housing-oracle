# Failure mail: a Silver or labeller task that stopped badly, a dead-lettered start, or runs left
# pending.

resource "aws_sns_topic" "alerts" {
  name = "${local.name}-alerts"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

data "aws_iam_policy_document" "alerts" {
  statement {
    sid       = "StoppedTaskRule"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alerts.arn]
    principals {
      type        = "Service"
      identifiers = ["events.amazonaws.com"]
    }
    condition {
      test     = "ArnEquals"
      variable = "aws:SourceArn"
      values   = [aws_cloudwatch_event_rule.task_failed.arn]
    }
  }

  statement {
    sid       = "Alarms"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alerts.arn]
    principals {
      type        = "Service"
      identifiers = ["cloudwatch.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [local.account_id]
    }
  }
}

resource "aws_sns_topic_policy" "alerts" {
  arn    = aws_sns_topic.alerts.arn
  policy = data.aws_iam_policy_document.alerts.json
}

# The same pattern the acquisition repository uses for its own tasks: a non-zero exit, or a task
# that stopped for any reason other than its container exiting (it never started).
resource "aws_cloudwatch_event_rule" "task_failed" {
  name        = "${local.name}-task-failed"
  description = "A Silver or text labeller task stopped without succeeding."

  event_pattern = jsonencode({
    source      = ["aws.ecs"]
    detail-type = ["ECS Task State Change"]
    detail = {
      clusterArn = [aws_ecs_cluster.silver.arn]
      lastStatus = ["STOPPED"]
      "$or" = [
        { containers = { exitCode = [{ "anything-but" = 0 }] } },
        { stopCode = [{ "anything-but" = "EssentialContainerExited" }] },
      ]
    }
  })
}

# The mail is plain text naming the task, its exit code and where its log is, instead of the raw
# ECS event; a missing exit code means the container never ran.
resource "aws_cloudwatch_event_target" "task_failed" {
  rule = aws_cloudwatch_event_rule.task_failed.name
  arn  = aws_sns_topic.alerts.arn

  input_transformer {
    input_paths = {
      task       = "$.detail.taskArn"
      started_by = "$.detail.startedBy"
      stopped_at = "$.detail.stoppedAt"
      exit_code  = "$.detail.containers[0].exitCode"
      reason     = "$.detail.stoppedReason"
    }
    # A JSON string, built by hand: jsonencode would escape the <placeholders>.
    input_template = "\"${join("\\n", [
      "A task on the Silver cluster failed: the Silver task or the text labeller.",
      "",
      "Task: <task>",
      "Started by: <started_by>",
      "Stopped at (UTC): <stopped_at>",
      "Exit code: <exit_code>",
      "Reason: <reason>",
      "",
      "Exit codes of the Silver task: 1 = failed (the log holds the traceback), retried by its queue; 3 = refused: landing, a table schema, the census sections or a stored answer was refused, or the tables need a backfill (the log names it), not retried, so each start that meets the same defect mails once; 124 = ended at its run-time limit (the log holds every thread's stack), retried by its queue.",
      "Exit codes of the labeller: 1 = a stored answer, the model of the label version, the API key or text of another redaction version (backfill Silver first) was refused, a batch record already existed, or a collected batch had no succeeded request (the API credit is used up, the key is revoked or the model is refused).",
      "Exit codes of both: 137 = out of memory; 139 = the process crashed; none = the container never started.",
      "Log: CloudWatch log group ${aws_cloudwatch_log_group.silver.name}, stream silver/silver/ or labeller/labeller/ plus the last part of the task ARN.",
      "Only a failed Silver task is retried, by its queue, up to three times; after that the dead-letter alarm follows. A failed labeller is not retried: the next succeeded Silver task starts it again. Runbook: docs/silver-rebuild.md.",
    ])}\""
  }
}

resource "aws_cloudwatch_metric_alarm" "dead_letter" {
  alarm_name          = "${local.name}-dead-letter"
  alarm_description   = "A queued Silver run was given up: three starts in a row failed, a run was ended at its run-time limit (exit code 124) on its last delivery, a manual backfill adopted while the event source mapping was enabled outlived the consumer's window, or the labeller could not be started after a succeeded run (the task log shows success; read the consumer's log). Read the task log, fix, purge the dead-letter queue; never redrive it."
  namespace           = "AWS/SQS"
  metric_name         = "ApproximateNumberOfMessagesVisible"
  dimensions          = { QueueName = aws_sqs_queue.dead_letter.name }
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = 1
  comparison_operator = "GreaterThanThreshold"
  threshold           = 0
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
}

# A message that waits six hours means the consumer is not taking batches: the event source
# mapping is disabled, or the consumer itself keeps failing. The only alarm beyond the account's
# free ten that this stack adds, at $0.10 a month.
resource "aws_cloudwatch_metric_alarm" "queue_age" {
  alarm_name          = "${local.name}-queue-age"
  alarm_description   = "A queued Silver run has waited six hours: the event source mapping is disabled or the consumer keeps failing. Read the consumer's log; runbook: docs/silver-rebuild.md."
  namespace           = "AWS/SQS"
  metric_name         = "ApproximateAgeOfOldestMessage"
  dimensions          = { QueueName = aws_sqs_queue.silver.name }
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = 1
  comparison_operator = "GreaterThanThreshold"
  threshold           = 21600
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
}

# The heartbeat. Every Silver run that lists the commits publishes PendingRuns, so two days
# without a data point mean no run is starting, and two days whose smallest count stays above
# zero mean the runs keep failing or being refused. Either way the alarm mails once.
# A silent day is filled as one pending run: for a one-day period CloudWatch reads more periods
# than it evaluates and ignores treat_missing_data while that range holds real data points, so
# missing data alone never raised the alarm (FEATURE-016's first silence drill).
resource "aws_cloudwatch_metric_alarm" "pending_runs" {
  alarm_name          = "${local.name}-pending-runs"
  alarm_description   = "Silver has not caught up with landing for two days: either its runs are not starting (no PendingRuns data point at all), or they keep failing or being refused (pending runs never reached zero). Read the task log and the consumer's log; runbook: docs/silver-rebuild.md."
  evaluation_periods  = 2
  datapoints_to_alarm = 2
  comparison_operator = "GreaterThanThreshold"
  threshold           = 0
  treat_missing_data  = "breaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]

  metric_query {
    id          = "filled"
    expression  = "FILL(m, 1)"
    label       = "PendingRuns, a silent day counted as 1"
    return_data = true
  }

  metric_query {
    id = "m"
    metric {
      namespace   = local.name
      metric_name = "PendingRuns"
      stat        = "Minimum"
      period      = 86400
    }
  }
}

# A run that processed something publishes the count; a run with nothing pending publishes
# nothing, so missing data keeps the last state instead of clearing or raising the alarm.
resource "aws_cloudwatch_metric_alarm" "unknown_feature_patterns" {
  alarm_name          = "${local.name}-unknown-feature-patterns"
  alarm_description   = "A feature wording is not in the registry. Read feature_pattern for rows with a null target and add them to src/silver/feature_patterns.py."
  namespace           = local.name
  metric_name         = "UnknownFeaturePatterns"
  statistic           = "Maximum"
  period              = 3600
  evaluation_periods  = 1
  comparison_operator = "GreaterThanThreshold"
  threshold           = 0
  treat_missing_data  = "ignore"
  alarm_actions       = [aws_sns_topic.alerts.arn]
}
