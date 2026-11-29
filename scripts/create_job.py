"""Create or update the Databricks Job that chains the pipeline notebooks.

The job definition lives in this repo; the job itself is a workspace object.
Tasks run in order: ingest → silver → validate → assistant.

Usage (from repository root):
    python -m scripts.create_job
"""

from __future__ import annotations

from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parents[1]
JOB_NAME = "SWC2034 DQ Pipeline"
NOTEBOOK_BASE = "/Shared/SWC2034-DQ/notebooks"


def job_body(warehouse_id: str) -> dict:
    tasks = []
    previous: str | None = None
    for key, notebook in (
        ("ingest", "01_ingest"),
        ("silver", "02_silver"),
        ("validate", "03_validate"),
        ("assistant", "04_assistant"),
    ):
        task = {
            "task_key": key,
            "notebook_task": {"notebook_path": f"{NOTEBOOK_BASE}/{notebook}", "source": "WORKSPACE"},
        }
        if previous:
            task["depends_on"] = [{"task_key": previous}]
        tasks.append(task)
        previous = key

    return {
        "name": JOB_NAME,
        "max_concurrent_runs": 1,
        "performance_target": "STANDARD",
        "tasks": tasks,
        "tags": {"project": "swc2034-dq", "source": "github"},
    }


def main() -> None:
    config = yaml.safe_load((ROOT / "config" / "databricks.yaml").read_text(encoding="utf-8"))
    token = (ROOT / ".databricks_token").read_text(encoding="utf-8").strip()
    base = f"{config['host'].rstrip('/')}/api/2.1/jobs"

    session = requests.Session()
    session.headers.update({"Authorization": f"Bearer {token}"})

    listing = session.get(f"{base}/list", params={"name": JOB_NAME, "limit": 25}, timeout=60).json()
    existing = next((job for job in listing.get("jobs", []) if job["settings"]["name"] == JOB_NAME), None)

    body = job_body(config["warehouse_id"])
    if existing:
        body["job_id"] = existing["job_id"]
        response = session.post(f"{base}/update", json=body, timeout=60)
        action = "UPDATED"
    else:
        response = session.post(f"{base}/create", json=body, timeout=60)
        action = "CREATED"

    if not response.ok:
        raise RuntimeError(f"job {action.lower()} failed -> {response.status_code}: {response.text[:600]}")
    job_id = response.json().get("job_id", existing["job_id"] if existing else "?")
    print(f"JOB_{action}", job_id)
    print(f"URL {config['host'].rstrip('/')}/jobs/{job_id}")


if __name__ == "__main__":
    main()
