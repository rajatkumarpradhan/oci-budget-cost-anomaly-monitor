terraform {
  required_version = ">= 1.9.0"
  required_providers {
    oci = {
      source  = "oracle/oci"
      version = ">= 6.0.0"
    }
  }
}

provider "oci" {
  tenancy_ocid = var.tenancy_ocid
  region       = var.region
}

variable "tenancy_ocid" {
  description = "Tenancy OCID. Only needed for a real plan or apply."
  type        = string

  validation {
    condition     = startswith(var.tenancy_ocid, "ocid1.tenancy.")
    error_message = "the tenancy OCID must start with ocid1.tenancy."
  }
}

variable "region" {
  description = "Region identifier, for example ap-mumbai-1."
  type        = string
}

variable "compartment_id" {
  description = "Compartment the budget and the monitor live in."
  type        = string

  validation {
    condition     = startswith(var.compartment_id, "ocid1.")
    error_message = "the compartment id must look like an OCID."
  }
}

variable "budget_name" {
  description = "Display name of the budget."
  type        = string
  default     = "platform-monthly"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,40}$", var.budget_name))
    error_message = "the budget name is lower case letters, digits and dashes."
  }
}

variable "amount" {
  description = "Budget amount for the period."
  type        = number
  default     = 5000

  validation {
    condition     = var.amount > 0 && var.amount <= 1000000
    error_message = "the budget is between 1 and 1000000."
  }
}

variable "reset_period" {
  description = "MONTHLY, QUARTERLY or ANNUAL."
  type        = string
  default     = "MONTHLY"

  validation {
    condition     = contains(["MONTHLY", "QUARTERLY", "ANNUAL"], var.reset_period)
    error_message = "the reset period is MONTHLY, QUARTERLY or ANNUAL."
  }
}

variable "alert_thresholds" {
  description = "Percentages of the budget that raise an alert."
  type        = list(number)
  default     = [50, 80, 100]

  validation {
    condition     = length(var.alert_thresholds) > 0 && alltrue([for value in var.alert_thresholds : value > 0 && value <= 200])
    error_message = "the budget needs at least one threshold, each above zero and at most 200."
  }
}

variable "alert_recipients" {
  description = "Addresses the alerts go to."
  type        = string
  default     = "platform-owners@example.com"

  validation {
    condition     = can(regex("^[^@]+@[^@]+\\.[a-z]+$", var.alert_recipients))
    error_message = "the recipients are a comma separated list of addresses."
  }
}

variable "target_resource_filter" {
  description = "COMPARTMENT, TAG or OCI_TAG."
  type        = string
  default     = "COMPARTMENT"

  validation {
    condition     = contains(["COMPARTMENT", "TAG", "OCI_TAG"], var.target_resource_filter)
    error_message = "the anomaly monitor filter is COMPARTMENT, TAG or OCI_TAG."
  }
}

# The budget the audit measures the pace against. One alert rule per threshold,
# so a threshold added to the list is a threshold that exists in the tenancy.
resource "oci_budget_budget" "this" {
  compartment_id = var.compartment_id
  display_name   = var.budget_name
  amount         = var.amount
  reset_period   = var.reset_period
  target_type    = "COMPARTMENT"
  targets        = [var.compartment_id]
  description    = "Watched by the budget audit run"

  freeform_tags = {
    managed_by = "budget-cost-anomaly-monitor"
  }
}

resource "oci_budget_alert_rule" "thresholds" {
  for_each = toset([for value in var.alert_thresholds : tostring(value)])

  budget_id      = oci_budget_budget.this.id
  display_name   = "${var.budget_name}-${each.key}pct"
  type           = "ACTUAL"
  threshold      = tonumber(each.key)
  threshold_type = "PERCENTAGE"
  recipients     = var.alert_recipients
  message        = "Spend on ${var.budget_name} crossed ${each.key}% of the budget."

  freeform_tags = {
    managed_by = "budget-cost-anomaly-monitor"
  }
}

# The monitor the audit looks for. Without one, a step change inside the period
# is only noticed at the next threshold.
resource "oci_budget_cost_anomaly_monitor" "this" {
  compartment_id         = var.compartment_id
  name                   = "${var.budget_name}-anomaly"
  description            = "Daily cost anomaly detection for the platform compartment"
  target_resource_filter = var.target_resource_filter

  freeform_tags = {
    managed_by = "budget-cost-anomaly-monitor"
  }
}

output "budget_id" {
  description = "OCID of the budget."
  value       = oci_budget_budget.this.id
}

output "alert_rule_count" {
  description = "How many alert rules the budget has."
  value       = length(oci_budget_alert_rule.thresholds)
}

output "has_hundred_percent_alert" {
  description = "Whether an alert fires when the budget itself is reached."
  value       = contains([for value in var.alert_thresholds : value >= 100], true)
}

output "monitor_id" {
  description = "OCID of the cost anomaly monitor."
  value       = oci_budget_cost_anomaly_monitor.this.id
}
