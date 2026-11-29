"""Deploy Gold DQ tables and the dashboard notebook to Databricks.

Uses the Databricks REST API directly (no SDK import, to avoid a name clash with
the local `databricks/` processing package). The PAT comes from .databricks_token
and is never written to logs or tracked files.

Usage (from repository root):
    python -m scripts.deploy_databricks
"""

from __future__ import annotations

import base64
import re
import time
from pathlib import Path
from typing import Any

import requests
import yaml

ROOT = Path(__file__).resolve().parents[1]
TABLES = (
    "gold_dataset_health",
    "gold_dq_metric",
    "gold_dq_issue",
    "gold_dq_finding",
    "gold_dq_trend",
    "gold_dq_issue_summary",
    "gold_match_history_analytics",
)


class DatabricksClient:
    def __init__(self, host: str, token: str) -> None:
        self.host = host.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update({"Authorization": f"Bearer {token}"})

    def raw(self, method: str, path: str, **kwargs: Any) -> requests.Response:
        return self.session.request(method, f"{self.host}{path}", timeout=120, **kwargs)

    def request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        response = self.raw(method, path, **kwargs)
        if not response.ok:
            raise RuntimeError(f"{method} {path} -> {response.status_code}: {response.text[:400]}")
        if not response.content:
            return {}
        return response.json()

    def mkdirs(self, path: str) -> None:
        self.request("POST", "/api/2.0/workspace/mkdirs", json={"path": path})

    def import_source(self, path: str, content: str, language: str = "PYTHON") -> None:
        payload = {
            "path": path,
            "format": "SOURCE",
            "language": language,
            "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
            "overwrite": True,
        }
        self.request("POST", "/api/2.0/workspace/import", json=payload)

    def import_text(self, path: str, content: str, language: str = "PYTHON") -> None:
        """Import a text file, creating its workspace parent folders first."""
        parent = str(Path(path).parent).replace("\\", "/")
        if parent not in ("/", "."):
            self.mkdirs(parent)
        self.import_source(path, content, language=language)

    def ensure_git_folder(self, repo_url: str, path: str) -> None:
        """Create the workspace Git folder that mirrors the GitHub repository."""
        listing = self.request("GET", "/api/2.0/repos")
        if any(item.get("path") == path for item in listing.get("repos", [])):
            return
        response = self.raw(
            "POST",
            "/api/2.0/repos",
            json={"url": repo_url, "path": path, "provider": "gitHub"},
        )
        if response.status_code not in (200, 201, 409) and "ALREADY_EXISTS" not in response.text:
            raise RuntimeError(f"create git folder -> {response.status_code}: {response.text[:400]}")

    def ensure_schema(self, catalog: str, schema: str) -> None:
        response = self.raw(
            "POST",
            "/api/2.1/unity-catalog/schemas",
            json={"name": schema, "catalog_name": catalog},
        )
        if response.status_code not in (200, 201, 409) and "ALREADY_EXISTS" not in response.text:
            raise RuntimeError(f"create schema -> {response.status_code}: {response.text[:400]}")

    def ensure_volume(self, catalog: str, schema: str, volume: str) -> None:
        response = self.raw(
            "POST",
            "/api/2.1/unity-catalog/volumes",
            json={
                "name": volume,
                "catalog_name": catalog,
                "schema_name": schema,
                "volume_type": "MANAGED",
                "comment": "SWC2034 DQ Gold tables",
            },
        )
        if response.status_code not in (200, 201, 409) and "ALREADY_EXISTS" not in response.text:
            raise RuntimeError(f"create volume -> {response.status_code}: {response.text[:400]}")

    def volume_storage_location(self, catalog: str, schema: str, volume: str) -> str:
        info = self.request(
            "GET",
            f"/api/2.1/unity-catalog/volumes/{catalog}.{schema}.{volume}",
        )
        return info["storage_location"].rstrip("/")

    def fs_put(self, volume_root: str, relative: str, data: bytes) -> None:
        path = f"/api/2.0/fs/files/{volume_root}/{relative}?overwrite=true"
        response = self.raw("PUT", path, headers={"Content-Type": "application/octet-stream"}, data=data)
        if response.status_code != 204:
            raise RuntimeError(f"fs put {relative} -> {response.status_code}: {response.text[:400]}")

    def ensure_warehouse(self, warehouse_id: str) -> None:
        state = self.request("GET", f"/api/2.0/sql/warehouses/{warehouse_id}").get("state")
        if state in {"ONLINE", "RUNNING"}:
            return
        self.request("POST", f"/api/2.0/sql/warehouses/{warehouse_id}/start")
        for _ in range(90):
            state = self.request("GET", f"/api/2.0/sql/warehouses/{warehouse_id}").get("state")
            if state in {"ONLINE", "RUNNING"}:
                return
            if state in {"STOPPED", "FAILED"}:
                raise RuntimeError(f"Warehouse cannot start (state={state})")
            time.sleep(2)
        raise TimeoutError("Warehouse did not become ONLINE")

    def sql(self, statement: str, warehouse_id: str) -> dict[str, Any]:
        payload = {
            "statement": statement,
            "warehouse_id": warehouse_id,
            "wait_timeout": "0s",
            "on_wait_timeout": "CONTINUE",
        }
        result = self.request("POST", "/api/2.0/sql/statements", json=payload)
        statement_id = result["statement_id"]
        for _ in range(120):
            result = self.request("GET", f"/api/2.0/sql/statements/{statement_id}")
            state = result.get("status", {}).get("state")
            if state == "SUCCEEDED":
                return result
            if state in {"FAILED", "CANCELED", "CLOSED"}:
                raise RuntimeError(f"SQL failed: {result.get('status')}")
            time.sleep(2)
        raise TimeoutError("SQL statement timed out")


def result_rows(result: dict[str, Any]) -> list[dict[str, Any]]:
    schema = result.get("manifest", {}).get("schema", {})
    columns = [column["name"] for column in schema.get("columns", [])]
    data = result.get("result", {}).get("data_array", [])
    return [dict(zip(columns, row)) for row in data]


def main() -> None:
    config = yaml.safe_load((ROOT / "config" / "databricks.yaml").read_text(encoding="utf-8"))
    token = (ROOT / ".databricks_token").read_text(encoding="utf-8").strip()
    client = DatabricksClient(config["host"], token)

    workspace_path = config["workspace_path"]
    warehouse_id = config["warehouse_id"]
    catalog, schema, volume = config["catalog"], config["schema"], config["volume"]
    volume_root = f"Volumes/{catalog}/{schema}/{volume}"
    gold_location = f"/{volume_root}"
    qualified = f"{catalog}.{schema}"

    print(f"[1/6] Workspace folder: {workspace_path}")
    client.mkdirs(workspace_path)

    print("[2/6] Dashboard notebook and SQL queries")
    notebook = (ROOT / "dashboards" / "dq_dashboard_notebook.py").read_text(encoding="utf-8")
    notebook = re.sub(r'gold_path = ".*?"', f'gold_path = "{gold_location}"', notebook, count=1)
    client.import_text(f"{workspace_path}/dq_dashboard_notebook", notebook)
    client.import_text(
        f"{workspace_path}/dq_queries.sql",
        (ROOT / "dashboards" / "dq_queries.sql").read_text(encoding="utf-8"),
        language="SQL",
    )

    print("[3/6] Git folder mirrored from GitHub")
    client.ensure_git_folder(config["repo_url"], config["git_folder_path"])
    print(f"    {config['git_folder_path']}")

    print("[4/6] Synthetic and public historical inputs")
    for local_dir, remote_dir in (
        (ROOT / "data" / "synthetic", f"{workspace_path}/data/synthetic"),
        (ROOT / "data" / "raw" / "public_historical", f"{workspace_path}/data/public_historical"),
    ):
        if not local_dir.exists():
            continue
        for file in local_dir.glob("*"):
            if file.is_file():
                client.import_text(f"{remote_dir}/{file.name}", file.read_text(encoding="utf-8"))
    print("    uploaded synthetic CSVs, Kaggle CSV and manifests")

    print(f"[5/6] Unity Catalog {qualified}.{volume}")
    client.ensure_schema(catalog, schema)
    client.ensure_volume(catalog, schema, volume)

    print("[6/6] Uploading Gold Delta files")
    uploaded: list[str] = []
    for table in TABLES:
        local = ROOT / "data" / "gold" / table
        if not local.exists():
            print(f"    SKIP {table} (not generated locally)")
            continue
        for file in local.rglob("*"):
            if file.is_file():
                relative = f"{table}/{file.relative_to(local).as_posix()}"
                client.fs_put(volume_root, relative, file.read_bytes())
        uploaded.append(table)
    print(f"    uploaded: {', '.join(uploaded)}")

    print(f"    SQL warehouse + managed UC tables ({warehouse_id})")
    client.ensure_warehouse(warehouse_id)
    for table in uploaded:
        # Managed UC tables loaded from the uploaded Delta folders. Declaring an
        # external table inside a managed volume is rejected by Unity Catalog.
        client.sql(
            f"CREATE OR REPLACE TABLE {qualified}.{table} USING DELTA "
            f"AS SELECT * FROM delta.`{gold_location}/{table}`",
            warehouse_id,
        )
    result = client.sql(
        f"SELECT dataset_name, health_status, published_score, critical_issue_count "
        f"FROM {qualified}.gold_dataset_health ORDER BY published_score ASC",
        warehouse_id,
    )
    for row in result_rows(result):
        print("   ", row)

    print("    Job and Dashboard are managed by databricks.yml — run:")
    print("    databricks bundle deploy")
    print("DEPLOYMENT_OK")


if __name__ == "__main__":
    main()
