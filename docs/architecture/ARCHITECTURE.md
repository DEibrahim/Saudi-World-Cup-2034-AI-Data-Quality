# Architecture Design
## Saudi World Cup 2034 – AI Data Quality Assistant

| Field | Value |
|---|---|
| Document ID | ARCH-SWC2034-DQ-003 |
| Version | 1.0 (Draft for Review) |
| Status | Based on approved BRS + SRS |
| Sources | `BRS.md`, `SRS.md` |
| Related | `docs/diagrams/ARCHITECTURE_DIAGRAMS.md`, `docs/data-dictionary/` |

> Independent educational / portfolio project. Not affiliated with FIFA or any official body. All operational data is **synthetic**.

---

## 1. Purpose and design drivers

This document describes **how** the platform is organized to satisfy the SRS. It is the bridge between requirements and code.

Design drivers (from the master scope and SRS):

1. Batch processing only; no streaming.
2. Medallion (Bronze / Silver / Gold) Lakehouse with Delta Lake.
3. Deterministic validation is authoritative; LLM interprets only.
4. Local-first development with a verified Databricks deployment target.
5. Synthetic data for all domains, clearly labeled.
6. Modular, testable, reproducible components.
7. AI has **read-only** access and no query-generation power.

---

## 2. Architecture principles

| Principle | Consequence in this design |
|---|---|
| Data before AI | Ingestion, Silver, DQ engine, and metrics are built and tested before the assistant is enabled. |
| Separation of concerns | Data retrieval, validation retrieval, context prep, prompting, and response generation are separate modules. |
| Raw immutability | Bronze is append-only; corrections happen in a new Silver version, never by rewriting source. |
| Determinism | Rules are versioned config + code; same input ⇒ same findings. |
| Evidence-first AI | Every AI output carries `evidence_refs` to stored finding IDs. |
| Human control | Only a Data Steward can resolve an issue, and only after verification. |
| No unnecessary tech | No Kafka, ML, Airflow, Docker, or CI/CD in V1. |

---

## 3. Component overview

```mermaid
graph TD
    subgraph SRC[Sources]
        G1[Synthetic generators]
        G2[CSV / JSON files]
    end

    subgraph ING[Ingestion - FR-01]
        I1[Format validator]
        I2[Run metadata recorder]
        I3[Quarantine handler]
    end

    subgraph BRZ[Bronze - FR-02]
        B1[(Delta: bronze_*)]
    end

    subgraph PROC[Processing - FR-03]
        P1[PySpark standardization]
        P2[Type / null / enum handling]
        P3[Duplicate isolation]
    end

    subgraph SIL[Silver - FR-04]
        S1[(Delta: silver_*)]
    end

    subgraph DQ[DQ Engine - FR-05/06/07/13]
        D1[Rule registry]
        D2[Rule executor]
        D3[Finding store]
        D4[Issue manager]
        D5[Metrics calculator]
    end

    subgraph AI[AI Assistant - FR-08/09/10]
        A1[Controlled data retrieval]
        A2[Context preparation]
        A3[Prompt templates]
        A4[LLM provider interface]
        A5[Response validator]
    end

    subgraph GOL[Gold - FR-14]
        O1[(Delta: gold_analytics_*)]
        O2[(Delta: gold_dq_*)]
        O3[(Delta: gold_dataset_health)]
    end

    subgraph CON[Consumers]
        C1[Data Engineer CLI]
        C2[Data Steward CLI]
        C3[Power BI - later]
    end

    G1 --> I1
    G2 --> I1
    I1 --> I2 --> B1
    I1 --> I3
    B1 --> P1 --> P2 --> P3 --> S1
    S1 --> D2
    D1 --> D2
    D2 --> D3
    D3 --> D4
    D3 --> D5
    D4 --> O2
    D5 --> O2
    D5 --> O3
    S1 --> O1
    D3 --> A1 --> A2 --> A3 --> A4 --> A5 --> C1
    A5 --> C2
    O2 --> C3
    O3 --> C3
```

### 3.1 Component responsibilities

| Component | Owns | Does not own |
|---|---|---|
| Synthetic generators | Deterministic data + injected defects + manifest | Writing to Bronze |
| Ingestion | Format validation, run metadata, quarantine | Transformation decisions |
| Bronze store | Raw preservation, lineage columns | Cleaning |
| Processing | Typing, null handling, enum normalization, duplicate isolation | Quality judgments |
| DQ Engine | Rules, findings, issues, metrics, severity | Data modification |
| Issue manager | Lifecycle, verification gate, audit | Applying corrections |
| AI Assistant | Explanation, Q&A over allowlist | Validation, writes, SQL execution |
| Gold store | Curated analytics + DQ outputs | Source-of-truth raw data |

---

## 4. Batch data flow

```mermaid
sequenceDiagram
    participant G as Synthetic / files
    participant ING as Ingestion
    participant BZ as Bronze
    participant PR as PySpark processing
    participant SV as Silver
    participant DQ as DQ Engine
    participant IS as Issue manager
    participant AI as AI Assistant
    participant GD as Gold

    G->>ING: dataset + manifest
    ING->>ING: validate format/schema, create run_id
    ING->>BZ: append raw + metadata
    BZ->>PR: read by run_id
    PR->>PR: type/null/enum standardization, isolate duplicates
    PR->>SV: publish versioned Silver
    SV->>DQ: execute rule catalog (versioned)
    DQ->>DQ: store findings + compute metrics
    DQ->>IS: create issues for FAIL findings
    IS->>GD: issues + audit trail
    DQ->>GD: metrics + health status
    DQ->>AI: structured context with evidence_refs
    AI->>AI: prompt -> LLM -> validate response
    AI-->>GD: (read-only) analysis stored with evidence
    SV->>GD: curated analytics tables
```

---

## 5. Storage design

### 5.1 Medallion layers

| Layer | Naming | Format | Partitioning | Mutability |
|---|---|---|---|---|
| Bronze | `bronze_<domain>_<entity>` | Delta | `ingest_date` | Append-only |
| Silver | `silver_<domain>_<entity>` | Delta | `match_date` / `event_date` | Versioned overwrite by run |
| Gold | `gold_<subject>` | Delta (+ CSV export) | `run_id` / `metric_date` | Versioned append |

### 5.2 Common metadata columns

Bronze rows add: `run_id`, `source_system`, `source_file`, `ingested_at`, `ingest_date`, `platform_as_of`, `source_as_of`, `record_hash`. `platform_as_of` and `source_as_of` make the timeliness rule (DQ-G06) deterministic; `ingested_at` remains wall-clock for audit.

Silver rows add: `run_id`, `silver_version`, `quality_flag`, `reject_reason` (nullable).

Gold rows add: `run_id`, `published_at`.

### 5.3 Schema and evolution

- Canonical Silver schemas are defined in `docs/data-dictionary/DATA_DICTIONARY.md`.
- Schema drift in source → rejected to quarantine with finding `SCHEMA_MISMATCH`.
- Delta schema is explicit; no implicit column addition in Silver.

### 5.4 Why Delta Lake (trade-off)

**Chosen:** Delta Lake on local filesystem.
**Reason:** ACID writes, time travel, schema enforcement, and audit-friendly version history — all needed for reproducibility and BR-15. Code remains compatible with Databricks without requiring a workspace.
**Cost:** extra dependency and local storage overhead; no Unity Catalog or shared governance in V1. Accepted for portfolio scope.

---

## 6. Component design detail

### 6.1 Ingestion (`ingestion/`)

- One module per domain: `match/`, `attendance/`, `transportation/`.
- Reads CSV/JSON or calls a generator; validates column set and basic types.
- Emits a run record: `run_id`, `dataset`, `status`, `row_count`, `error_detail`.
- Idempotency: re-running with the same input and seed produces identical payloads; metadata differs.

### 6.2 Processing (`databricks/silver/` style jobs, run locally)

- PySpark jobs: cast types, parse timestamps to ISO 8601, trim/case strings, map enums.
- Null policy: required fields → `reject` to quarantine; optional fields → flagged, not dropped.
- Duplicates: detected by business key; first occurrence retained by deterministic ordering (`record_hash`, then `source_file`), rest isolated with `quality_flag = DUPLICATE_ISOLATED`.
- Rows with null/unparseable required values are retained with `quality_flag = INVALID_VALUE` (not dropped), so the DQ Engine can detect them. Logical defects (negative counts, reversed timestamps, orphan FKs) stay `OK` deliberately.
- Row reconciliation is mandatory (see `SOURCE_TO_TARGET.md`).

### 6.3 Data Quality Engine (`data_quality/`)

- `rules/`: the catalog loader and deterministic check implementations (not_null, unique, fk_exists, value/date/timestamp checks, capacity join, freshness). Rules are registered in `config/dq_rules.yaml` with `rule_id`, `version`, `severity`, `dimension`, and `check`.
- `validation/`: orchestrates 25 rules per run, produces one finding per rule, and writes `gold_dq_finding`.
- `issue_management/`: creates one `Open` issue per new FAIL finding and writes `gold_issue` + audit records. Status transitions and the verification gate are Phase 7.
- `metrics/`: computes §7 SRS metrics and the critical-failure override from findings and open issues.
- Rule execution uses PySpark; the small result tables are written with `deltalake` to avoid local Python-worker instability while remaining Spark-readable.

> Python packages use underscores (`data_generation`, `data_quality`) so they are importable as dotted modules.

Rule execution contract: `(dataset, rule_id, config) → Finding(status, checked_count, failed_count, evidence)`.

### 6.4 Issue management

State machine: `Open → In Progress → Resolved`, with `reopen` on regression. Illegal transitions, missing verification, and failed verification are rejected with stable error codes. Every transition writes an audit record. The verification gate is enforced in the **issue manager API** (CLI: `python -m data_quality.issue_management.manage_issue`), not in the AI layer.

### 6.5 AI Assistant (`ai_assistant/`)

Five separated layers (SRS §9.1). The assistant routes questions to the Q1–Q8 allowlist with deterministic keyword matching (no LLM-generated SQL), validates every response against the context's `evidence_refs`, and rejects resolution claims or fabricated issue IDs. All AI activity is appended to `gold_audit_log`.

| Layer | Responsibility | Safety boundary |
|---|---|---|
| `context/` | Controlled data + validation retrieval, payload assembly | Only predefined functions; no SQL strings |
| `prompts/` | Issue-analysis template, Q&A template, system instruction | Includes grounding + non-affiliation instructions |
| `llm/` | Provider abstraction, config from env | No secrets in code; timeout handling |
| `assistant.py` | Orchestration, response validation | Ensures `evidence_refs`, refuses out-of-scope queries |
| Response validator | Checks schema, evidence refs, forbidden claims | Blocks "resolved" claims and invented metrics |

LLM fallback: if no key/provider, return evidence-only deterministic summary marked `UNAVAILABLE`.

### 6.6 Gold outputs

- `gold_match_analytics`, `gold_attendance_analytics`, `gold_transportation_analytics`.
- `gold_dq_metrics`, `gold_dq_issues`, `gold_dataset_health`.
- Flat, documented columns for later Power BI consumption.

---

## 7. Configuration and reproducibility

| File | Contents |
|---|---|
| `config/generation.yaml` | seed, row counts, injected defect inventory |
| `config/datasets.yaml` | dataset registry: source files, formats, classification, Bronze table names (column contracts live in `ingestion/<domain>/schema.py`) |
| `config/dq_rules.yaml` | rule IDs, versions, thresholds, severities, weights |
| `config/llm.yaml` | provider name, model, timeouts (no keys) |
| `config/scoring.yaml` | dimension weights, critical score cap |

**Local Spark setup:** `databricks/common.py` repairs a stale `JAVA_HOME`, locates `winutils.exe`/`hadoop.dll`, and passes the required JVM flags. Overrides: `SPARK_JAVA_HOME`, `HADOOP_HOME`, `SPARK_MASTER`. The code path is unchanged on Databricks.

Reproducibility requires recording in every run: code version/commit, config versions, rule versions, seed, input file hashes.

---

## 8. Security and secrets

- API keys only via environment variables (or ignored `.env`); `.gitignore` excludes them.
- No secrets in prompts, logs, findings, or audit records.
- LLM payload excludes filesystem paths and credentials.
- Assistant interfaces are read-only at the API/type level; no write-back path exists.

---

## 9. Error handling and failure semantics

| Failure | Behavior |
|---|---|
| Missing / malformed source file | Run `FAILED`; file quarantined; audit record written |
| Schema mismatch | Record `SCHEMA_MISMATCH` finding; reject file |
| Rule execution error | Rule marked `ERROR`; other rules continue |
| Storage / write failure | Batch aborted before Gold publication; no partial publish |
| LLM timeout / error | Evidence-only fallback; no fabricated analysis |
| Premature resolution request | Rejected with reason; status unchanged |

---

## 10. Audit and lineage

Audit records cover: ingestion runs, validation executions, findings, issue creation, status changes, AI analyses, and assistant queries. Each record has `timestamp`, `actor`, `rationale`, and related `run_id`. Lineage is reconstructed via `run_id` + `record_hash` from source → Bronze → Silver → Gold.

---

## 11. Testing strategy

| Level | Location | Focus |
|---|---|---|
| Unit | `tests/unit/` | Generators, type conversion, rule logic, scoring formula |
| Data quality | `tests/data_quality/` | PASS/FAIL cases for every rule; critical override |
| Integration | `tests/integration/` | Bronze→Silver→Gold, issue lifecycle, verification gate |
| AI | `tests/unit/` (assistant) | Evidence refs, allowlist routing, refusal, fallback, no-write-back |

---

## 12. Performance considerations

- Partition Delta tables by date/domain to limit scan scope.
- Use Spark SQL for set-based rules; avoid row-by-row Python UDFs.
- Cache rule config; avoid repeated file parsing.
- Target: full validation within 5 minutes for synthetic volumes (SRS NFR-04).

---

## 13. Explicitly deferred

Kafka, ML/anomaly models, Airflow, Docker, CI/CD, RAG over large doc sets, multi-user auth, production deployment, and `.pbix` report authoring. These require a defined requirement before introduction.

---

## 14. Architecture decision log

| ID | Decision | Rationale | Trade-off |
|---|---|---|---|
| AD-01 | Local-first, Databricks-compatible | Self-contained portfolio; no paid workspace | No managed governance |
| AD-02 | Synthetic data for all domains | Honest, reproducible, no external dependency | No real-world variability |
| AD-03 | Delta Lake for all layers | ACID, time travel, audit, reproducibility | Extra dependency locally |
| AD-04 | Deterministic DQ, LLM interpretation only | Trust and testability | Less "intelligent" detection |
| AD-05 | Controlled query allowlist, no AI SQL | Safety (NFR-10) | Limited free-form Q&A |
| AD-06 | Critical-failure score cap | No hiding failures behind averages | Score less "smooth" |
| AD-07 | Verification gate in issue manager API | Human control, non-bypassable | Extra step to close issues |
| AD-08 | Spark 3.5 + Delta 3.2 instead of Spark 4.x | Spark 4.x bundles Hadoop 3.4 whose Windows native DLL is unavailable; Spark 3.5/Hadoop 3.3 works with standard winutils | Older Spark line, still Databricks-compatible in API |
| AD-09 | Deterministic keyword routing for Q1–Q8 | No LLM-generated SQL; every answer is traceable to stored finding IDs | Less flexible phrasing than free-form intent classification |
| AD-10 | Databricks notebook + SQL as the reporting artifact | Matches the declared stack and stays in the repo as code | No rendered dashboard locally without Databricks |
| AD-11 | REST API + Unity Catalog Volume deployment | Public DBFS root is disabled; the local `databricks/` package shadows the official SDK. REST avoids both problems | Uses raw HTTP instead of SDK convenience helpers |
| AD-12 | Add real public historical matches alongside synthetic operations | Demonstrates real-source ingestion and provenance without pretending 2034 operational data exists | Adds a fifth dataset with its own DQ rules |
| AD-13 | Airflow DAG as a second scheduler | Closes the orchestration gap without Docker or streaming; calls the same modules as the CLI | Airflow 3 runs on POSIX/WSL2, not native Windows |

---

*Next: implement Phase 1–2 artifacts only after BRS/SRS/architecture/data design are reviewed and approved.*
