"""CLI for human-controlled issue status transitions.

Usage (from repository root):
    python -m data_quality.issue_management.manage_issue ISS-ID In Progress \
        --actor "Data Steward" --rationale "Investigating root cause"

    python -m data_quality.issue_management.manage_issue ISS-ID Resolved \
        --actor "Data Steward" --rationale "Fix verified" --verification-run val-...
"""

from __future__ import annotations

import argparse
import json

from data_quality.issue_management.issue_manager import transition_issue


def main() -> None:
    parser = argparse.ArgumentParser(description="Transition a data quality issue")
    parser.add_argument("issue_id")
    parser.add_argument("status", choices=["In Progress", "Resolved", "Open"])
    parser.add_argument("--actor", required=True)
    parser.add_argument("--rationale", required=True)
    parser.add_argument("--verification-run", default=None)
    parser.add_argument("--gold-dir", default="data/gold")
    args = parser.parse_args()
    try:
        issue = transition_issue(
            args.issue_id,
            args.status,
            actor=args.actor,
            rationale=args.rationale,
            verification_run_id=args.verification_run,
            gold_dir=args.gold_dir,
        )
    except ValueError as exc:
        print(f"REJECTED: {exc}")
        raise SystemExit(1) from exc
    print(json.dumps({"issue_id": issue["issue_id"], "status": issue["status"]}, indent=2))


if __name__ == "__main__":
    main()
