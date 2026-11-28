# Software Requirements Specification (SRS)
## Saudi World Cup 2034 – AI Data Quality Assistant

| Field | Value |
|---|---|
| Document ID | SRS-SWC2034-DQ-002 |
| Version | 1.0 (Draft for Review) |
| Status | Derived from approved BRS v1.0 — awaiting review |
| Date | 2026-11-28 |
| Source document | `docs/business-requirements/BRS.md` |
| Next documents | Architecture Design, Data Dictionary, ERD, Source-to-Target Mapping |

> **Independence notice.** Independent educational / portfolio project. Not affiliated with FIFA or any official body. All operational data is **synthetic** and must be labeled as such everywhere.

---

## 1. Introduction

### 1.1 Purpose

This SRS translates the approved business requirements (BRS) into **testable software requirements**: functions, data contracts, quality rules, interfaces, metrics, AI guardrails, and non-functional targets. It is the authoritative input to architecture and implementation. It does **not** prescribe specific libraries or file layouts beyond the repository conventions already agreed.

### 1.2 Scope

A **local-first, batch** data engineering platform with an LLM-based interpretation layer, covering three domains:

1. Match Data.
2. Stadium and Attendance Data.
3. Transportation Data.

The platform ingests synthetic sources, lands them in a **Bronze** layer, cleans/validates into **Silver**, publishes curated datasets and DQ results into **Gold**, runs a deterministic **Data Quality Engine**, tracks issues, computes metrics, and exposes an **AI Data Quality Assistant** for grounded explanations and natural-language Q&A.

### 1.3 Document conventions

- `FR-xx` = Functional Requirement. `NFR-xx` = Non-Functional Requirement.
- `BR-xx` / `BR-*-*` = Business Requirement / rule from the BRS (see traceability in §12).
- **SHALL** = mandatory. **SHOULD** = recommended. **MAY** = optional.
- Priority: **P0** = required for V1, **P1** = desirable, **P2** = deferred / future.

### 1.4 Definitions

| Term | Definition in this project |
|---|---|
| **Run** | One execution of an ingestion/validation stage, identified by `run_id`. |
| **Rule** | A deterministic, versioned validation check with a unique `rule_id`. |
| **Finding** | The result of executing a rule: `PASS` or `FAIL` with counts and evidence. |
| **Issue** | A persisted record created from a `FAIL` finding, tracked through a lifecycle. |
| **Context payload** | The structured data passed to the LLM; never unrestricted platform access. |
| **Verified** | State where re-validation confirms the relevant rule now passes. |

---

## 2. Overall Description

### 2.1 System context

```text
[Synthetic generators / CSV / JSON]
            │  FR-01 ingestion (metadata recorded)
            ▼
        BRONZE (raw + source metadata) ──► audit log
            │  FR-03 PySpark standardization / cleaning
            ▼
        SILVER (clean, typed, deduplicated / isolated)
            │  FR-05 deterministic validation (DQ Engine)
            ├──► DQ findings ──► FR-06 issue records
            │                      │
            │                      ▼  FR-08 context preparation
            │                  [AI Assistant] ──► explanations / Q&A
            │                      │
            ▼                      ▼
        GOLD (analytics datasets + DQ metrics/issues/health reports)
            │
            ▼
        Dashboard-ready tables (Power BI consumes later)
```

### 2.2 Actors

| Actor | Type | Interaction |
|---|---|---|
| Data Engineer | Human | Runs pipelines, asks natural-language questions, investigates issues. |
| Data Steward / QA Reviewer | Human | Reviews findings, approves corrections, verifies and closes issues. |
| Platform Owner | Human | Approves scope and reviews outcomes. |
| Ingestion / Validation jobs | System | Produce runs, findings, issues, metrics. |
| AI Data Quality Assistant | System component | Analyzes findings and answers questions; **no write authority**. |
| LLM API | External service | Receives structured prompts; returns text/structured output. |

### 2.3 Operating environment (agreed decisions)

- Local execution: Python + PySpark + Delta Lake on the local filesystem.
- Code organized for Databricks compatibility (no Databricks runtime dependency in V1).
- Synthetic data for all three domains; no real event data.
- Batch only; no streaming, no ML models, no orchestration service.

### 2.4 Dependencies and assumptions

- Python and PySpark runnable locally; LLM API key optional (graceful degradation defined in §9.7).
- Dataset volumes modest; performance targets in §10 are for these volumes.
- Rule thresholds (capacity, date windows, SLA hours) are **configuration**, not hard-coded constants.

### 2.5 Use case model

```mermaid
graph LR
    DE((Data Engineer))
    DS((Data Steward))
    PO((Platform Owner))
    JOB[Ingestion / Validation jobs]
    AI[AI Assistant]

    DE --> UC1(UC-01 Ingest data)
    DE --> UC2(UC-02 Transform to Silver)
    DE --> UC3(UC-03 Validate data)
    DE --> UC8(UC-08 Ask NL question)
    JOB --> UC1
    JOB --> UC3
    DS --> UC4(UC-04 Review issue)
    DS --> UC5(UC-05 Apply correction)
    DS --> UC6(UC-06 Verify and resolve)
    UC3 --> AI
    UC4 --> AI
    UC8 --> AI
    PO --> UC7(UC-07 Review quality report)
```

### 2.6 Use case catalog

| UC ID | Actor | Goal | Trigger | FR coverage |
|---|---|---|---|---|
| UC-01 | Data Engineer / job | Ingest synthetic or file data into Bronze with metadata | New dataset available | FR-01, FR-02, FR-15 |
| UC-02 | Data Engineer | Standardize Bronze into Silver | Bronze published | FR-03, FR-04 |
| UC-03 | Data Engineer / job | Run DQ validation and create issues | Silver published or on demand | FR-05, FR-06, FR-07, FR-13, FR-15 |
| UC-04 | Data Steward | Review an issue and its AI analysis | Issue created | FR-08, FR-09, FR-11 |
| UC-05 | Data Steward | Apply an approved correction outside the assistant | Recommendation accepted | FR-11, NFR-10 |
| UC-06 | Data Steward | Verify and resolve an issue | Correction applied | FR-12, FR-15 |
| UC-07 | Platform Owner | Review quality status and trends | Reporting cycle | FR-13, FR-14 |
| UC-08 | Data Engineer | Ask a natural-language data quality question | Investigation need | FR-08, FR-10, FR-15 |
| UC-09 | Any user | See synthetic-data / non-affiliation disclaimer | First use or on request | §1, §9.5 |

### 2.7 Detailed use case specifications

**UC-03 — Validate data**

| Field | Value |
|---|---|
| Primary actor | Data Engineer / validation job |
| Preconditions | Silver datasets exist; `config/dq_rules.yaml` present with rule versions. |
| Main flow | 1) Create `run_id`. 2) Load rule catalog. 3) Execute each rule independently. 4) Persist findings with counts and evidence. 5) Create issues for `FAIL` findings. 6) Compute metrics and health status (incl. critical override). 7) Publish Gold DQ tables. 8) Write audit record. |
| Alternate flows | Rule error → record `ERROR`, continue other rules. Storage failure → mark run `FAILED`, no partial publication. |
| Postconditions | Findings, issues, metrics, and audit records exist and are queryable. |

**UC-06 — Verify and resolve issue**

| Field | Value |
|---|---|
| Primary actor | Data Steward |
| Preconditions | Issue is `In Progress`; a human correction has been applied. |
| Main flow | 1) Steward requests resolution. 2) System looks for a validation run covering the issue's `rule_id`. 3) Confirms rule returns `PASS`. 4) Sets status `Resolved`, stores `verification_run_id`, writes audit record. |
| Alternate flows | No verification run or rule still `FAIL` → transition rejected with explicit reason; status unchanged. AI assistant cannot perform this use case. |
| Postconditions | Issue resolved only with verification evidence. |

**UC-08 — Ask natural-language question**

| Field | Value |
|---|---|
| Primary actor | Data Engineer |
| Preconditions | At least one validation run exists. |
| Main flow | 1) Engineer asks a question. 2) System routes intent to allowlist Q1–Q8. 3) Controlled function returns structured data. 4) Context payload assembled with `evidence_refs`. 5) LLM called through provider interface. 6) Response validated and returned. 7) Query audited. |
| Alternate flows | Out-of-scope question → refusal listing available queries. LLM unavailable → evidence-only deterministic summary, marked `UNAVAILABLE`. |
| Postconditions | Answer is grounded in stored findings; no data modified. |

> Sequence diagrams and the ERD belong in `docs/diagrams/` during architecture design; use cases here define *what* the system does, not *how* components exchange messages.

---

## 3. External Interfaces

| ID | Interface | Description |
|---|---|---|
| IF-01 | Synthetic data source | Python generators emit CSV/JSON into `data/synthetic/` with a manifest. |
| IF-02 | File ingestion | CSV/JSON reader with schema validation and run metadata capture. |
| IF-03 | Lakehouse storage | Delta tables in Bronze/Silver/Gold, partitioned by domain and ingestion date. |
| IF-04 | LLM API | Prompt-in / structured-response-out over HTTPS. Provider abstracted behind an interface. |
| IF-05 | User interface | Command-line entry points for: ingest, transform, validate, analyze, ask, issue-status. |
| IF-06 | Audit store | Append-only audit records for runs, findings, issues, and status changes. |
| IF-07 | Reporting export | Gold-layer tables/CSV exports consumable by Power BI. |

**Interface control requirement:** The LLM SHALL NOT have direct access to storage, SQL execution, or the filesystem. All retrieval goes through controlled application functions (see §9.4).

---

## 4. Functional Requirements

### FR-01 — Data Ingestion (P0)

- **SHALL** ingest each supported domain from CSV/JSON and from synthetic generators using a repeatable, idempotent path.
- **SHALL** validate file existence, format, and expected columns before load.
- **SHALL** create a `run_id`, record `source_system`, `source_file`, `ingested_at`, `row_count`, and status (`RUNNING` / `SUCCESS` / `FAILED`) for every run.
- **SHALL** quarantine rejected files/records rather than silently dropping them.
- **Acceptance:** A re-run with identical inputs produces identical Bronze content apart from ingestion metadata; rejected inputs leave an auditable failure record.

### FR-02 — Bronze Storage (P0)

- **SHALL** write ingested records to Bronze with minimal transformation, preserving original values.
- **SHALL** append source metadata columns to every Bronze record.
- **SHALL** make Bronze append-only (no in-place mutation of historical records).
- **Acceptance:** Every Bronze row can be traced to a `run_id` and source file.

### FR-03 — Transformation / Standardization (P0)

- **SHALL** standardize data types, date/timestamp formats, string trimming/casing, and enumerated status values using PySpark.
- **SHALL** handle nulls per documented rules and isolate duplicates rather than silently overwrite them.
- **SHALL** produce Silver datasets with stable, versioned schemas.
- **Acceptance:** Silver schemas match the data dictionary; row reconciliation holds: `bronze_rows = silver_rows + rejected_rows + duplicate_isolated_rows`.

### FR-04 — Medallion Architecture (P0)

- **SHALL** maintain distinct Bronze, Silver, Gold layers with no cross-layer writes backward.
- **SHALL** publish to Gold only datasets and results that have passed validation or are explicitly marked as quarantined.
- **Acceptance:** Layer boundaries are verifiable from table metadata and code paths.

### FR-05 — Deterministic Validation (P0)

- **SHALL** execute the full rule catalog in §6 across all six DQ dimensions.
- **SHALL** record one finding per rule per run with `checked_count`, `failed_count`, severity, and evidence.
- **SHALL NOT** use the LLM to decide whether a rule passes or fails.
- **Acceptance:** Same input + same rule version + same config ⇒ same findings (reproducibility).

### FR-06 — Issue Detection and Recording (P0)

- **SHALL** create an issue record for every `FAIL` finding not already open for the same rule + dataset + run window.
- **SHALL** populate all mandatory fields defined in §8.1.
- **Acceptance:** No `FAIL` finding exists without a corresponding issue (or a documented suppression with rationale).

### FR-07 — Issue Classification (P0)

- **SHALL** assign `issue_type` from the rule's dimension/type and `severity` from the severity model in §6.3.
- **Acceptance:** Severity distribution is computable by dataset, dimension, and severity.

### FR-08 — AI Context Supply (P0)

- **SHALL** construct a structured context payload containing only: relevant findings, issue details with evidence, dataset/schema metadata, rule definitions, dataset health summary, and the allowlisted query catalog.
- **SHALL** exclude raw unrestricted data access and credentials from the payload.
- **Acceptance:** Every LLM call is auditable with a `context_ref` listing the finding IDs used.

### FR-09 — AI Analysis Generation (P0)

- **SHALL** generate, per issue: description, severity acknowledgment, affected dataset/table/column, potential root causes, potential business impact, recommended corrective actions, evidence references, and an uncertainty note.
- **SHALL** label confirmed findings separately from potential causes.
- **Acceptance:** 100% of generated analyses contain `evidence_refs` pointing to real finding IDs; no analysis claims a metric absent from context.

### FR-10 — Natural Language Interaction (P0)

- **SHALL** accept natural-language questions and route them to **predefined** query functions (§9.4).
- **SHALL** refuse questions requiring data not available through the allowlist, with an explicit explanation.
- **SHALL NOT** accept or execute AI-generated SQL.
- **Acceptance:** All eight baseline questions in §9.4 return answers grounded in stored data.

### FR-11 — Issue Management (P0)

- **SHALL** support exactly three states: `Open` → `In Progress` → `Resolved`, with logged transitions.
- **SHALL** retain `resolution_notes` and actor for every transition.
- **Acceptance:** State history is complete for every issue.

### FR-12 — Resolution Verification (P0)

- **SHALL** block transition to `Resolved` unless a re-validation run shows the related rule `PASS` for the affected dataset/scope.
- **SHALL** record the verifying `run_id` on resolution.
- **Acceptance:** No issue can be `Resolved` without a passing verification run ID in its audit trail.

### FR-13 — Quality Metrics (P0)

- **SHALL** compute the metrics and score defined in §7 for every validation run and per dataset.
- **SHALL** publish per-dimension values alongside any overall score.
- **Acceptance:** Critical-failure override in §7.3 is demonstrable with a seeded test case.

### FR-14 — Reporting Outputs (P1)

- **SHALL** publish Gold tables: match analytics, attendance analytics, transportation analytics, DQ metrics, DQ issues, dataset health reports.
- **SHALL** export in a Power BI-friendly form (flat tables / CSV) without embedding report visuals in V1.
- **Acceptance:** Each table has documented columns and a refresh run_id.

### FR-15 — Auditability (P0)

- **SHALL** append audit records for: ingestion runs, validation executions, findings, issue creation, status changes, AI analyses, and assistant queries.
- **Acceptance:** Audit records are append-only and include timestamp + actor + rationale.

---

## 5. Data Requirements

### 5.1 Logical entities

```text
Stadium(1) ──< Match >── Attendance/Ticket
                 │
                 └──< TransportationTrip
```

### 5.2 Core schemas (Silver-level logical contract)

**Match**

| Column | Type | Nullable | Rule ref |
|---|---|---|---|
| `match_id` | string | No | BR-M-01, BR-DQ-02 |
| `home_team_id` | string | No | BR-M-02 |
| `away_team_id` | string | No | BR-M-02 |
| `match_date` | date | No | BR-M-03 |
| `match_time` | string/time | No | BR-M-03 |
| `stadium_id` | string | No | BR-M-04, BR-DQ-05 |
| `home_team_score` | int | No | BR-M-05 |
| `away_team_score` | int | No | BR-M-05 |
| `match_status` | string (enum) | No | BR-M-06 |
| `match_duration_min` | int | No | BR-M-07 |

**Stadium**

| Column | Type | Nullable | Rule ref |
|---|---|---|---|
| `stadium_id` | string | No | PK |
| `stadium_name` | string | No | BR-A-01 |
| `city` | string | No | BR-A-01 |
| `capacity` | int (> 0) | No | BR-A-01 |

**Attendance / Ticket**

| Column | Type | Nullable | Rule ref |
|---|---|---|---|
| `ticket_id` | string | No | BR-A-02 |
| `match_id` | string | No | BR-A-04, BR-DQ-05 |
| `stadium_id` | string | No | BR-A-01 |
| `ticket_status` | string (enum) | No | BR-A-06 |
| `entry_timestamp` | timestamp | No | BR-A-05 |
| `reported_attendance_count` | int | No | BR-A-03 |

**TransportationTrip**

| Column | Type | Nullable | Rule ref |
|---|---|---|---|
| `trip_id` | string | No | BR-T-01 |
| `vehicle_id` | string | No | BR-T-02 |
| `route_id` | string | No | BR-T-02 |
| `origin` | string | No | — |
| `destination` | string | No | — |
| `departure_ts` | timestamp | No | BR-T-06 |
| `arrival_ts` | timestamp | No | BR-T-04, BR-T-06 |
| `passenger_count` | int (>= 0) | No | BR-T-03 |
| `match_id` | string | No | BR-T-05 |
| `transport_status` | string (enum) | No | BR-T-07 |

### 5.3 Metadata requirements

Every dataset SHALL have documented: dataset name, source, format, collection method, update frequency, description, owner (where applicable), and a `data_classification` of `SYNTHETIC` or `PUBLIC_HISTORICAL` (future). Bronze rows SHALL carry `run_id`, `source_file`, `source_system`, `ingested_at`, `platform_as_of`, `source_as_of`, and `record_hash`. `platform_as_of` and `source_as_of` make timeliness validation deterministic while `ingested_at` remains wall-clock for audit.

### 5.4 Synthetic generation requirements

- Generators SHALL be deterministic given a seed (`config/generation.yaml`).
- Generators SHALL be able to inject controlled defects for every rule in §6 (e.g., duplicate IDs, attendance > capacity, negative passengers, arrival before departure, orphan FKs, invalid timestamps, stale records) so each rule is testable.
- Generated files SHALL include a manifest with seed, row counts, and injected-defect inventory.

### 5.5 Source-to-target mapping

Detailed mapping is deferred to a separate `docs/data-dictionary/` document. SRS constraint: Bronze preserves source names; Silver applies the canonical names above; Gold adds derived/aggregate fields only.

---

## 6. Data Quality Engine Specification

### 6.1 Rule catalog (deterministic)

| Rule ID | Dimension | Applies to | Check | Severity if FAIL |
|---|---|---|---|---|
| DQ-G01 | Completeness | all | Required fields non-null | High |
| DQ-G02 | Uniqueness | all | Declared PK unique | High |
| DQ-G03 | Validity | all | Type/format/range/enum valid | Medium |
| DQ-G04 | Consistency | timestamp pairs | Ordering/contradiction checks | High |
| DQ-G05 | Referential Integrity | all FKs | FK exists in parent | Critical |
| DQ-G06 | Timeliness | all | Arrival within configured SLA | Medium |
| DQ-M01..M07 | domain | Match | BR-M-01..07 | per §6.3 |
| DQ-A01..A06 | domain | Attendance | BR-A-01..06 | per §6.3 |
| DQ-T01..T07 | domain | Transportation | BR-T-01..07 | per §6.3 |

Each rule SHALL have: `rule_id`, `version`, `dimension`, `description`, `severity_default`, `threshold/config ref`, and a deterministic implementation.

### 6.2 Finding record schema

| Field | Description |
|---|---|
| `finding_id` | Unique per rule × run × dataset |
| `run_id` | Validation run identifier |
| `rule_id`, `rule_version` | Rule identity and version |
| `dimension`, `dataset`, `table_name`, `column_name` | Classification |
| `status` | `PASS` / `FAIL` |
| `checked_count`, `failed_count` | Counts |
| `severity` | Critical/High/Medium/Low |
| `evidence` | Structured sample of offending rows/values (no raw secrets) |
| `detected_at` | Timestamp |

### 6.3 Severity model

| Severity | Criteria | Examples |
|---|---|---|
| **Critical** | Blocks publication; corrupts cross-dataset truth | Orphan FK, match with invalid stadium, attendance linked to nonexistent match |
| **High** | Significant distortion of analytics | Duplicate PKs, attendance > capacity, arrival before departure, missing required IDs |
| **Medium** | Localized/limited distortion | Invalid enum value, negative passenger count, stale dataset |
| **Low** | Cosmetic / minor | Formatting inconsistency with no analytical effect |

Severity SHALL be configurable per rule; defaults above apply unless overridden in `config/dq_rules.yaml`.

### 6.4 Execution contract

- Validation runs in batch after Silver is published.
- Rules are independent and idempotent; a failed rule does not stop other rules.
- Rule configuration and version are captured in run metadata for reproducibility.

---

## 7. Quality Metrics and Scoring

### 7.1 Definitions (computed per dataset per run)

| Metric | Formula |
|---|---|
| Completeness Rate | `non_null_required_values / total_required_values × 100` |
| Uniqueness Rate | `records_satisfying_uniqueness / total_records × 100` |
| Validity Rate | `valid_values / applicable_values × 100` |
| Consistency Rate | `consistent_records / applicable_records × 100` |
| Referential Integrity Violations | `count(records with orphan FK)` |
| Duplicate Record Count | `count(duplicate records by PK)` |
| Timeliness Rate | `datasets_within_SLA / expected_datasets × 100` |

### 7.2 Overall score

```text
base_score = 0.20*Completeness + 0.20*Uniqueness + 0.25*Validity
           + 0.15*Consistency + 0.15*IntegrityScore + 0.05*Timeliness
```

Where `IntegrityScore = max(0, 100 − min(100, violations_per_1000_records × 10))`. Weights SHALL be configurable and documented.

### 7.3 Critical-failure override (mandatory)

Publishing a single averaged number is **prohibited** without per-dimension values. Additionally:

- If any **Critical** issue is open for a dataset, that dataset's `health_status` SHALL be `CRITICAL` and its published score SHALL be capped at **49**, regardless of `base_score`.
- If any **High** issue is open, `health_status` SHALL be `DEGRADED`.
- Otherwise `health_status` SHALL be `HEALTHY`.

This satisfies BR-DQ-07: a high average cannot hide a critical failure.

### 7.4 Trend data

Each run SHALL append a metric snapshot keyed by `run_id` and `dataset` so trends are computable over time.

---

## 8. Issue Record and Lifecycle

### 8.1 Mandatory issue fields

| Field | Type / note |
|---|---|
| `issue_id` | Unique, generated |
| `dataset_name`, `table_name`, `column_name` | Column nullable where not applicable |
| `issue_type` | From rule dimension/type |
| `severity` | §6.3 |
| `description` | From finding |
| `detection_timestamp` | From run |
| `status` | `Open` / `In Progress` / `Resolved` |
| `recommended_action` | From AI analysis (advisory only) |
| `resolution_notes` | Human-authored |
| `finding_id`, `rule_id` | Evidence link |
| `verification_run_id` | Required before resolution |

### 8.2 State machine

```text
[FAIL finding] ──create──> Open ──claim──> In Progress ──verify PASS──> Resolved
                            │                  │
                            └──── reopen ──────┘  (if re-validation fails)
```

### 8.3 Verification gate (FR-12)

A transition to `Resolved` SHALL be rejected unless:
1. A new validation run exists with `status = SUCCESS`, and
2. The rule identified by `issue.rule_id` returns `PASS` for the affected dataset/scope in that run, and
3. The `verification_run_id` is stored on the issue and in the audit record.

### 8.4 Audit record schema

`audit_id`, `entity_type`, `entity_id`, `action`, `from_status`, `to_status`, `actor`, `timestamp`, `rationale`, `run_id_ref`.

---

## 9. AI Data Quality Assistant Specification

### 9.1 Component separation (mandatory)

The following SHALL be separate modules/components:

1. **Data retrieval** — controlled functions returning predefined datasets/views.
2. **Validation-result retrieval** — controlled functions returning findings/issues/metrics.
3. **Context preparation** — assembles the structured payload, enforces size limits, attaches evidence refs.
4. **LLM prompting** — provider abstraction + prompt templates.
5. **Response generation** — validates and formats the LLM output before display.

Rationale: testability, safety, and swappability of the LLM provider.

### 9.2 Context payload contract

```json
{
  "platform_context": {
    "datasets": [{"name": "...", "classification": "SYNTHETIC", "row_count": 0, "health_status": "..."}],
    "rules": [{"rule_id": "...", "description": "...", "severity_default": "..."}],
    "metric_snapshot": {"run_id": "...", "per_dataset": {}}
  },
  "issue_context": {
    "issue_id": "...", "finding_ids": ["..."], "rule_id": "...",
    "dimension": "...", "evidence": {}, "severity": "..."
  },
  "query_context": {"allowlisted_queries": ["Q1", "..."]},
  "evidence_refs": ["finding:..."]
}
```

The payload SHALL NOT include credentials, filesystem paths, unrestricted table dumps, or arbitrary SQL.

### 9.3 Response contract

The assistant output SHALL contain: `issue_id` (if applicable), `confirmed_findings[]`, `potential_causes[]`, `potential_impact[]`, `recommended_actions[]`, `evidence_refs[]`, `uncertainty_note`, and `human_control_statement` ("No source data was modified; no issue was resolved by the assistant").

### 9.4 Allowlisted natural-language queries

| ID | Example question | Controlled function returns |
|---|---|---|
| Q1 | "What are the critical data quality issues?" | Open issues with severity Critical |
| Q2 | "Which dataset has the most duplicates?" | Duplicate counts by dataset |
| Q3 | "Why does attendance exceed capacity?" | Attendance findings + evidence (capacity, reported count, duplicate scans) |
| Q4 | "What causes invalid transportation records?" | Transportation findings grouped by rule |
| Q5 | "Which tables have missing values?" | Completeness findings by table/column |
| Q6 | "What is the overall data quality status?" | Metric snapshot + health_status per dataset |
| Q7 | "What is the downstream impact?" | Domain-to-Gold lineage mapping + affected metrics |
| Q8 | "How do I investigate this issue?" | Rule definition, evidence, recommended steps |

Any question outside this set SHALL be answered with a refusal explaining the available query set. Routing SHALL use intent classification over the allowlist, not free-form query generation.

### 9.5 Grounding rules

- Confirmed findings MUST come from stored findings; potential causes MUST be phrased as hypotheses.
- No invented metrics, issue IDs, or rule IDs.
- If context is insufficient, the assistant SHALL state what is missing instead of guessing.
- Every response SHALL include `evidence_refs`.

### 9.6 Safety enforcement points

| Rule | Enforcement |
|---|---|
| No arbitrary SQL | Query layer exposes only named functions; no SQL string is accepted from the LLM. |
| No data modification | Assistant interfaces are read-only at the type/API level. |
| No false resolution | Resolution endpoint requires verification evidence; assistant cannot call it. |
| Not affiliated with FIFA | Prompt system instruction + response disclaimer on request. |

### 9.7 LLM provider and fallback

- Provider SHALL be abstracted behind an interface so it can be swapped via configuration.
- If no API key is available, the system SHALL degrade gracefully: deterministic findings and issue records remain fully available; AI analysis is marked `UNAVAILABLE` and the assistant returns evidence-only summaries without LLM claims.
- Provider, model name, and configuration SHALL come from environment/config, never source code.

---

## 10. Non-Functional Requirements

| ID | Requirement | Measurable target / evidence |
|---|---|---|
| NFR-01 | Reliability | Failed runs marked `FAILED`; rejected records quarantined; row reconciliation holds for every run. |
| NFR-02 | Scalability | Partitioned Delta writes by domain + date; same code path works at 10× synthetic volume. |
| NFR-03 | Maintainability | Modular packages per repo structure; docstrings on public functions; per-module README or doc header. |
| NFR-04 | Performance | Full validation of synthetic volumes completes within **5 minutes** on the stated local environment. |
| NFR-05 | Data integrity | Bronze immutable after write; hash/row-count reconciliation between layers. |
| NFR-06 | Security | API keys in environment variables / ignored `.env`; no secrets in code, logs, or Git history. |
| NFR-07 | Explainability | 100% of AI outputs include `evidence_refs` resolvable to stored findings. |
| NFR-08 | Auditability | 100% of issue status changes have audit records with actor + timestamp + rationale. |
| NFR-09 | Reproducibility | Same input + seed + config + rule version ⇒ identical findings and metrics; run metadata records all versions. |
| NFR-10 | AI safety | No write-back path exists from assistant to source/Silver; no arbitrary SQL endpoint; resolution gate enforced server-side. |

---

## 11. Error Handling

- **Ingestion failure:** record `FAILED` run with error detail; do not publish partial Bronze data as complete.
- **Schema mismatch:** reject file to quarantine; emit finding of type `SCHEMA_MISMATCH`.
- **Rule execution error:** mark that rule `ERROR` (distinct from `FAIL`), continue other rules, log stack trace to audit.
- **LLM failure / timeout:** return deterministic evidence-only summary; never fabricate analysis.
- **Resolution rejection:** return explicit reason (missing verification run / rule not passing).

---

## 12. Traceability Matrix

| BRS requirement | SRS / FR coverage |
|---|---|
| BR-01 ingestion | FR-01, IF-01/02 |
| BR-02 raw preservation | FR-02, §5.3 |
| BR-03 standardization | FR-03 |
| BR-04 layer separation | FR-04, §2.1 |
| BR-05 deterministic validation | FR-05, §6 |
| BR-06 issue recording | FR-06, §8 |
| BR-07 classification | FR-07, §6.3 |
| BR-08 context supply | FR-08, §9.2 |
| BR-09 AI analysis | FR-09, §9.3 |
| BR-10 NL interaction | FR-10, §9.4 |
| BR-11 issue lifecycle | FR-11, §8.2 |
| BR-12 verification | FR-12, §8.3 |
| BR-13 metrics | FR-13, §7 |
| BR-14 reporting | FR-14, IF-07 |
| BR-15 auditability | FR-15, §8.4 |
| BR-AI-01..06 | §9.2–9.6, NFR-07, NFR-10 |
| BR-DQ-07 | §7.3 |
| BRS §8 boundaries | §2.3, §10 |

---

## 13. Acceptance Outline (to be expanded in test plan)

| Phase | Acceptance evidence |
|---|---|
| Data generation | Deterministic output from seed; injected defects match manifest. |
| Ingestion | Run metadata complete; quarantine behavior demonstrated. |
| Transformation | Row reconciliation; Silver schema matches data dictionary. |
| DQ Engine | Each rule has a PASS case and a FAIL case with seeded data. |
| Metrics | Critical-failure override demonstrated. |
| Issue management | Full lifecycle incl. rejected premature resolution. |
| AI assistant | Eight allowlisted questions answered with valid `evidence_refs`; out-of-scope question refused; no-write-back verified. |
| Audit/reporting | Gold tables complete; audit trail reconstructable for a chosen issue. |

---

## 14. Open Items Requiring Confirmation

These do not block architecture work; defaults are proposed.

| ID | Item | Proposed default |
|---|---|---|
| OI-01 | LLM provider / model | Configurable; no provider fixed in SRS. |
| OI-02 | Exact SLA hours for timeliness | 24h for all domains. |
| OI-03 | Event date window for validity | Configurable in `config/dq_rules.yaml`. |
| OI-04 | Numeric capacity values per stadium | Defined by synthetic stadium dataset. |
| OI-05 | Power BI `.pbix` deliverable | Deferred to Phase 7; V1 = dashboard-ready tables. |
| OI-06 | Severity weight overrides | Allowed via config; defaults in §6.3. |

---

*Next: Architecture Design and data design (ERD, data dictionary, source-to-target mapping), then implementation by phase.*
