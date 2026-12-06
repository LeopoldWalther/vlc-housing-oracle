# The platform budget and the activation of its cost-allocation tags moved on 2026-12-05 to the
# owner's private repository for account-wide resources, which imports them. These blocks only
# drop them from this stack's state: nothing is destroyed in AWS.

removed {
  from = aws_budgets_budget.platform
  lifecycle {
    destroy = false
  }
}

removed {
  from = aws_ce_cost_allocation_tag.budget
  lifecycle {
    destroy = false
  }
}
