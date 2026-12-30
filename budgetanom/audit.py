"""Compare the spend pace with the budget, and the monitoring with the risk."""

from __future__ import annotations

from dataclasses import dataclass

from .inventory import Budget

SEVERITIES = ("low", "medium", "high")
_RANK = {name: position for position, name in enumerate(SEVERITIES)}

RULES = {
    "BUD001": ("the projection for the period is above the budget", "high"),
    "BUD002": ("the spend is already above the budget", "high"),
    "BUD003": ("spend is running ahead of the clock", "medium"),
    "BUD004": ("no alert fires at the budget itself", "medium"),
    "BUD005": ("no cost anomaly monitor is watching the spend", "low"),
    "BUD006": ("an alert threshold sits above the budget", "low"),
}

PACE_MARGIN = 0.15
BIG_SERVICE_SHARE = 0.40


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    subject: str
    message: str

    def as_row(self) -> dict:
        return {"code": self.code, "severity": self.severity, "subject": self.subject, "message": self.message}


@dataclass(frozen=True)
class Audit:
    budget: Budget
    findings: tuple[Finding, ...]

    @property
    def counts(self) -> dict[str, int]:
        counts = {name: 0 for name in SEVERITIES}
        for finding in self.findings:
            counts[finding.severity] += 1
        return counts

    @property
    def biggest_service(self) -> str | None:
        if not self.budget.services:
            return None
        return max(self.budget.services, key=lambda item: item.spend).name

    @property
    def pace_gap(self) -> float:
        """Spend share minus elapsed share, in fraction points."""

        return self.budget.spend_share - self.budget.elapsed_share

    def at_or_above(self, severity: str) -> list[Finding]:
        floor = _RANK[severity]
        return [item for item in self.findings if _RANK[item.severity] >= floor]

    def as_dict(self) -> dict:
        budget = self.budget
        return {
            "budget": budget.name,
            "amount": round(budget.amount, 2),
            "as_of": budget.as_of.isoformat(),
            "day_of_period": budget.day_of_period,
            "days_in_period": budget.days_in_period,
            "spend_to_date": round(budget.spend_to_date, 2),
            "projection": round(budget.projection, 2),
            "daily_rate": round(budget.daily_rate, 2),
            "allowed_daily_rate": round(budget.allowed_daily_rate, 2),
            "elapsed_share": round(budget.elapsed_share, 4),
            "spend_share": round(budget.spend_share, 4),
            "services": [
                {
                    "name": service.name,
                    "spend": round(service.spend, 2),
                    "share": round(service.spend / budget.spend_to_date, 4) if budget.spend_to_date else 0.0,
                }
                for service in budget.services
            ],
            "counts": self.counts,
            "findings": [finding.as_row() for finding in self.findings],
        }


def audit(budget: Budget) -> Audit:
    """Measure the pace, the projection and the monitoring that should catch both."""

    findings: list[Finding] = []
    projection = budget.projection
    pace_gap = budget.spend_share - budget.elapsed_share

    if budget.spend_to_date > budget.amount:
        findings.append(
            Finding(
                "BUD002",
                RULES["BUD002"][1],
                budget.name,
                f"has spent {budget.spend_to_date:.2f} of {budget.amount:.2f} with "
                f"{budget.days_in_period - budget.day_of_period} days left in the period",
            )
        )
    elif projection > budget.amount:
        findings.append(
            Finding(
                "BUD001",
                RULES["BUD001"][1],
                budget.name,
                f"is projected to spend {projection:.2f} against a budget of {budget.amount:.2f}, "
                f"{projection - budget.amount:.2f} over, at {budget.daily_rate:.2f} a day",
            )
        )

    if budget.spend_to_date <= budget.amount and pace_gap > PACE_MARGIN:
        findings.append(
            Finding(
                "BUD003",
                RULES["BUD003"][1],
                budget.name,
                f"has spent {budget.spend_share * 100:.0f}% of the budget in {budget.elapsed_share * 100:.0f}% "
                f"of the period, {pace_gap * 100:.0f} points ahead of the clock; the rest of the period can "
                f"spend {budget.allowed_daily_rate:.2f} a day",
            )
        )

    if not any(threshold >= 100 for threshold in budget.alert_thresholds):
        listed = ", ".join(f"{threshold:.0f}%" for threshold in budget.alert_thresholds) or "none"
        findings.append(
            Finding(
                "BUD004",
                RULES["BUD004"][1],
                budget.name,
                f"has alert thresholds at {listed}, so nothing fires when the budget itself is reached",
            )
        )
    if any(threshold > 100 for threshold in budget.alert_thresholds):
        highest = max(budget.alert_thresholds)
        findings.append(
            Finding(
                "BUD006",
                RULES["BUD006"][1],
                budget.name,
                f"has a threshold at {highest:.0f}%, which only fires once the budget is already "
                f"{highest - 100:.0f}% overspent",
            )
        )
    if not budget.anomaly_monitor:
        findings.append(
            Finding(
                "BUD005",
                RULES["BUD005"][1],
                budget.name,
                "has no cost anomaly monitor, so a step change inside the period is only noticed at the "
                "next threshold",
            )
        )
    elif budget.anomaly_subscriptions == 0:
        findings.append(
            Finding(
                "BUD005",
                RULES["BUD005"][1],
                budget.name,
                "has an anomaly monitor with no subscription, so an anomaly is detected and told to nobody",
            )
        )

    findings.sort(key=lambda finding: (-_RANK[finding.severity], finding.code, finding.subject))
    return Audit(budget, tuple(findings))
