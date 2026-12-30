# The provider is mocked, so the plan runs without credentials or a tenancy.
mock_provider "oci" {}

variables {
  tenancy_ocid   = "ocid1.tenancy.oc1..aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  region         = "ap-mumbai-1"
  compartment_id = "ocid1.compartment.oc1..aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
}

run "plans_a_budget_with_alerts_and_a_monitor" {
  command = plan

  assert {
    condition     = oci_budget_budget.this.display_name == "platform-monthly"
    error_message = "the budget keeps the default name."
  }

  assert {
    condition     = output.alert_rule_count == 3
    error_message = "three thresholds make three alert rules."
  }

  assert {
    condition     = output.has_hundred_percent_alert == true
    error_message = "the default thresholds include the budget itself."
  }

  assert {
    condition     = oci_budget_cost_anomaly_monitor.this.target_resource_filter == "COMPARTMENT"
    error_message = "the monitor watches the compartment by default."
  }
}

run "two_thresholds_make_two_rules" {
  command = plan

  variables {
    amount           = 10000
    reset_period     = "QUARTERLY"
    alert_thresholds = [50, 100]
  }

  assert {
    condition     = output.alert_rule_count == 2
    error_message = "two thresholds make two alert rules."
  }

  assert {
    condition     = oci_budget_budget.this.amount == 10000
    error_message = "the amount is carried into the budget."
  }
}

run "a_zero_budget_is_refused" {
  command = plan

  variables {
    amount = 0
  }

  expect_failures = [var.amount]
}

run "an_unknown_reset_period_is_refused" {
  command = plan

  variables {
    reset_period = "WEEKLY"
  }

  expect_failures = [var.reset_period]
}

run "an_empty_threshold_list_is_refused" {
  command = plan

  variables {
    alert_thresholds = []
  }

  expect_failures = [var.alert_thresholds]
}

run "a_threshold_above_two_hundred_is_refused" {
  command = plan

  variables {
    alert_thresholds = [50, 250]
  }

  expect_failures = [var.alert_thresholds]
}

run "a_budget_name_with_capitals_is_refused" {
  command = plan

  variables {
    budget_name = "Platform-Monthly"
  }

  expect_failures = [var.budget_name]
}

run "an_unknown_anomaly_filter_is_refused" {
  command = plan

  variables {
    target_resource_filter = "SERVICE"
  }

  expect_failures = [var.target_resource_filter]
}

run "a_compartment_that_is_not_an_ocid_is_refused" {
  command = plan

  variables {
    compartment_id = "platform"
  }

  expect_failures = [var.compartment_id]
}
