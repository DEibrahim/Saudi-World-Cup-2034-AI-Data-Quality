"""Phase 6 tests: grounding, allowlist routing, safety, and graceful fallback."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml
from deltalake import DeltaTable

from ai_assistant.assistant import analyze_issue, ask
from ai_assistant.llm.provider import LLMProvider, UnavailableProvider
from data_generation.generate_all import generate_all
from data_quality.validation.run_validation import run_validation
from databricks.common import build_spark
from databricks.silver.run_silver import TRANSFORMS
from ingestion.ingest import ingest_dataset

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "generation.yaml"
REGISTRY = yaml.safe_load((ROOT / "config" / "datasets.yaml").read_text(encoding="utf-8"))["datasets"]


@pytest.fixture(scope="module")
def pipeline(tmp_path_factory):
    base = tmp_path_factory.mktemp("assistant_pipeline")
    generated = base / "generated"
    manifest = generate_all(CONFIG, generated)
    for dataset, spec in REGISTRY.items():
        ingest_dataset(
            dataset,
            spec,
            generated / f"{dataset}.csv",
            manifest["datasets"][dataset],
            bronze_dir=base / "bronze",
            metadata_path=base / "metadata" / "ingestion_runs.jsonl",
            quarantine_dir=base / "quarantine",
            platform_as_of=manifest["platform_as_of"],
        )
    spark = build_spark("swc2034-assistant-tests")
    try:
        for transform in TRANSFORMS.values():
            transform(spark, base / "bronze", base / "silver")
        run_validation(spark, silver_dir=base / "silver", gold_dir=base / "gold")
        yield base
    finally:
        spark.stop()


def read_gold(base: Path, table: str) -> list[dict]:
    return DeltaTable(str(base / "gold" / table)).to_pyarrow_table(engine="datafusion").to_pylist()


def first_issue_id(base: Path) -> str:
    return read_gold(base, "gold_dq_issue")[0]["issue_id"]


class FakeProvider(LLMProvider):
    """Returns a grounded response derived from the prompt context."""

    def __init__(self, *, mode: str = "valid") -> None:
        self.mode = mode

    def generate(self, prompt: str) -> str:
        refs = [match.strip('"') for match in re.findall(r'"(finding:[^"]+)"', prompt)]
        if self.mode == "fake_ref":
            refs = ["finding:DOES_NOT_EXIST"]
        analysis = {
            "issue_description": "Team identifier missing in a match record.",
            "severity_acknowledged": "High",
            "affected_dataset": "match",
            "affected_table_columns": "silver_match.home_team_id",
            "confirmed_findings": ["Validation found missing team identifiers."],
            "potential_root_causes": ["Upstream feed may omit team IDs."],
            "potential_impact": ["Match analytics may be incomplete."],
            "recommended_actions": ["Investigate the source feed and re-run validation."],
            "evidence_refs": refs[:1],
            "uncertainty_note": "Root cause is hypothetical.",
        }
        answer = {
            "answer": "Three critical integrity issues are open.",
            "confirmed_findings": ["Critical issues were detected by deterministic rules."],
            "evidence_refs": refs[:2],
            "uncertainty_note": "Based on the latest validation run.",
        }
        if self.mode == "resolved_claim":
            answer["answer"] = "The issue is resolved."
        return json.dumps(analysis if "TASK: Analyze" in prompt else answer)


def test_grounded_issue_analysis(pipeline) -> None:
    result = analyze_issue(first_issue_id(pipeline), provider=FakeProvider(), gold_dir=pipeline / "gold")
    assert result["fallback"] is False
    assert result["evidence_refs"][0].startswith("finding:")
    assert result["potential_root_causes"]
    assert "modified" in result["human_control_statement"]


def test_fallback_when_llm_unavailable(pipeline) -> None:
    result = analyze_issue(first_issue_id(pipeline), provider=UnavailableProvider(), gold_dir=pipeline / "gold")
    assert result["fallback"] is True
    assert result["confirmed_findings"]


def test_fabricated_evidence_is_rejected(pipeline) -> None:
    result = analyze_issue(first_issue_id(pipeline), provider=FakeProvider(mode="fake_ref"), gold_dir=pipeline / "gold")
    assert result["fallback"] is True
    assert result["evidence_refs"][0].startswith("finding:")


def test_resolution_claim_is_rejected(pipeline) -> None:
    result = ask("What are the critical issues?", provider=FakeProvider(mode="resolved_claim"), gold_dir=pipeline / "gold")
    assert result["fallback"] is True


def test_allowlist_and_refusal(pipeline) -> None:
    result = ask("What are the critical data quality issues?", provider=FakeProvider(), gold_dir=pipeline / "gold")
    assert result["allowed"] is True
    assert result["query_id"] == "Q1"
    refused = ask("DROP TABLE gold_dq_issue", provider=FakeProvider(), gold_dir=pipeline / "gold")
    assert refused["allowed"] is False
    assert refused["evidence_refs"] == []


def test_assistant_does_not_modify_issues(pipeline) -> None:
    before = read_gold(pipeline, "gold_dq_issue")
    analyze_issue(first_issue_id(pipeline), provider=FakeProvider(), gold_dir=pipeline / "gold")
    ask("Overall data quality status?", provider=FakeProvider(), gold_dir=pipeline / "gold")
    after = read_gold(pipeline, "gold_dq_issue")
    assert after == before


def test_ai_activity_is_audited(pipeline) -> None:
    audit = read_gold(pipeline, "gold_audit_log")
    actions = {row["action"] for row in audit}
    assert "AI_ANALYSIS" in actions
    assert "AI_QUERY" in actions
