import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from budgetanom.inventory import Budget, InventoryError, Service, load_budget

HERE = Path(__file__).resolve().parent.parent


def write(payload):
    handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(payload, handle)
    handle.close()
    return handle.name


def base():
    return {
        "name": "platform",
        "amount": 1000.0,
        "reset_period": "MONTHLY",
        "alert_thresholds": [50, 100],
        "as_of": "2026-12-10",
        "days_in_period": 31,
        "spend_to_date": 400.0,
        "cost_anomaly_monitor": {"enabled": True, "subscriptions": 2},
        "services": [{"name": "compute", "spend": 300.0}, {"name": "storage", "spend": 100.0}],
    }


class SampleTests(unittest.TestCase):
    def test_reads_the_sample(self):
        budget = load_budget(HERE / "samples" / "budget.json")
        self.assertEqual(budget.amount, 5000.0)
        self.assertEqual(len(budget.services), 5)
        self.assertFalse(budget.anomaly_monitor)

    def test_service_lookup(self):
        budget = load_budget(HERE / "samples" / "budget.json")
        self.assertEqual(budget.service("compute").spend, 2100.0)
        self.assertIsNone(budget.service("nothing"))

    def test_defaults_are_read(self):
        payload = base()
        del payload["reset_period"]
        del payload["alert_thresholds"]
        del payload["cost_anomaly_monitor"]
        budget = load_budget(write(payload))
        self.assertEqual(budget.reset_period, "MONTHLY")
        self.assertEqual(budget.alert_thresholds, ())
        self.assertFalse(budget.anomaly_monitor)

    def test_today_is_used_when_no_date_is_given(self):
        payload = base()
        del payload["as_of"]
        self.assertEqual(load_budget(write(payload), today=date(2027, 1, 4)).as_of, date(2027, 1, 4))

    def test_the_budget_is_a_record(self):
        self.assertIsInstance(load_budget(write(base())), Budget)
        self.assertIsInstance(load_budget(write(base())).services[0], Service)


class DerivedTests(unittest.TestCase):
    def test_elapsed_share_is_the_day_over_the_period(self):
        budget = load_budget(write(base()))
        self.assertAlmostEqual(budget.elapsed_share, 10 / 31)

    def test_spend_share_is_the_spend_over_the_amount(self):
        budget = load_budget(write(base()))
        self.assertAlmostEqual(budget.spend_share, 0.4)

    def test_projection_scales_the_daily_rate(self):
        budget = load_budget(write(base()))
        self.assertAlmostEqual(budget.projection, 400 / 10 * 31)

    def test_the_allowed_daily_rate_lands_on_the_budget(self):
        budget = load_budget(write(base()))
        self.assertAlmostEqual(budget.allowed_daily_rate, 600 / 21)


class RefusalTests(unittest.TestCase):
    def assert_refused(self, payload, fragment):
        with self.assertRaises(InventoryError) as caught:
            load_budget(write(payload))
        self.assertIn(fragment, str(caught.exception))

    def test_a_missing_amount_is_refused(self):
        payload = base()
        del payload["amount"]
        self.assert_refused(payload, "amount")

    def test_a_zero_amount_is_refused(self):
        payload = base()
        payload["amount"] = 0
        self.assert_refused(payload, "greater than zero")

    def test_an_unknown_reset_period_is_refused(self):
        payload = base()
        payload["reset_period"] = "WEEKLY"
        self.assert_refused(payload, "reset_period must be one of")

    def test_thresholds_that_are_not_a_list_are_refused(self):
        payload = base()
        payload["alert_thresholds"] = 50
        self.assert_refused(payload, "must be a list")

    def test_a_text_threshold_is_refused(self):
        payload = base()
        payload["alert_thresholds"] = ["fifty"]
        self.assert_refused(payload, "not a number")

    def test_a_bad_date_is_refused(self):
        payload = base()
        payload["as_of"] = "10 December 2026"
        self.assert_refused(payload, "is not a date")

    def test_a_day_past_the_period_is_refused(self):
        payload = base()
        payload["as_of"] = "2026-12-31"
        payload["days_in_period"] = 20
        self.assert_refused(payload, "into a period of")

    def test_services_that_add_up_to_more_than_the_spend_are_refused(self):
        payload = base()
        payload["services"].append({"name": "extra", "spend": 900.0})
        self.assert_refused(payload, "add up to")

    def test_a_duplicate_service_is_refused(self):
        payload = base()
        payload["services"].append({"name": "compute", "spend": 1.0})
        self.assert_refused(payload, "appears twice")

    def test_a_negative_spend_is_refused(self):
        payload = base()
        payload["spend_to_date"] = -1
        self.assert_refused(payload, "at least 0")

    def test_a_text_flag_is_refused(self):
        payload = base()
        payload["cost_anomaly_monitor"]["enabled"] = "yes"
        self.assert_refused(payload, "true or false")

    def test_a_monitor_that_is_not_an_object_is_refused(self):
        payload = base()
        payload["cost_anomaly_monitor"] = True
        self.assert_refused(payload, "must be a JSON object")

    def test_a_blank_name_is_refused(self):
        payload = base()
        payload["name"] = " "
        self.assert_refused(payload, "non-empty string")

    def test_a_top_level_list_is_refused(self):
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        handle.write("[]")
        handle.close()
        with self.assertRaises(InventoryError):
            load_budget(handle.name)

    def test_invalid_json_is_refused(self):
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        handle.write("{not json")
        handle.close()
        with self.assertRaises(InventoryError):
            load_budget(handle.name)

    def test_a_missing_file_raises(self):
        with self.assertRaises(FileNotFoundError):
            load_budget("/tmp/definitely-not-here-budget.json")


if __name__ == "__main__":
    unittest.main()
