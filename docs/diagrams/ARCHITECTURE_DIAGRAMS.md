# Architecture Diagrams
## Saudi World Cup 2034 – AI Data Quality Assistant

| Field | Value |
|---|---|
| Document ID | DIAG-SWC2034-DQ-007 |
| Version | 1.0 (Draft for Review) |
| Sources | `SRS.md` §2.5–2.7, `ARCHITECTURE.md` |

This file holds diagrams that describe **component interaction and behavior**. Use case diagrams and the component overview live in `SRS.md` and `ARCHITECTURE.md`; the ERD lives in `ERD.md`.

---

## 1. Layer / deployment view (local-first)

```mermaid
graph TD
    subgraph LOCAL[Local machine]
        CFG[config/*.yaml]
        GEN[data_generation/]
        ING[ingestion/]
        BRZ[(data/bronze - Delta)]
        SILVER_JOB[databricks/silver/ PySpark]
        SIL[(data/silver - Delta)]
        DQ[data_quality/ rules + validation + metrics + issue_management]
        AI[ai_assistant/ context + prompts + llm + validator]
        GOLD[(data/gold - Delta + CSV export)]
        CLI[CLI entry points]
        TST[tests/]
    end

    subgraph EXT[External]
        LLM[LLM API - key from env]
        PBI[Power BI - later]
    end

    CFG --> GEN --> ING --> BRZ --> SILVER_JOB --> SIL --> DQ --> GOLD
    DQ --> AI
    AI --> LLM
    CLI --> ING
    CLI --> SILVER_JOB
    CLI --> DQ
    CLI --> AI
    TST -. validates .-> DQ
    GOLD --> PBI
```

## 2. Sequence: UC-03 Validate data

```mermaid
sequenceDiagram
    participant E as Data Engineer
    participant V as Validation job
    participant R as Rule registry
    participant F as Finding store
    participant I as Issue manager
    participant M as Metrics calculator
    participant A as Audit log

    E->>V: validate(run_id, dataset)
    V->>A: log VALIDATION_START
    V->>R: load rules + versions
    loop each rule
        V->>R: execute(dataset, rule)
        R-->>V: Finding(PASS/FAIL/ERROR, counts, evidence)
        V->>F: persist finding
    end
    V->>I: create issues for FAIL findings
    I->>A: log ISSUE_CREATED
    V->>M: compute metrics + health
    M-->>V: published_score (critical override applied)
    V->>A: log VALIDATION_END
    V-->>E: run summary
```

## 3. Sequence: UC-06 Verify and resolve (verification gate)

```mermaid
sequenceDiagram
    participant S as Data Steward
    participant I as Issue manager
    participant V as Validation run store
    participant A as Audit log

    S->>I: resolve(issue_id)
    I->>I: check status = In Progress
    I->>V: find run covering rule_id + dataset
    alt verification run exists and rule PASS
        V-->>I: PASS(run_id)
        I->>I: set Resolved, store verification_run_id
        I->>A: log STATUS_CHANGE with rationale
        I-->>S: resolved
    else no run or rule FAIL
        V-->>I: not verified
        I->>A: log RESOLUTION_REJECTED
        I-->>S: rejected with reason
    end
```

## 4. Sequence: UC-08 Natural-language question (grounded)

```mermaid
sequenceDiagram
    participant E as Data Engineer
    participant AS as Assistant orchestrator
    participant Q as Allowlist router
    participant D as Controlled retrieval
    participant C as Context prep
    participant L as LLM provider
    participant V as Response validator
    participant A as Audit log

    E->>AS: question(text)
    AS->>Q: classify intent
    alt allowlisted Q1-Q8
        Q-->>AS: query function + params
        AS->>D: call predefined function
        D-->>AS: structured results + finding IDs
        AS->>C: build context (evidence_refs)
        C-->>AS: context payload
        AS->>L: prompt(template, context)
        L-->>AS: draft response
        AS->>V: validate schema + evidence
        V-->>AS: validated response
        AS->>A: log AI_QUERY
        AS-->>E: answer
    else out of scope
        Q-->>AS: no match
        AS-->>E: refusal listing Q1-Q8
    end
```

## 5. Issue state diagram

```mermaid
stateDiagram-v2
    [*] --> Open : FAIL finding
    Open --> In Progress : steward claims
    In Progress --> Resolved : verification PASS
    In Progress --> Open : re-validation FAIL
    Resolved --> Open : regression detected
    Resolved --> [*]
```

## 6. AI safety boundary

```mermaid
graph LR
    U[User question] --> R{Allowlist router}
    R -->|allowed| F[Controlled function]
    R -->|blocked| X[Refusal]
    F --> C[Context with evidence_refs]
    C --> P[Prompt template]
    P --> L[LLM]
    L --> V[Response validator]
    V --> O[Answer]
    V -->|unsupported claim| X
    O -. read only .-> N[(Gold / findings)]
    X -. no write path .-> N
```

**Key boundary:** There is no arrow from the assistant to Bronze/Silver or to the resolution endpoint. Safety is enforced structurally, not only by prompt text.
