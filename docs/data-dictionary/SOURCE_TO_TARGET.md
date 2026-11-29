# Source-to-Target Mapping
## Saudi World Cup 2034 – AI Data Quality Assistant

| Field | Value |
|---|---|
| Document ID | STTM-SWC2034-DQ-005 |
| Version | 1.0 (Draft for Review) |
| Sources | `SRS.md` §5, `DATA_DICTIONARY.md`, `ARCHITECTURE.md` §5 |

---

## 1. Mapping conventions

- **Bronze → Silver** preserves every source row; failures are isolated, never silently dropped. Silver is written with a Delta `MERGE` on a deterministic `merge_key` (`record_hash` + ordinal), so re-running never duplicates rows and corrected source rows update in place.
- **Silver → Gold** creates curated analytics and DQ outputs; it never changes Silver.
- Reconciliation identity (per run, per dataset):

```text
bronze_rows = silver_ok_rows + invalid_value_rows + duplicate_isolated_rows + rejected_rows
```

- No row is dropped in V1. Rows with null/unparseable required values are retained as `INVALID_VALUE` so the DQ Engine can detect them; `REJECTED` is reserved for file-level rejection.
- Every non-`OK` row carries a documented reason in `reject_reason`.

---

## 2. Bronze landing (all datasets)

| Target (Bronze) | Source | Transformation |
|---|---|---|
| `<source columns>` | generator / CSV / JSON | None — preserve raw values |
| `run_id` | Ingestion job | Generated at run start |
| `source_system`, `source_file` | Job context | Metadata |
| `ingested_at` | System clock | Timestamp (audit only) |
| `ingest_date` | `ingested_at` | Date partition |
| `platform_as_of` | Generation manifest | Fixed platform clock for deterministic timeliness |
| `source_as_of` | Generation manifest | Dataset freshness; may be shifted by `stale_records` defect |
| `record_hash` | Hash(source row) | Deterministic lineage hash |

No filtering, casting, or renaming occurs in Bronze.

---

## 3. Bronze → Silver: `stadium`

| Silver column | Bronze source | Transformation | Failure handling |
|---|---|---|---|
| `stadium_id` | `stadium_id` | trim, upper | reject if null (BR-A-01) |
| `stadium_name` | `stadium_name` | trim | reject if null |
| `city` | `city` | trim, title-case | reject if null |
| `capacity` | `capacity` | cast int | reject if ≤ 0 or non-numeric |

PK uniqueness enforced by `DQ-G02`; duplicates isolated, first by `record_hash` retained.

## 4. Bronze → Silver: `match`

| Silver column | Bronze source | Transformation | Failure handling |
|---|---|---|---|
| `match_id` | `match_id` | trim, upper | reject if null (BR-M-01) |
| `home_team_id` | `home_team_id` | trim, upper | reject if null (BR-M-02) |
| `away_team_id` | `away_team_id` | trim, upper | reject if null; reject if equals home |
| `match_date` | `match_date` | parse to date | reject if invalid / outside window (BR-M-03) |
| `match_time` | `match_time` | parse/validate time | flag if invalid |
| `stadium_id` | `stadium_id` | trim, upper | flag FK violation for DQ (BR-M-04) |
| `home_team_score` | `home_team_score` | cast int | flag negative (BR-M-05) |
| `away_team_score` | `away_team_score` | cast int | flag negative (BR-M-05) |
| `match_status` | `match_status` | map to enum | flag unknown value (BR-M-06) |
| `match_duration_min` | `match_duration_min` | cast int | flag out-of-range (BR-M-07) |

> Validity failures that are still representable are **flagged, not dropped**, so the DQ Engine can detect and report them. Only null PKs and unparseable types are rejected.

## 5. Bronze → Silver: `attendance_ticket`

| Silver column | Bronze source | Transformation | Failure handling |
|---|---|---|---|
| `ticket_id` | `ticket_id` | trim, upper | reject if null (BR-A-02) |
| `match_id` | `match_id` | trim, upper | flag FK violation (BR-A-04) |
| `stadium_id` | `stadium_id` | trim, upper | flag (BR-A-01) |
| `ticket_status` | `ticket_status` | map to enum | flag unknown (BR-A-06) |
| `entry_timestamp` | `entry_timestamp` | parse ISO 8601 | flag invalid (BR-A-05) |
| `reported_attendance_count` | `attendance_count` | cast int | flag negative / over-capacity (BR-A-03) |

Duplicate scans are detected on `ticket_id` + `entry_timestamp` and isolated as `DUPLICATE_ISOLATED`.

## 6. Bronze → Silver: `transportation_trip`

| Silver column | Bronze source | Transformation | Failure handling |
|---|---|---|---|
| `trip_id` | `trip_id` | trim, upper | reject if null (BR-T-01) |
| `vehicle_id` | `vehicle_id` | trim, upper | reject if null (BR-T-02) |
| `route_id` | `route_id` | trim, upper | reject if null (BR-T-02) |
| `origin`, `destination` | same | trim | reject if null |
| `departure_ts` | `departure_timestamp` | parse ISO 8601 | flag invalid (BR-T-06) |
| `arrival_ts` | `arrival_timestamp` | parse ISO 8601 | flag invalid / before departure (BR-T-04) |
| `passenger_count` | `passenger_count` | cast int | flag negative (BR-T-03) |
| `match_id` | `match_id` | trim, upper | flag FK violation (BR-T-05) |
| `transport_status` | `transport_status` | map to enum | flag unknown (BR-T-07) |

---

## 6b. Bronze → Silver: `match_history` (PUBLIC_HISTORICAL)

| Silver column | Bronze source | Transformation |
|---|---|---|
| `match_id` | `match_id` | prefix `H-` to avoid collisions with synthetic IDs |
| `match_year` | `year` | cast int |
| `stage` | `stage` | trim |
| `home_team_id` / `away_team_id` | `home_team` / `away_team` | deterministic SHA-256 surrogate `T-xxxxxxxx` |
| `home_team_name` / `away_team_name` | `home_team` / `away_team` | trim, preserved verbatim |
| `stadium_id` | `venue` | deterministic SHA-256 surrogate `S-xxxxxxxx` |
| `venue` | `venue` | trim |
| `home_goals` / `away_goals` | same | cast int |
| `total_goals` | `total_goals` | cast int |
| `result` | `result` | trim |
| `match_status` | derived | `COMPLETED` for all historical results |

No match date/time/duration is fabricated. The dataset keeps its published granularity (tournament year).

## 7. Silver → Gold: analytics tables

| Gold table | Source | Derivation |
|---|---|---|
| `gold_match_analytics` | `silver_match`, `silver_stadium` | Join stadium, derive result/duration flags, enrich with `run_id` |
| `gold_attendance_analytics` | `silver_attendance_ticket`, `silver_stadium`, `silver_match` | Verified attendance = count of unique valid scans; capacity utilization %; duplicate scan count |
| `gold_transportation_analytics` | `silver_transportation_trip`, `silver_match` | Trips per match, total passengers, delay flag, FK validity |
| `gold_match_history_analytics` | `silver_match_history` | Curated real historical matches (`quality_flag = OK`) |

Only rows with `quality_flag = OK` feed analytics; isolated/rejected rows are excluded and counted in DQ metrics.

## 8. Silver/DQ → Gold: DQ tables

| Gold table | Source | Derivation |
|---|---|---|
| `gold_dq_finding` | DQ Engine | One row per rule × run × dataset |
| `gold_dq_issue` | `gold_dq_finding` | One issue per `FAIL` finding (dedupe by rule+dataset+run window) |
| `gold_dq_metric` | findings + dataset counts | Formulas in SRS §7; includes `base_score` and `published_score` |
| `gold_dataset_health` | issues + metrics | `HEALTHY` / `DEGRADED` / `CRITICAL` with critical override |
| `audit_log` | all components | Append-only event records |

## 9. AI outputs (not a data source)

AI analyses and assistant answers are stored as audit/analysis records with `evidence_refs` pointing to `gold_dq_finding.finding_id`. They are **never** written back to Silver or to source data.

---

## 10. Reconciliation example

For a run with `bronze_rows = 1000`, `duplicate_isolated = 12`, `invalid_value = 5`, `rejected = 0`:

```text
silver_ok_rows = 1000 − 12 − 5 − 0 = 983
```

The metrics calculator uses `983` as denominator for domain validity rates and reports `12` as duplicate count and `5` as invalid-value count. Only `OK` rows feed Gold analytics; the other rows remain in Silver as evidence. Any mismatch between these numbers and the persisted tables fails the integration test.
