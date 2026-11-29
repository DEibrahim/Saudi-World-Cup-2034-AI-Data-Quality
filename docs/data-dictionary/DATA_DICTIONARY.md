# Data Dictionary
## Saudi World Cup 2034 – AI Data Quality Assistant

| Field | Value |
|---|---|
| Document ID | DD-SWC2034-DQ-004 |
| Version | 1.0 (Draft for Review) |
| Status | Derived from SRS §5 and ARCHITECTURE §5 |
| Related | `SOURCE_TO_TARGET.md`, `../diagrams/ERD.md` |

> **Classification notice:** Every dataset in this project is `SYNTHETIC`. Field names describe a simulated operation. No record represents a real person, ticket, match, or trip.

---

## 1. Conventions

- Types are logical (map to Spark SQL types in code).
- `PK` = primary key, `FK` = foreign key, `NN` = non-null in Silver.
- Timestamps use ISO 8601 format (`YYYY-MM-DDTHH:MM:SS[Z]`).
- Enum values are upper-case strings and controlled by config.
- `rule` column references the BRS/SRS rule ID that constrains the field.

---

## 2. Dataset catalog

| Dataset | Layer(s) | Grain | Source | Format | Update frequency | Owner (simulated) | Classification |
|---|---|---|---|---|---|---|---|
| `stadium` | Bronze/Silver | one stadium | Synthetic generator | CSV/JSON | Per generation run | Stadium Operations | SYNTHETIC |
| `match` | Bronze/Silver | one match | Synthetic generator | CSV/JSON | Per generation run | Match Operations | SYNTHETIC |
| `match_history` | Bronze/Silver/Gold | one historical match | Kaggle `sarveshchhetri/fifa-world-cup-dataset-19902022` | CSV | Annual at source, on-demand here | Public dataset author | PUBLIC_HISTORICAL (CC BY-SA 4.0) |
| `attendance_ticket` | Bronze/Silver | one ticket scan | Synthetic generator | CSV/JSON | Per generation run | Stadium Operations | SYNTHETIC |
| `transportation_trip` | Bronze/Silver | one trip | Synthetic generator | CSV/JSON | Per generation run | Transportation Operations | SYNTHETIC |
| `dq_finding` | Gold | one rule × run × dataset | DQ Engine | Delta | Each validation run | Data Steward | DERIVED |
| `dq_issue` | Gold | one issue | Issue manager | Delta | Event-driven | Data Steward | DERIVED |
| `dq_metric` | Gold | one dataset × run | Metrics calculator | Delta | Each validation run | Data Steward | DERIVED |
| `dataset_health` | Gold | one dataset × run | Metrics calculator | Delta | Each validation run | Data Steward | DERIVED |
| `audit_log` | Gold | one event | All components | Delta | Event-driven | Platform Owner | DERIVED |

---

## 3. Core entity: `stadium`

| Column | Type | Constraints | Description | Rule |
|---|---|---|---|---|
| `stadium_id` | string | PK, NN | Unique stadium identifier | PK |
| `stadium_name` | string | NN | Display name | BR-A-01 |
| `city` | string | NN | Host city | BR-A-01 |
| `capacity` | int | NN, > 0 | Maximum spectator capacity | BR-A-01 |

## 4. Core entity: `match`

| Column | Type | Constraints | Description | Rule |
|---|---|---|---|---|
| `match_id` | string | PK, NN | Unique match identifier | BR-M-01, BR-DQ-02 |
| `home_team_id` | string | NN | Home team identifier | BR-M-02 |
| `away_team_id` | string | NN | Away team identifier (≠ home) | BR-M-02 |
| `match_date` | date | NN | Scheduled date within event window | BR-M-03 |
| `match_time` | string/time | NN | Scheduled kickoff time | BR-M-03 |
| `stadium_id` | string | FK → stadium, NN | Venue | BR-M-04, BR-DQ-05 |
| `home_team_score` | int | NN, ≥ 0 | Home goals | BR-M-05 |
| `away_team_score` | int | NN, ≥ 0 | Away goals | BR-M-05 |
| `match_status` | enum | NN | Lifecycle state | BR-M-06 |
| `match_duration_min` | int | NN, in valid range | Match duration in minutes | BR-M-07 |

**Enum `match_status`:** `SCHEDULED`, `LIVE`, `COMPLETED`, `POSTPONED`, `CANCELLED`.

## 4b. Core entity: `match_history` (PUBLIC_HISTORICAL)

| Column | Type | Constraints | Description | Rule |
|---|---|---|---|---|
| `match_id` | string | PK, NN | Surrogate `H-<source match_id>` | DQ-H01/H02 |
| `match_year` | int | NN, 1990–2022 | Tournament year from source | DQ-H03 |
| `stage` | string | NN | Tournament stage | — |
| `home_team_id` / `away_team_id` | string | NN | Deterministic hash of team name | DQ-H01/H05 |
| `home_team_name` / `away_team_name` | string | NN | Original team names | — |
| `stadium_id` | string | — | Deterministic hash of `venue` | — |
| `venue` | string | — | Venue text as published | — |
| `home_goals` / `away_goals` | int | NN, ≥ 0 | Full-time goals | DQ-H04 |
| `total_goals` | int | — | Source-provided total | — |
| `result` | string | — | Source result category | — |
| `match_status` | string | NN | Derived `COMPLETED` (all records are final) | DQ-H06 |

Exact match dates, kickoff times, and durations are **not present** in the source and are intentionally null — they are never invented.

## 5. Core entity: `attendance_ticket`

| Column | Type | Constraints | Description | Rule |
|---|---|---|---|---|
| `ticket_id` | string | PK, NN | Unique ticket identifier | BR-A-02 |
| `match_id` | string | FK → match, NN | Referenced match | BR-A-04, BR-DQ-05 |
| `stadium_id` | string | FK → stadium, NN | Entry venue | BR-A-01 |
| `ticket_status` | enum | NN | Ticket/scan state | BR-A-06 |
| `entry_timestamp` | timestamp | NN | Gate entry time | BR-A-05 |
| `reported_attendance_count` | int | NN, ≥ 0 | Reported count for this record/aggregate | BR-A-03 |

**Enum `ticket_status`:** `VALID`, `USED`, `VOID`, `REJECTED`, `DUPLICATE_SCAN`.
**Derived check:** `reported_attendance_count > stadium.capacity` for the same match → `DQ-A03` FAIL. Duplicate `ticket_id` or repeated scan → `DQ-A02` FAIL.

## 6. Core entity: `transportation_trip`

| Column | Type | Constraints | Description | Rule |
|---|---|---|---|---|
| `trip_id` | string | PK, NN | Unique trip identifier | BR-T-01 |
| `vehicle_id` | string | NN | Vehicle identifier | BR-T-02 |
| `route_id` | string | NN | Route identifier | BR-T-02 |
| `origin` | string | NN | Origin location | — |
| `destination` | string | NN | Destination location | — |
| `departure_ts` | timestamp | NN | Departure time | BR-T-06 |
| `arrival_ts` | timestamp | NN | Arrival time (≥ departure) | BR-T-04, BR-T-06 |
| `passenger_count` | int | NN, ≥ 0 | Passengers carried | BR-T-03 |
| `match_id` | string | FK → match, NN | Associated match | BR-T-05 |
| `transport_status` | enum | NN | Trip state | BR-T-07 |

**Enum `transport_status`:** `SCHEDULED`, `IN_TRANSIT`, `COMPLETED`, `DELAYED`, `CANCELLED`.

---

## 7. Metadata columns

### 7.1 Bronze metadata (all raw datasets)

| Column | Type | Description |
|---|---|---|
| `run_id` | string | Ingestion run identifier |
| `source_system` | string | Generator / file source name |
| `source_file` | string | Original file name |
| `ingested_at` | timestamp | Ingestion time (wall clock, for audit) |
| `ingest_date` | string | Date partition derived from `ingested_at` |
| `platform_as_of` | timestamp | Fixed platform clock from generation config (deterministic) |
| `source_as_of` | timestamp | Dataset freshness from generation manifest; feeds DQ-G06 |
| `record_hash` | string | Hash of source row for lineage |

### 7.2 Silver metadata (all clean datasets)

| Column | Type | Description |
|---|---|---|
| `run_id` | string | Processing run identifier |
| `silver_version` | int | Dataset version |
| `quality_flag` | string | `OK`, `INVALID_VALUE`, `DUPLICATE_ISOLATED`, `REJECTED` (reserved) |
| `reject_reason` | string | Nullable reason: `INVALID_REQUIRED_VALUE`, `DUPLICATE`, or file-level rejection |

---

## 8. Derived Gold tables

### 8.1 `dq_finding`

| Column | Type | Description |
|---|---|---|
| `finding_id` | string | Unique finding identifier |
| `run_id` | string | Validation run |
| `rule_id`, `rule_version` | string | Rule identity/version |
| `dimension` | enum | Completeness/Uniqueness/Validity/Consistency/Integrity/Timeliness |
| `dataset`, `table_name`, `column_name` | string | Classification |
| `status` | enum | `PASS` / `FAIL` / `ERROR` |
| `checked_count`, `failed_count` | int | Counts |
| `severity` | enum | Critical/High/Medium/Low |
| `evidence` | struct/JSON | Offending values sample |
| `detected_at` | timestamp | Detection time |

### 8.2 `dq_issue`

| Column | Type | Description |
|---|---|---|
| `issue_id` | string | Unique issue identifier |
| `finding_id`, `rule_id` | string | Evidence link |
| `dataset_name`, `table_name`, `column_name` | string | Location |
| `issue_type`, `severity` | string/enum | Classification |
| `description` | string | Issue description |
| `detection_timestamp` | timestamp | Detection time |
| `status` | enum | `Open` / `In Progress` / `Resolved` |
| `recommended_action` | string | AI advisory (not executed) |
| `resolution_notes` | string | Human-authored |
| `verification_run_id` | string | Required before `Resolved` |

### 8.3 `dq_metric`

| Column | Type | Description |
|---|---|---|
| `run_id`, `dataset_name` | string | Key |
| `completeness_rate`, `uniqueness_rate`, `validity_rate`, `consistency_rate`, `timeliness_rate` | decimal (0–100) | Dimension rates |
| `integrity_violations`, `duplicate_count` | int | Counts |
| `base_score` | decimal (0–100) | Weighted score |
| `published_score` | decimal (0–100) | After critical override |
| `computed_at` | timestamp | Computation time |

### 8.4 `dataset_health`

| Column | Type | Description |
|---|---|---|
| `run_id`, `dataset_name` | string | Key |
| `health_status` | enum | `HEALTHY` / `DEGRADED` / `CRITICAL` |
| `open_issue_count` | int | Open issues |
| `critical_issue_count` | int | Critical issues |
| `published_score` | decimal | From `dq_metric` |

### 8.5 `audit_log`

| Column | Type | Description |
|---|---|---|
| `audit_id` | string | Unique audit identifier |
| `entity_type`, `entity_id` | string | Subject |
| `action` | string | e.g. `STATUS_CHANGE`, `AI_ANALYSIS` |
| `from_status`, `to_status` | string | Transition |
| `actor` | string | Human/system actor |
| `timestamp` | timestamp | Event time |
| `rationale` | string | Reason |
| `run_id_ref` | string | Related run |

---

## 9. Controlled defect inventory (generator → rule)

| Injected defect | Generator parameter | Target rule |
|---|---|---|
| Duplicate `match_id` | `duplicate_match_ids` | DQ-G02 / DQ-M01 |
| Invalid match date | `invalid_match_dates` | DQ-M03 |
| Missing team ID | `missing_team_ids` | DQ-M02 / DQ-G01 |
| Negative goals | `negative_scores` | DQ-M05 |
| Orphan `stadium_id` | `orphan_stadium_refs` | DQ-M04 / DQ-G05 |
| Attendance > capacity | `over_capacity` | DQ-A03 |
| Duplicate ticket scan | `duplicate_scans` | DQ-A02 |
| Orphan `match_id` (attendance) | `orphan_match_refs_att` | DQ-A04 / DQ-G05 |
| Negative passenger count | `negative_passengers` | DQ-T03 |
| Arrival before departure | `reversed_trip_times` | DQ-T04 |
| Orphan `match_id` (trip) | `orphan_match_refs_trip` | DQ-T05 / DQ-G05 |
| Stale record | `stale_records` | DQ-G06 |

Every generated manifest SHALL list the counts actually injected so tests can assert detection.
