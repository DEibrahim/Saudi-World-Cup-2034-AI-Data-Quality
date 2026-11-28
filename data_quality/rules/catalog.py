"""Load and validate the deterministic rule catalog from configuration."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class RuleSpec:
    id: str
    dataset: str
    dimension: str
    severity: str
    check: str
    columns: tuple[str, ...]
    params: dict[str, Any]
    description: str


@dataclass(frozen=True)
class RuleCatalog:
    version: str
    rules: list[RuleSpec]
    sla_hours: int
    event_window: dict[str, str]
    allowed_values: dict[str, list[str]]
    value_ranges: dict[str, dict[str, int]]
    scoring: dict[str, Any]


def load_rules(
    rules_path: str | Path = "config/dq_rules.yaml",
    scoring_path: str | Path = "config/scoring.yaml",
) -> RuleCatalog:
    raw = yaml.safe_load(Path(rules_path).read_text(encoding="utf-8"))
    scoring = yaml.safe_load(Path(scoring_path).read_text(encoding="utf-8"))

    value_ranges = {
        key: value
        for key, value in raw.items()
        if isinstance(value, dict) and "min" in value and "max" in value
    }
    rules: list[RuleSpec] = []
    for item in raw["rules"]:
        params = dict(item.get("params", {}))
        check = item["check"]
        if check == "date_window":
            params.update(raw["event_window"])
        elif check == "allowed_values":
            params["values"] = raw["allowed_values"][item["columns"][0]]
        elif check == "value_range":
            params.update(value_ranges[item["columns"][0]])
        elif check == "freshness":
            params["sla_hours"] = raw["sla_hours"]
        rules.append(
            RuleSpec(
                id=item["id"],
                dataset=item["dataset"],
                dimension=item["dimension"],
                severity=item["severity"],
                check=check,
                columns=tuple(item["columns"]),
                params=params,
                description=item["description"],
            )
        )
    return RuleCatalog(
        version=raw["rule_version"],
        rules=rules,
        sla_hours=raw["sla_hours"],
        event_window=raw["event_window"],
        allowed_values=raw["allowed_values"],
        value_ranges=value_ranges,
        scoring=scoring,
    )
