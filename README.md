# oci-budget-cost-anomaly-monitor

Reads a budget's spend so far, projects where the period ends, and checks that the alerts and the anomaly monitor are set up to catch it before the money is gone.

A budget with 84% of its money spent in 65% of the month looks fine on the console until you project it: at 210 a day the period ends at 6,510 against a 5,000 budget. Whether anyone hears about that depends on where the alert thresholds sit, and on whether a cost anomaly monitor exists at all. This tool answers both questions from an inventory of the budget, its spend and its monitoring.

## What it reports

```
$ python -m budgetanom.cli samples/budget.json --fail-on high
platform-monthly: 4200.00 of 5000.00 spent by day 20 of 31
  84% of the budget in 65% of the period, projecting 6510.00
  210.00 a day so far, 72.73 a day to land on the budget

  compute                 2100.00   50.0% of spend
  objectstorage            850.00   20.2% of spend
  database                 700.00   16.7% of spend
  loadbalancer             350.00    8.3% of spend
  monitoring               200.00    4.8% of spend

4 finding(s):
  high   BUD001  platform-monthly: is projected to spend 6510.00 against a budget of 5000.00, 1510.00 over, at 210.00 a day
  medium BUD003  platform-monthly: has spent 84% of the budget in 65% of the period, 19 points ahead of the clock; the rest of the period can spend 72.73 a day
  low    BUD005  platform-monthly: has no cost anomaly monitor, so a step change inside the period is only noticed at the next threshold
  low    BUD006  platform-monthly: has a threshold at 150%, which only fires once the budget is already 50% overspent
```

Exit codes: `0` nothing at or above `--fail-on`, `2` something is, `1` the inventory could not be read.

## The arithmetic

```
elapsed_share     = day_of_period / days_in_period
spend_share       = spend_to_date / amount
projection        = spend_to_date / day_of_period * days_in_period
allowed_daily     = (amount - spend_to_date) / (days_in_period - day_of_period)
pace_gap          = spend_share - elapsed_share
```

A projection is a straight line through the daily rate. It is the number that makes a pace problem visible early, and it is also the number that overstates the damage of one expensive day.

## Rules

| Code | Severity | What it catches |
| --- | --- | --- |
| BUD001 | high | The projection for the period is above the budget |
| BUD002 | high | The spend is already above the budget |
| BUD003 | medium | Spend is more than fifteen points ahead of the clock |
| BUD004 | medium | No alert threshold at or above 100%, so nothing fires at the budget itself |
| BUD005 | low | No cost anomaly monitor, or one with no subscription |
| BUD006 | low | An alert threshold above 100%, which fires only after the overspend |

## The input

```json
{
  "name": "platform-monthly",
  "amount": 5000.0,
  "reset_period": "MONTHLY",
  "alert_thresholds": [50, 150],
  "as_of": "2026-12-20",
  "days_in_period": 31,
  "spend_to_date": 4200.0,
  "cost_anomaly_monitor": {"enabled": false, "subscriptions": 0},
  "services": [
    {"name": "compute", "spend": 2100.0},
    {"name": "objectstorage", "spend": 850.0}
  ]
}
```

`as_of` pins the run to a day so the projection is reproducible; without it the tool uses today. `--json` prints the whole result. A zero or missing amount, a reset period outside MONTHLY, QUARTERLY and ANNUAL, a day past the end of the period, services that add up to more than the spend, a duplicate service, a negative spend and a flag that is not true or false all stop the run.

## Terraform

`terraform/` creates the budget, one alert rule per threshold in the list, and the cost anomaly monitor the audit looks for.

```
cd terraform
terraform init -backend=false
terraform validate
terraform test
```

`terraform test` runs nine cases against a mocked provider: two plans (the default budget with three thresholds, and a quarterly budget with two) and seven refusals (a zero budget, an unknown reset period, an empty threshold list, a threshold above 200, a budget name with capitals, an unknown anomaly filter, and a compartment that is not an OCID).

## Deployment status

**Not deployed.** Nothing in `terraform/` has been applied to a tenancy. CI plans against a mocked provider only, so there are no credentials and no OCI account involved. The spend in `samples/` is fictional, and no budget, alert rule or monitor described here exists in any tenancy.

## Limits

- Spend comes from the inventory. The tool does not call the Usage or Budgets API, so a budget changed in the console is invisible until the inventory is refreshed.
- The projection is linear. A one-off charge on day three projects as if it happened every day, and a monthly commitment billed on day one makes the pace look worse than it is.
- Days are calendar days, not business days, and a period that ends mid-week is not adjusted for.
- Thresholds are read as percentages of the budget. An absolute-amount alert rule is not represented, so a budget watched only by absolute rules shows as having no threshold at 100%.
- The service split is reported, not judged: the tool does not know which services are expected to grow.
