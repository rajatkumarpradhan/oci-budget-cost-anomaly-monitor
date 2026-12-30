"""Command line entry point: audit a budget against its spend and its alerts."""

from __future__ import annotations

import argparse
import json
import sys

from .audit import SEVERITIES, Audit, audit
from .inventory import InventoryError, load_budget

EXIT_CLEAN = 0
EXIT_INPUT_ERROR = 1
EXIT_FINDINGS = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="budgetanom",
        description="Audit a budget's spend pace, projection and anomaly monitoring.",
    )
    parser.add_argument("inventory", help="JSON budget inventory")
    parser.add_argument("--fail-on", choices=SEVERITIES,
                        help="exit 2 when a finding at or above this severity exists")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    return parser


def render(result: Audit) -> str:
    budget = result.budget
    lines = [
        f"{budget.name}: {budget.spend_to_date:.2f} of {budget.amount:.2f} spent by day "
        f"{budget.day_of_period} of {budget.days_in_period}",
        f"  {budget.spend_share * 100:.0f}% of the budget in {budget.elapsed_share * 100:.0f}% of the period, "
        f"projecting {budget.projection:.2f}",
        f"  {budget.daily_rate:.2f} a day so far, {budget.allowed_daily_rate:.2f} a day to land on the budget",
        "",
    ]
    for service in sorted(budget.services, key=lambda item: -item.spend):
        share = service.spend / budget.spend_to_date * 100 if budget.spend_to_date else 0.0
        lines.append(f"  {service.name:<20} {service.spend:>10.2f}  {share:>5.1f}% of spend")
    lines.append("")
    if not result.findings:
        lines.append("no findings: the pace is inside the period, the projection fits, and the alerts cover the budget")
        return "\n".join(lines)
    lines.append(f"{len(result.findings)} finding(s):")
    for finding in result.findings:
        lines.append(f"  {finding.severity:6} {finding.code}  {finding.subject}: {finding.message}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        budget = load_budget(args.inventory)
        result = audit(budget)
    except (InventoryError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    if args.json:
        print(json.dumps(result.as_dict(), indent=2))
    else:
        print(render(result))

    if args.fail_on and result.at_or_above(args.fail_on):
        return EXIT_FINDINGS
    return EXIT_CLEAN


if __name__ == "__main__":
    raise SystemExit(main())
