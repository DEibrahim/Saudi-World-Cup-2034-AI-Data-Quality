# Entity Relationship Diagram (ERD)
## Saudi World Cup 2034 – AI Data Quality Assistant

| Field | Value |
|---|---|
| Document ID | ERD-SWC2034-DQ-006 |
| Version | 1.0 (Draft for Review) |
| Sources | `SRS.md` §5, `DATA_DICTIONARY.md` |

> All entities below are **synthetic** or **derived**. No real-world operational data is represented.

---

## 1. Logical ERD

```mermaid
erDiagram
    STADIUM ||--o{ MATCH : "hosts"
    MATCH ||--o{ ATTENDANCE_TICKET : "has scans"
    STADIUM ||--o{ ATTENDANCE_TICKET : "entry venue"
    MATCH ||--o{ TRANSPORTATION_TRIP : "served by"
    DQ_RULE ||--o{ DQ_FINDING : "evaluated by"
    MATCH ||--o{ DQ_FINDING : "checked for"
    ATTENDANCE_TICKET ||--o{ DQ_FINDING : "checked for"
    TRANSPORTATION_TRIP ||--o{ DQ_FINDING : "checked for"
    DQ_FINDING ||--o| DQ_ISSUE : "creates"
    DQ_ISSUE ||--o{ AUDIT_LOG : "tracked by"
    DQ_ISSUE ||--o{ AI_ANALYSIS : "explained by"
```

## 2. Entity summary

| Entity | Grain | Primary key | Foreign keys |
|---|---|---|---|
| `STADIUM` | one stadium | `stadium_id` | — |
| `MATCH` | one match | `match_id` | `stadium_id` → STADIUM |
| `ATTENDANCE_TICKET` | one ticket scan | `ticket_id` | `match_id` → MATCH, `stadium_id` → STADIUM |
| `TRANSPORTATION_TRIP` | one trip | `trip_id` | `match_id` → MATCH |
| `DQ_RULE` | one rule version | `rule_id` + `version` | — |
| `DQ_FINDING` | one rule × run × dataset | `finding_id` | `rule_id` → DQ_RULE |
| `DQ_ISSUE` | one issue | `issue_id` | `finding_id` → DQ_FINDING |
| `AI_ANALYSIS` | one analysis per issue | `analysis_id` | `issue_id` → DQ_ISSUE |
| `AUDIT_LOG` | one event | `audit_id` | polymorphic `entity_id` |

## 3. Relationship notes

- **STADIUM → MATCH (1:N):** A stadium hosts many matches; each match has one venue. Referential integrity enforced by `BR-M-04` / `DQ-G05`.
- **MATCH → ATTENDANCE_TICKET (1:N):** Many scans per match. Duplicate scans detected by `DQ-A02`.
- **STADIUM → ATTENDANCE_TICKET (1:N):** Entry venue must exist; capacity constraint `DQ-A03` compares `reported_attendance_count` with `STADIUM.capacity`.
- **MATCH → TRANSPORTATION_TRIP (1:N):** Many trips per match; FK checked by `DQ-T05`.
- **DQ_RULE → DQ_FINDING (1:N):** Each versioned rule produces findings per run. Versioning keeps historical findings valid.
- **DQ_FINDING → DQ_ISSUE (1:0..1):** A `FAIL` finding may create one issue; `PASS`/`ERROR` create none.
- **DQ_ISSUE → AI_ANALYSIS (1:N):** Multiple analyses over time are allowed; all are advisory.
- **AUDIT_LOG:** Polymorphic reference; it is append-only and never updated.

## 4. Cardinality and orphan handling

Orphan FKs are **not** repaired by deletion. They are flagged as findings (`DQ-G05`), isolated in Silver with `quality_flag`, and counted in `gold_dq_metric.integrity_violations`. This keeps evidence available for the AI assistant.

---

*Full column-level definitions: `../data-dictionary/DATA_DICTIONARY.md`.*
