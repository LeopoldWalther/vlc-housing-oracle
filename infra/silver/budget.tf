# One cost budget for the whole platform: this repository's Silver stack and the acquisition
# repository's stack, which declares no budget of its own. It counts the cost of resources that
# carry one of the operator's project tags, so the account's other projects stay out of it. The
# tags and the amount live in the git-ignored variables file, never in a tracked one.
#
# A tag only filters cost once it is activated for cost allocation; activation reads and writes
# the Cost Explorer API, about $0.01 a request, on every plan and apply.

resource "aws_budgets_budget" "platform" {
  name         = "${local.name}-platform"
  budget_type  = "COST"
  time_unit    = "MONTHLY"
  limit_unit   = "USD"
  limit_amount = tostring(var.monthly_budget_usd)

  cost_filter {
    name   = "TagKeyValue"
    values = [for key, value in var.budget_tag_filters : format("user:%s$%s", key, value)]
  }

  notification {
    notification_type          = "ACTUAL"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    comparison_operator        = "GREATER_THAN"
    subscriber_email_addresses = [var.alert_email]
  }

  notification {
    notification_type          = "FORECASTED"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    comparison_operator        = "GREATER_THAN"
    subscriber_email_addresses = [var.alert_email]
  }
}

resource "aws_ce_cost_allocation_tag" "budget" {
  for_each = var.budget_tag_filters
  tag_key  = each.key
  status   = "Active"
}
