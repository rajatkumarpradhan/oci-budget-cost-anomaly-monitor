import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from budgetanom.cli import EXIT_CLEAN, EXIT_FINDINGS, EXIT_INPUT_ERROR, main

HERE = Path(__file__).resolve().parent.parent
SAMPLE = str(HERE / "samples" / "budget.json")


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def clean_budget():
    handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(
        {
            "name": "platform",
            "amount": 2000.0,
            "reset_period": "MONTHLY",
            "alert_thresholds": [50, 100],
            "as_of": "2026-12-05",
            "days_in_period": 31,
            "spend_to_date": 100.0,
            "cost_anomaly_monitor": {"enabled": True, "subscriptions": 2},
            "services": [{"name": "compute", "spend": 100.0}],
        },
        handle,
    )
    handle.close()
    return handle.name


class SampleRunTests(unittest.TestCase):
    def test_the_sample_exits_two_on_high(self):
        code, out, _ = run(SAMPLE, "--fail-on", "high")
        self.assertEqual(code, EXIT_FINDINGS)
        self.assertIn("BUD001", out)

    def test_the_sample_exits_zero_without_a_gate(self):
        code, out, _ = run(SAMPLE)
        self.assertEqual(code, EXIT_CLEAN)
        self.assertIn("4 finding(s)", out)

    def test_the_table_shows_the_projection(self):
        _, out, _ = run(SAMPLE)
        self.assertIn("projecting 6510.00", out)

    def test_the_table_lists_the_services(self):
        _, out, _ = run(SAMPLE)
        self.assertIn("compute", out)
        self.assertIn("50.0% of spend", out)

    def test_json_output_parses(self):
        _, out, _ = run(SAMPLE, "--json")
        payload = json.loads(out)
        self.assertEqual(payload["counts"]["high"], 1)
        self.assertEqual(payload["amount"], 5000.0)

    def test_a_clean_budget_exits_zero_with_a_gate(self):
        code, out, _ = run(clean_budget(), "--fail-on", "low")
        self.assertEqual(code, EXIT_CLEAN)
        self.assertIn("no findings", out)


class ErrorTests(unittest.TestCase):
    def test_a_missing_file_exits_one(self):
        code, _, err = run("/tmp/definitely-not-here-budget.json")
        self.assertEqual(code, EXIT_INPUT_ERROR)
        self.assertIn("error:", err)

    def test_invalid_json_exits_one(self):
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        handle.write("{not json")
        handle.close()
        code, _, err = run(handle.name)
        self.assertEqual(code, EXIT_INPUT_ERROR)
        self.assertIn("not valid JSON", err)


if __name__ == "__main__":
    unittest.main()
