# Business Requirements Document (BRS)
## Saudi World Cup 2034 – AI Data Quality Assistant

| Field | Value |
|---|---|
| Document ID | BRS-SWC2034-DQ-001 |
| Version | 1.0 (Draft for Review) |
| Status | Awaiting review and approval |
| Date | 2026-11-28 |
| Prepared by | Data Engineering / Architecture (portfolio project) |
| Related documents | SRS (next), Architecture Design, Data Dictionary, ERD |

> **Independence notice.** This is an independent educational and portfolio project. It is **not** affiliated with FIFA, the Saudi World Cup 2034 organizing committee, or any government body. All operational data is **synthetic**. No claim is made to access real World Cup 2034 operational systems or data.

---

## 1. Purpose of This Document

This BRS defines the business need, stakeholders, objectives, rules, boundaries, and expected outcomes for the **Saudi World Cup 2034 – AI Data Quality Assistant**. It establishes the *why* and the *what* of the platform. Technical design, interfaces, and implementation (*how*) are intentionally deferred to the Software Requirements Specification (SRS) and architecture documents.

The document is written for portfolio and academic reviewers. The "business" it describes is a **simulated centralized data platform** serving a hypothetical World Cup operation; this framing is used to demonstrate requirements engineering discipline, not to imply a real engagement.

---

## 2. Background and Business Context

Large-scale sporting events generate data from many independent operational systems: match management, stadium access control, and transportation scheduling. These systems are typically owned by different teams, use different formats, and evolve independently. As a result, the centralized analytics platform that consumes them frequently receives:

- Incomplete records (missing team identifiers, missing match references).
- Duplicate records (duplicate match IDs, ticket IDs, trip IDs, repeat ticket scans).
- Invalid values (negative passenger counts, impossible dates, attendance beyond capacity).
- Inconsistent values (conflicting statuses, contradictory timestamps).
- Broken relationships between related datasets (references to nonexistent stadiums or matches).
- Late or stale data that no longer reflects operations.

Detecting such problems with deterministic rules is well understood. The **business bottleneck** is the manual effort required to *interpret* detections: decide what they mean, find the root cause, assess impact, and choose a correction. That investigation is slow, inconsistent between engineers, and poorly documented.

**Business driver:** Reduce the time and inconsistency of data quality investigation by pairing deterministic validation with an AI assistant that explains detected issues in the context of actual platform data — while keeping all correction decisions under human control.

---

## 3. Business Problem Statement

> The simulated event data platform receives unreliable data from three operational domains and lacks a consistent, evidence-based way to understand and act on data quality issues. Engineers can find that a rule failed, but cannot quickly and reliably determine why it failed, what it affects, or what to do next. This delays trusted reporting and risks incorrect analytics on attendance, occupancy, and transportation demand.

---

## 4. Stakeholders

| Stakeholder | Role in the business | Interest / influence |
|---|---|---|
| **Data Engineering Team** | Primary users. Build and run ingestion, processing, and validation; investigate issues. | Needs clear rules, reliable pipelines, and explanations they can act on. High influence on solution shape. |
| **Data Quality Analyst / Data Steward** | Owns quality definitions, reviews detected issues, approves corrections, verifies resolution. | Defines severity and business rules; accountable for issue lifecycle. High influence on rules and sign-off. |
| **Analytics / BI Team** | Consumes Gold-layer datasets and dashboards. | Needs trustworthy, documented, analytics-ready data; affected by downstream impact of bad data. |
| **Event Operations (simulated) – Match, Stadium, Transportation** | Notional producers/owners of source data. | Provide context for root causes and validate that corrections reflect reality. Represented in the simulation by dataset metadata and synthetic generators. |
| **Platform Owner / Project Sponsor** | Owns the platform's purpose and success criteria (portfolio/academic context). | Approves scope and sign-off; evaluates engineering quality and completeness. |
| **Portfolio Reviewer / Assessor** | Evaluates the delivered platform and documentation. | Needs evidence of sound requirements, design, and implementation. |

**System actor (not a stakeholder):** The **AI Data Quality Assistant** is a software component that supports the above humans. It is not a decision-maker and holds no authority to change data.

---

## 5. Business Objectives

Each objective is stated with a measurable indicator that can be evidenced in the simulated environment.

| ID | Business objective | Measurable indicator (simulated) |
|---|---|---|
| BO-01 | Unify data from the three operational domains in one trusted platform. | All three domains land in Bronze and are represented in Silver/Gold; ingestion runs are recorded. |
| BO-02 | Reliably detect known classes of data quality defects. | All defined validation rules execute on each run; detected issues are recorded with type and severity. |
| BO-03 | Improve data quality of curated datasets over successive runs. | Quality metrics (completeness, uniqueness, validity, integrity, timeliness) are computed and trendable; critical issues are visible before publication. |
| BO-04 | Reduce manual investigation effort for detected issues. | Every recorded issue has an AI-generated explanation, potential causes, impact, and recommended actions grounded in stored validation context. |
| BO-05 | Enable natural-language investigation by engineers. | Engineers can ask approved questions and receive answers traceable to actual validation results and metadata. |
| BO-06 | Keep humans in control of corrections. | No automated write-back to source data; issues reach `Resolved` only after verification that the rule passes. |
| BO-07 | Provide auditable evidence of processing and decisions. | Ingestion runs, validation executions, detected issues, and status changes are retained with timestamps. |
| BO-08 | Produce analytics-ready outputs for reporting. | Gold-layer datasets and dashboard-ready tables exist for each domain plus data quality metrics/issues. |

**Primary objective:** BO-04 and BO-06 together — an assistant that accelerates investigation *without* weakening control or evidence.

---

## 6. Business Requirements

Business requirements are stated at a technology-neutral level and later trace to functional requirements (FR-01…FR-15) in the SRS.

| ID | Business requirement | Traces to |
|---|---|---|
| BR-01 | The platform must ingest datasets from multiple source types and file formats across the three domains. | FR-01 |
| BR-02 | Ingested data must be preserved in its original form with source and ingestion metadata for traceability. | FR-02, FR-15 |
| BR-03 | Data must be standardized and cleaned before it is used for analytics. | FR-03 |
| BR-04 | The platform must maintain clear separation between raw, cleaned, and analytics-ready data. | FR-04 |
| BR-05 | Data quality must be checked using predefined, deterministic rules covering the defined quality dimensions. | FR-05 |
| BR-06 | Detected issues must be recorded with enough detail to be investigated and tracked. | FR-06, FR-07 |
| BR-07 | The platform must supply relevant validation results and metadata to the AI assistant for analysis. | FR-08 |
| BR-08 | The assistant must produce explanations, potential root causes, impact, and recommended actions. | FR-09 |
| BR-09 | Engineers must be able to ask natural-language questions about data quality. | FR-10 |
| BR-10 | Issues must be tracked through a defined lifecycle with controlled statuses. | FR-11 |
| BR-11 | An issue must not be closed until verification confirms the relevant rule passes. | FR-12 |
| BR-12 | Measurable data quality indicators must be calculated and retained. | FR-13 |
| BR-13 | The platform must provide reporting-ready data for dashboards. | FR-14 |
| BR-14 | Processing and issue-management activity must be auditable. | FR-15 |
| BR-15 | The AI assistant must not modify source data, execute unrestricted queries, or close issues without verification. | NFR-10 |

---

## 7. Business Rules

Business rules define the decisions and constraints the platform enforces. They are the authoritative source for validation logic and AI guardrails.

### 7.1 Global data quality rules

| ID | Rule |
|---|---|
| BR-DQ-01 | **Completeness:** Required identifier and reference fields must not be null. |
| BR-DQ-02 | **Uniqueness:** Declared primary identifiers must be unique within their dataset; duplicate identifiers are flagged. |
| BR-DQ-03 | **Validity:** Values must conform to defined types, formats, allowed status sets, and non-negative/range constraints. |
| BR-DQ-04 | **Consistency:** Related records must not contain contradictory values (e.g., timestamps out of order). |
| BR-DQ-05 | **Referential integrity:** Foreign keys must reference existing parent records within the platform. |
| BR-DQ-06 | **Timeliness:** Datasets must arrive within expected intervals; stale data is flagged. |
| BR-DQ-07 | **Scoring:** An overall data quality score may be published only alongside per-dimension results, so a high average cannot hide a critical failure. |

### 7.2 Match domain rules

| ID | Rule |
|---|---|
| BR-M-01 | Match ID must be present and unique. |
| BR-M-02 | Home and Away Team IDs must be present, valid, and different from each other. |
| BR-M-03 | Match Date must be valid and within the simulated event window. |
| BR-M-04 | Stadium ID must reference a known stadium. |
| BR-M-05 | Goal counts must be non-negative integers. |
| BR-M-06 | Match Status must belong to the defined allowed set. |
| BR-M-07 | Match Duration must fall within the defined valid range. |

### 7.3 Stadium and attendance domain rules

| ID | Rule |
|---|---|
| BR-A-01 | Stadium ID, Stadium Name, City, and Capacity must be present and valid; capacity must be positive. |
| BR-A-02 | Ticket ID must be present and unique; duplicate ticket scans are flagged. |
| BR-A-03 | Attendance Count must not exceed Stadium Capacity for the same match. |
| BR-A-04 | Match ID on attendance records must reference a known match. |
| BR-A-05 | Entry Timestamp must be valid and consistent with the match window. |
| BR-A-06 | Ticket Status must belong to the defined allowed set. |

### 7.4 Transportation domain rules

| ID | Rule |
|---|---|
| BR-T-01 | Trip ID must be present and unique. |
| BR-T-02 | Route ID and vehicle ID must be present and valid. |
| BR-T-03 | Passenger Count must be non-negative. |
| BR-T-04 | Arrival Timestamp must not precede Departure Timestamp. |
| BR-T-05 | Match ID on trip records must reference a known match. |
| BR-T-06 | Timestamps must be valid and within expected operational windows. |
| BR-T-07 | Transportation Status must belong to the defined allowed set. |

### 7.5 Issue management rules

| ID | Rule |
|---|---|
| BR-IM-01 | Issue states are limited to **Open**, **In Progress**, and **Resolved**. |
| BR-IM-02 | Every issue carries: issue ID, dataset, table, column (where applicable), type, severity, description, detection timestamp, status, recommended action, and resolution notes. |
| BR-IM-03 | Every status change is recorded in an audit trail with timestamp and rationale. |
| BR-IM-04 | An issue may be set to `Resolved` only after the relevant validation rule passes on re-validation. |
| BR-IM-05 | Corrections are applied by an authorized human; the AI assistant never applies them. |

### 7.6 AI assistant rules

| ID | Rule |
|---|---|
| BR-AI-01 | The assistant must use platform data, validation results, and metadata as its primary source of information. |
| BR-AI-02 | The assistant must distinguish **confirmed findings** (backed by validation output) from **potential causes** (hypotheses). |
| BR-AI-03 | The assistant must clearly communicate uncertainty and must not fabricate metrics or issues. |
| BR-AI-04 | The assistant must identify affected datasets and explain the reasoning behind recommendations. |
| BR-AI-05 | Natural-language queries requiring data retrieval must use controlled application functions and predefined queries; arbitrary AI-generated SQL is prohibited. |
| BR-AI-06 | The assistant must not modify source or production data, and must never claim an issue is resolved without verification evidence. |

---

## 8. Scope and Boundaries

### 8.1 In scope (initial version)

- Three domains: **Match**, **Stadium & Attendance**, **Transportation**.
- **Synthetic** datasets for all three domains, generated locally with documented metadata. Real/public historical sources are acknowledged as a documented future enhancement only.
- Batch ingestion from CSV/JSON and synthetic generation; metadata recorded per run.
- Lakehouse / Medallion layers: Bronze (raw), Silver (cleaned), Gold (analytics-ready).
- Deterministic data quality validation across the six quality dimensions.
- Issue recording, classification, lifecycle tracking, and verification-gated resolution.
- Data quality metrics and dashboard-ready reporting tables.
- LLM-powered assistant for automated issue analysis and controlled natural-language Q&A.
- Local-first execution (Python + PySpark + Delta Lake on the local filesystem), structured to be Databricks-compatible.
- Requirements, design, and test documentation.

### 8.2 Out of scope (initial version)

- Real-time or streaming ingestion (e.g., Kafka).
- Actual FIFA / organizing-committee data or systems.
- Machine learning models, predictive analytics, and anomaly-detection models beyond deterministic rules.
- RAG over large documentation corpora (identified as a possible future enhancement only).
- Direct write-back of AI recommendations to source systems.
- Production deployment, orchestration, Docker, and CI/CD (possible future enhancements).
- Formal Power BI report authoring; the initial deliverable is dashboard-ready datasets (the `.pbix` may follow).
- Authentication/authorization for a multi-user production service.

### 8.3 Key assumptions

- The environment can run Python and PySpark locally with sufficient resources for modest synthetic datasets.
- An LLM API key can be provided for the assistant component, with the assistant degraded to a non-LLM mode if unavailable (to be defined in SRS).
- Synthetic data is sufficient to demonstrate every rule and issue type in this document.
- Dataset sizes remain small enough that distributed processing is demonstrated for learning rather than necessity.

### 8.4 Constraints

- All operational data must be labeled synthetic; public/historical data must not be represented as real event data.
- Credentials must never be committed to version control.
- Deterministic validation must remain authoritative; the LLM interprets results only.
- Deliverables are documentation and code in a Git repository; no external service contracts are assumed.

---

## 9. Expected Business Outcomes and Benefits

| Outcome | Benefit |
|---|---|
| Trusted, consistent curated datasets for the three domains | Reliable foundation for attendance, occupancy, and transportation analytics. |
| Faster, more consistent issue investigation | Engineers spend less time diagnosing and more time resolving; explanations are standardized. |
| Evidence-backed AI analysis | Recommendations are traceable to stored validation results, reducing unsupported claims. |
| Controlled, auditable issue lifecycle | Verified resolutions and a complete audit trail improve accountability. |
| Measurable, trendable quality indicators | Quality is managed with data rather than intuition. |
| Clear separation of real vs synthetic data | Honest, defensible portfolio narrative. |
| Documented engineering process | Demonstrates requirements → design → implementation discipline to reviewers. |

---

## 10. High-Level Business Risks

| ID | Risk | Mitigation direction |
|---|---|---|
| BR-R-01 | Stakeholders mistake synthetic data for real event data. | Prominent labeling in docs, data catalog, and README. |
| BR-R-02 | AI assistant produces unsupported claims. | Structured context, grounded prompting, and the AI rules in §7.6. |
| BR-R-03 | A critical failure is hidden by an aggregated quality score. | Per-dimension reporting mandatory (BR-DQ-07). |
| BR-R-04 | Scope grows into streaming/ML/production features. | Enforce §8.2 boundaries; require explicit approval to add scope. |
| BR-R-05 | Resolution recorded before a fix is verified. | Verification gate (BR-IM-04) and audit trail (BR-IM-03). |

---

## 11. Glossary

| Term | Meaning |
|---|---|
| **Bronze / Silver / Gold** | Medallion layers: raw, cleaned/validated, analytics-ready. |
| **Data Quality Dimension** | Completeness, Uniqueness, Validity, Consistency, Referential Integrity, Timeliness. |
| **Deterministic rule** | A fixed, reproducible validation check implemented in SQL/Python/PySpark. |
| **Issue** | A recorded instance of a failed validation rule. |
| **LLM** | Large Language Model used to interpret validation results, not to validate data. |
| **Synthetic data** | Artificially generated data used to simulate operations; not real event data. |

---

## 12. Review and Approval

This BRS is **Draft 1.0** and is not approved until reviewed and signed off. Reviewers should confirm:

1. Stakeholder list and roles are complete and realistic for the simulation.
2. Business objectives and measurable indicators are appropriate.
3. Business rules in §7 correctly capture the domain constraints from the approved scope.
4. Scope/boundaries in §8 match the local-first, synthetic-data, portfolio decisions.
5. No item in §8.2 is expected in the initial release.

**Approval record**

| Role | Name | Decision | Date |
|---|---|---|---|
| Platform Owner / Sponsor | | Approved / Changes requested | |
| Data Steward / QA reviewer | | Approved / Changes requested | |
| Portfolio reviewer | | Approved / Changes requested | |

---

*Next step after approval: Software Requirements Specification (SRS), followed by architecture and data design.*
