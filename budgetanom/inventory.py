"""Read the budget inventory and refuse anything it cannot trust."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

RESET_PERIODS = ("MONTHLY", "QUARTERLY", "ANNUAL")


class InventoryError(ValueError):
    """Raised when the budget inventory cannot be read."""


@dataclass(frozen=True)
class Service:
    """One service's share of the spend so far."""

    name: str
    spend: float


@dataclass(frozen=True)
class Budget:
    """A budget, where the period is up to, and what is watching it."""

    name: str
    amount: float
    reset_period: str
    alert_thresholds: tuple[float, ...]
    as_of: date
    days_in_period: int
    spend_to_date: float
    anomaly_monitor: bool
    anomaly_subscriptions: int
    services: tuple[Service, ...]

    @property
    def day_of_period(self) -> int:
        return self.as_of.day

    @property
    def elapsed_share(self) -> float:
        """How much of the period has gone by, as a fraction."""

        return self.day_of_period / self.days_in_period

    @property
    def spend_share(self) -> float:
        """How much of the budget has been spent, as a fraction."""

        return self.spend_to_date / self.amount if self.amount > 0 else 0.0

    @property
    def projection(self) -> float:
        """Where the period ends if the daily rate holds."""

        if self.day_of_period == 0:
            return 0.0
        return self.spend_to_date / self.day_of_period * self.days_in_period

    @property
    def daily_rate(self) -> float:
        return self.spend_to_date / self.day_of_period if self.day_of_period else 0.0

    @property
    def allowed_daily_rate(self) -> float:
        """The daily rate that would land exactly on the budget."""

        remaining_days = self.days_in_period - self.day_of_period
        remaining = self.amount - self.spend_to_date
        if remaining_days <= 0:
            return 0.0
        return remaining / remaining_days

    def service(self, name: str) -> Service | None:
        for item in self.services:
            if item.name == name:
                return item
        return None


def _require(payload: dict, key: str, where: str):
    if key not in payload:
        raise InventoryError(f"{where} is missing {key}")
    return payload[key]


def _text(value, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InventoryError(f"{where} must be a non-empty string")
    return value.strip()


def _money(value, where: str, minimum: float = 0.0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InventoryError(f"{where} is not a number")
    if value < minimum:
        raise InventoryError(f"{where} must be at least {minimum}")
    return float(value)


def _whole(value, where: str, minimum: int = 1) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InventoryError(f"{where} is not a number")
    number = int(value)
    if number != value:
        raise InventoryError(f"{where} must be a whole number")
    if number < minimum:
        raise InventoryError(f"{where} must be at least {minimum}")
    return number


def _flag(value, where: str) -> bool:
    if not isinstance(value, bool):
        raise InventoryError(f"{where} must be true or false")
    return value


def load_budget(path: str | Path, today: date | None = None) -> Budget:
    """Read the budget inventory from a JSON file."""

    try:
        with open(path, encoding="utf-8") as handle:
            payload = json.load(handle)
    except json.JSONDecodeError as exc:
        raise InventoryError(f"the inventory is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise InventoryError("the inventory must be a JSON object")

    name = _text(_require(payload, "name", "the budget"), "budget name")
    amount = _money(_require(payload, "amount", f"budget {name}"), f"{name} amount")
    if amount <= 0:
        raise InventoryError(f"{name} amount must be greater than zero")
    reset = _text(payload.get("reset_period", "MONTHLY"), f"{name} reset_period").upper()
    if reset not in RESET_PERIODS:
        raise InventoryError(f"{name} reset_period must be one of {', '.join(RESET_PERIODS)}")

    raw_thresholds = payload.get("alert_thresholds", [])
    if not isinstance(raw_thresholds, list):
        raise InventoryError(f"{name} alert_thresholds must be a list")
    thresholds = tuple(_money(entry, f"{name} alert threshold") for entry in raw_thresholds)

    raw_as_of = payload.get("as_of")
    if raw_as_of is None:
        as_of = today or date.today()
    else:
        try:
            as_of = date.fromisoformat(_text(raw_as_of, f"{name} as_of"))
        except ValueError as exc:
            raise InventoryError(f"{name} as_of is not a date like 2026-12-20") from exc

    days = _whole(payload.get("days_in_period", 30), f"{name} days_in_period")
    if as_of.day > days:
        raise InventoryError(f"{name} is {as_of.day} days into a period of {days} days")

    monitor = payload.get("cost_anomaly_monitor", {})
    if not isinstance(monitor, dict):
        raise InventoryError(f"{name} cost_anomaly_monitor must be a JSON object")

    raw_services = payload.get("services", [])
    if not isinstance(raw_services, list):
        raise InventoryError(f"{name} services must be a list")
    services: list[Service] = []
    seen: set[str] = set()
    for position, entry in enumerate(raw_services, start=1):
        if not isinstance(entry, dict):
            raise InventoryError(f"service {position} must be a JSON object")
        service_name = _text(_require(entry, "name", f"service {position}"), f"service {position} name")
        if service_name in seen:
            raise InventoryError(f"service {service_name} appears twice")
        seen.add(service_name)
        services.append(Service(service_name, _money(entry.get("spend", 0), f"{service_name} spend")))

    spend = _money(payload.get("spend_to_date", 0), f"{name} spend_to_date")
    attributed = sum(service.spend for service in services)
    if attributed > spend + 0.01:
        raise InventoryError(
            f"the services add up to {attributed:.2f} against a spend of {spend:.2f}"
        )

    return Budget(
        name=name,
        amount=amount,
        reset_period=reset,
        alert_thresholds=thresholds,
        as_of=as_of,
        days_in_period=days,
        spend_to_date=spend,
        anomaly_monitor=_flag(monitor.get("enabled", False), f"{name} anomaly monitor enabled"),
        anomaly_subscriptions=_whole(monitor.get("subscriptions", 0), f"{name} anomaly subscriptions", minimum=0),
        services=tuple(services),
    )
