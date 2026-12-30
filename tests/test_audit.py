import unittest
from datetime import date
from pathlib import Path

from budgetanom.audit import PACE_MARGIN, audit
from budgetanom.inventory import Budget, Service, load_budget

HERE = Path(__file__).resolve().parent.parent


def budget(amount=1000.0, spend=400.0, day=10, days=31, thresholds=(50, 100),
           monitor=True, subscriptions=2, services=None, reset="MONTHLY"):
    return Budget(
        name="platform",
        amount=amount,
        reset_period=reset,
        alert_thresholds=tuple(thresholds),
        as_of=date(2026, 12, day),
        days_in_period=days,
        spend_to_date=spend,
        anomaly_monitor=monitor,
        anomaly_subscriptions=subscriptions,
        services=tuple(services if services is not None else [Service("compute", spend)]),
    )


def codes(result):
    return sorted({finding.code for finding in result.findings})


class CleanTests(unittest.TestCase):
    def test_a_clean_budget_has_no_findings(self):
        result = audit(budget(spend=100.0))
        self.assertEqual(result.findings, ())
        self.assertEqual(result.counts, {"low": 0, "medium": 0, "high": 0})

    def test_the_pace_gap_is_spend_share_minus_elapsed_share(self):
        result = audit(budget(spend=400.0, day=10, days=31))
        self.assertAlmostEqual(result.pace_gap, 0.4 - 10 / 31)

    def test_the_biggest_service_is_named(self):
        result = audit(budget(services=[Service("a", 10), Service("b", 90)]))
        self.assertEqual(result.biggest_service, "b")

    def test_an_empty_service_list_has_no_biggest(self):
        self.assertIsNone(audit(budget(services=[])).biggest_service)


class ProjectionTests(unittest.TestCase):
    def test_a_projection_above_the_budget_is_high(self):
        result = audit(budget(amount=1000.0, spend=400.0, day=10, days=31))
        self.assertIn("BUD001", codes(result))
        self.assertEqual([f.severity for f in result.findings if f.code == "BUD001"], ["high"])

    def test_a_projection_inside_the_budget_is_fine(self):
        result = audit(budget(amount=2000.0, spend=400.0, day=10, days=31))
        self.assertNotIn("BUD001", codes(result))

    def test_an_overspent_budget_is_high(self):
        result = audit(budget(amount=500.0, spend=600.0, day=20, days=31))
        self.assertIn("BUD002", codes(result))

    def test_an_overspent_budget_does_not_also_report_a_projection(self):
        result = audit(budget(amount=500.0, spend=600.0, day=20, days=31))
        self.assertNotIn("BUD001", codes(result))

    def test_spending_ahead_of_the_clock_is_medium(self):
        result = audit(budget(amount=2000.0, spend=700.0, day=5, days=31))
        self.assertIn("BUD003", codes(result))

    def test_spending_behind_the_clock_is_fine(self):
        result = audit(budget(amount=1000.0, spend=100.0, day=25, days=31))
        self.assertNotIn("BUD003", codes(result))

    def test_the_pace_margin_is_fifteen_points(self):
        self.assertEqual(PACE_MARGIN, 0.15)


class AlertTests(unittest.TestCase):
    def test_a_missing_hundred_percent_alert_is_medium(self):
        result = audit(budget(spend=100.0, thresholds=(50, 80)))
        self.assertIn("BUD004", codes(result))

    def test_a_hundred_percent_alert_is_enough(self):
        result = audit(budget(spend=100.0, thresholds=(50, 100)))
        self.assertNotIn("BUD004", codes(result))

    def test_a_threshold_above_the_budget_is_low(self):
        result = audit(budget(spend=100.0, thresholds=(50, 150)))
        self.assertIn("BUD006", codes(result))
        self.assertEqual([f.severity for f in result.findings if f.code == "BUD006"], ["low"])

    def test_a_threshold_of_exactly_a_hundred_is_not_above_it(self):
        result = audit(budget(spend=100.0, thresholds=(100,)))
        self.assertNotIn("BUD006", codes(result))


class MonitorTests(unittest.TestCase):
    def test_no_monitor_is_a_low_finding(self):
        result = audit(budget(spend=100.0, monitor=False, subscriptions=0))
        self.assertIn("BUD005", codes(result))

    def test_a_monitor_with_no_subscription_is_flagged(self):
        result = audit(budget(spend=100.0, monitor=True, subscriptions=0))
        self.assertIn("BUD005", codes(result))

    def test_a_monitor_with_a_subscription_is_fine(self):
        result = audit(budget(spend=100.0, monitor=True, subscriptions=1))
        self.assertNotIn("BUD005", codes(result))


class ReportTests(unittest.TestCase):
    def test_counts_group_the_findings(self):
        result = audit(budget(amount=1000.0, spend=400.0, day=10, days=31, thresholds=(50, 150), monitor=False))
        self.assertGreaterEqual(result.counts["high"], 1)
        self.assertGreaterEqual(result.counts["low"], 2)

    def test_at_or_above_keeps_the_floor(self):
        result = audit(budget(amount=1000.0, spend=400.0, day=10, days=31))
        self.assertTrue(all(f.severity == "high" for f in result.at_or_above("high")))

    def test_findings_are_sorted_by_severity(self):
        result = audit(budget(amount=1000.0, spend=400.0, day=10, days=31, thresholds=(50, 150), monitor=False))
        order = [f.severity for f in result.findings]
        self.assertEqual(order, sorted(order, key=lambda s: {"high": 0, "medium": 1, "low": 2}[s]))

    def test_the_dictionary_carries_the_numbers(self):
        payload = audit(budget(spend=400.0, day=10, days=31)).as_dict()
        self.assertEqual(payload["budget"], "platform")
        self.assertEqual(payload["day_of_period"], 10)
        self.assertTrue(payload["findings"])

    def test_the_sample_reports_the_expected_findings(self):
        result = audit(load_budget(HERE / "samples" / "budget.json"))
        self.assertEqual(codes(result), ["BUD001", "BUD003", "BUD005", "BUD006"])
        self.assertEqual(result.counts, {"low": 2, "medium": 1, "high": 1})


if __name__ == "__main__":
    unittest.main()
