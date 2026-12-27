# Sentinel AI — Agentic Intelligence & Investigation Platform

A **100% open-source, zero-cost**, general-purpose AI investigation platform built with **LangChain**, **LangGraph**, **DeepEval**, **FastAPI**, **SQLite / ChromaDB**, and **React + Vite + TypeScript**.

Given any complex multi-hop question (plus optional local documents and CSV/SQLite datasets), Sentinel AI decomposes it into sub-questions, gathers evidence concurrently across multiple free sources, cross-examines findings for corroborations and contradictions, synthesizes a **traceable report with inline `[E-xxx]` citations**, audits citation integrity deterministically, and evaluates quality locally using **DeepEval** — with **zero paid API keys required**.

> **Build Status:** Actively being built and published incrementally over 5 milestones. See the [Build Roadmap](#build-roadmap) below.

---

## Core Capabilities

- **Stateful Multi-Agent Investigation (LangGraph):** Structured decomposition, optional human-in-the-loop (HITL) plan review via `interrupt()`, parallel evidence fan-out, bounded iterative gap-closure loop, and persistent checkpointing (`AsyncSqliteSaver`).
- **4 Free Evidence Source Adapters:**
  1. **Web Search & Extraction:** DuckDuckGo (`ddgs`) + clean article extraction (`trafilatura`) with SSRF protection.
  2. **Academic & Knowledge APIs:** Wikipedia, arXiv, CrossRef, and PubMed (no API keys required).
  3. **Local Document RAG:** PDF, Markdown, TXT, and CSV chunking with **ChromaDB** vector retrieval (Ollama embeddings) and automatic **SQLite FTS5** BM25 fallback.
  4. **Structured Data SQL Sandbox:** CSV/SQLite ingestion with strict read-only SQLite execution (`mode=ro`, `PRAGMA query_only=ON`, single-statement `SELECT`/`WITH` allowlist, timeout progress handler, row cap).
- **Canonical Provenance & Deterministic Audit:** Every retrieved item receives a scoped Evidence ID (`E-001`, …), SHA-256 content hash, credibility tier, and owning sub-question. A post-synthesis auditor flags broken citation IDs and uncited factual sentences.
- **Local DeepEval Quality & Trajectory Evaluation:** Custom `DeepEvalBaseLLM` wrapper running `Faithfulness`, `AnswerRelevancy`, `ContextualRelevancy`, and custom `GEval` metrics (`Citation Traceability`, `Contradiction Handling`, `Investigation Completeness`) locally — no Confident AI cloud key required.
- **Hybrid Open-Source LLM Support:** Local **Ollama** by default, with optional `openai_compatible` override (Groq, OpenRouter `:free`, vLLM, LM Studio) and resilient JSON structured-output extraction + repair for smaller models.

---

## High-Level Design (HLD)

```mermaid
flowchart LR
    subgraph Client["React + Vite + TypeScript Dashboard"]
        UI["Investigation Studio\n(SSE Stream + HITL Plan Review)"]
        ReportUI["Report & Citation Drawer\n(MD / JSON / HTML Export)"]
        KBUI["Knowledge Base\n(Docs + Read-Only SQL Console)"]
        EvalUI["DeepEval Hub\n& Trajectory Spans"]
    end

    subgraph Backend["FastAPI Backend (:8000)"]
        API["REST Endpoints\n+ Multipart Uploads\n+ SSE Event Stream"]
        Health["Pre-flight Health\n(LLM / Models / RAG Mode)"]
    end

    subgraph Orchestrator["LangGraph Investigation Engine"]
        Planner["Intake Planner"]
        Gather["Evidence Gatherer\n(Parallel Fan-out)"]
        Analyst["Investigator & Analyst\n(Corroboration / Gaps)"]
        Synth["Report Synthesizer"]
        Auditor["Citation Auditor"]
    end

    subgraph Sources["Free Evidence Adapters"]
        Web["Web Search & Scrape\n(ddgs + trafilatura)"]
        Acad["Academic APIs\n(Wikipedia, arXiv, CrossRef, PubMed)"]
        RAG["Local Vector RAG\n(ChromaDB + FTS5)"]
        SQL["SQL Data Sandbox\n(Read-Only SQLite)"]
    end

    subgraph EvalLayer["Local Evaluation & Tracing"]
        Judge["LocalJudgeLLM\n(Ollama / OpenAI-Compatible)"]
        Tracer["LocalTrajectoryHandler\n(Span Capture)"]
    end

    subgraph Storage["Local Persistence (Zero External Infra)"]
        AppDB["SQLite (platform.db)\nLedger, Claims, Traces, Evals"]
        CPDB["SQLite (checkpoints.db)\nLangGraph AsyncSqliteSaver"]
        Chroma["ChromaDB\n(Local Vector Index)"]
        Uploads["Uploaded Files\n(Validated Storage)"]
    end

    Client <-->|"HTTP / SSE"| Backend
    API --> Orchestrator
    API --> AppDB
    Orchestrator --> Sources
    Orchestrator --> EvalLayer
    Orchestrator --> CPDB
    Orchestrator --> AppDB
    RAG --> Chroma
    Sources --> Uploads
    EvalLayer --> AppDB
```

---

## Investigation Workflow Diagram (LangGraph)

```mermaid
flowchart TD
    START([START]) --> Intake["intake_planner\nDecompose question into SQ-1..SQ-n,\nhypotheses & target sources"]
    Intake --> Review["human_review\nIf review_plan=true, pause via\nLangGraph interrupt() for edits"]
    Review --> Gather["evidence_gatherer\nBounded-concurrency fan-out across\nWeb / Academic / Local RAG / SQL"]
    Gather --> Normalize["evidence_normalizer\nDedupe by hash/URL, assign E-001..E-nnn,\npersist to Evidence Ledger"]
    Normalize --> Analyze["investigator_analyst\nAssess SQs, detect corroborations,\ncontradictions, gaps & extract Claims"]
    Analyze --> GapDecision{"High-priority gaps &\niteration < max_iterations?"}
    GapDecision -- "Yes" --> FollowUp["followup_planner\nGenerate targeted follow-up queries\nfor unresolved gaps & conflicts"]
    FollowUp --> HasTasks{"Follow-up tasks\ngenerated?"}
    HasTasks -- "Yes" --> Gather
    HasTasks -- "No" --> Synthesize
    GapDecision -- "No" --> Synthesize["report_synthesizer\nDraft Markdown report with inline\n[E-xxx] citations + Ledger Appendix"]
    Synthesize --> Audit["citation_auditor\nVerify every [E-xxx] ID, flag broken/uncited\nclaims, score source diversity"]
    Audit --> AutoEval{"auto_eval\nenabled?"}
    AutoEval -- "Yes" --> DeepEval["DeepEval Local Run\n(6 metrics via LocalJudgeLLM)"]
    AutoEval -- "No" --> Done([END])
    DeepEval --> Done
```

---

## Low-Level Design (LLD)

### Backend Module Architecture

```mermaid
flowchart TD
    subgraph API["app/api & app/main.py"]
        R1["routes_health.py"]
        R2["routes_investigations.py"]
        R3["routes_sources.py"]
        R4["routes_evals.py"]
    end

    subgraph Core["app/config.py & app/llm"]
        CFG["Settings (Pydantic)\n+ runtime_settings.json"]
        FAC["factory.py\nChatOllama / ChatOpenAI"]
        STR["structured.py\nJSON extract + repair\n+ think-tag strip"]
        HLTH["health.py\nEndpoint & model probe"]
    end

    subgraph Graph["app/graph"]
        ST["state.py\nInvestigationState"]
        ND["nodes.py\n8 LangGraph nodes"]
        WF["workflow.py\nStateGraph compiler"]
        RN["runner.py\nAsync tasks + SSE queues"]
        AU["audit.py\nCitation verifier"]
    end

    subgraph Tools["app/tools"]
        SF["safety.py\nSSRF + path + hash"]
        WB["web.py"]
        AC["academic.py"]
        RG["rag.py"]
        SQ["sql_sandbox.py"]
        REG["registry.py"]
    end

    subgraph Data["app/db"]
        MD["models.py\nPydantic domain schemas"]
        DB["database.py\nAsync SQLite + FTS5 DDL"]
        RP["repository.py\nAsync CRUD layer"]
    end

    subgraph Eval["app/evals & app/export"]
        JD["judge.py\nDeepEvalBaseLLM"]
        MT["metrics.py\nBuilt-in + GEval"]
        TR["tracing.py\nAsyncCallbackHandler"]
        ER["runner.py"]
        EX["export/renderer.py\nMD / JSON / HTML"]
    end

    API --> RN
    API --> RP
    API --> Tools
    API --> ER
    API --> EX
    RN --> WF
    RN --> TR
    WF --> ND
    ND --> REG
    ND --> STR
    ND --> AU
    ND --> RP
    REG --> WB
    REG --> AC
    REG --> RG
    REG --> SQ
    WB --> SF
    RG --> SF
    SQ --> SF
    FAC --> CFG
    HLTH --> CFG
    ER --> JD
    ER --> MT
    RP --> DB
    DB --> MD
```

### Persistence Schema (SQLite ER Diagram)

```mermaid
erDiagram
    INVESTIGATIONS ||--o{ SUB_QUESTIONS : "breaks down into"
    INVESTIGATIONS ||--o{ EVIDENCE : "collects"
    INVESTIGATIONS ||--o{ CLAIMS : "extracts"
    INVESTIGATIONS ||--o{ TRACE_EVENTS : "streams"
    INVESTIGATIONS ||--o{ EVAL_RUNS : "evaluated by"
    INVESTIGATIONS ||--o{ EVAL_SPANS : "records"
    EVAL_RUNS ||--o{ EVAL_METRICS : "scores"
    DOCUMENTS ||--o{ DOC_CHUNKS : "split into"

    INVESTIGATIONS {
        text id PK
        text question
        text status
        text config_json
        text plan_json
        text report_markdown
        text audit_json
        int iteration_count
        text created_at
    }
    SUB_QUESTIONS {
        int id PK
        text investigation_id FK
        text code
        text question
        text hypothesis
        text status
        real confidence
    }
    EVIDENCE {
        text investigation_id PK
        text id PK
        text sub_question_code
        text source_type
        text source_name
        text title
        text url
        text snippet
        text content_hash
        text credibility_tier
        real relevance_score
    }
    CLAIMS {
        text investigation_id PK
        text id PK
        text statement
        text status
        real confidence
        text supporting_evidence_ids_json
        text contradicting_evidence_ids_json
    }
    TRACE_EVENTS {
        int id PK
        text investigation_id FK
        int seq
        text node
        text event_type
        text message
        text timestamp
    }
    DOCUMENTS {
        text id PK
        text filename
        text file_type
        int chunk_count
        text sha256
        text index_backend
    }
    DOC_CHUNKS {
        int id PK
        text doc_id FK
        int chunk_index
        text content
    }
    DATASETS {
        text id PK
        text name
        text filename
        text db_path
        text tables_json
        text row_counts_json
    }
    EVAL_RUNS {
        text id PK
        text investigation_id FK
        text judge_model
        text provider
        real overall_score
        int duration_ms
    }
    EVAL_METRICS {
        int id PK
        text eval_run_id FK
        text metric_name
        real score
        real threshold
        int passed
        text reason
    }
    EVAL_SPANS {
        int id PK
        text investigation_id FK
        text span_name
        text span_type
        int latency_ms
    }
```

### Key Security & Resilience Design
- **SSRF Protection (`app/tools/safety.py`):** Restricts page fetches to `http`/`https`, validates resolved IPs against loopback/private/link-local/reserved ranges, and enforces timeouts and body-size caps.
- **Read-Only SQL Sandbox (`app/tools/sql_sandbox.py`):** Single-statement `SELECT`/`WITH` allowlist, forbidden keyword filter (`ATTACH`, `PRAGMA`, `DROP`, `INSERT`, `UPDATE`, `DELETE`, `load_extension`), SQLite `mode=ro` URI + `PRAGMA query_only=ON`, execution timeout via `set_progress_handler`, and row caps.
- **Upload Safety:** Strict extension allowlist (`.pdf`, `.md`, `.txt`, `.csv`, `.sqlite`, `.db`), filename sanitization, size cap, and directory confinement under `data/uploads/`.
- **Local-Model Resilience (`app/llm/structured.py`):** Strips `<think>...</think>` reasoning tags, attempts native structured output, falls back to JSON extraction + Pydantic validation, and retries once with the validation error.

---

## Build Roadmap

| Milestone | Scope | Status |
|---|---|---|
| **Day 1** | Architecture docs (HLD/LLD/Workflow), config, SQLite schema, hybrid LLM factory & health probe | Done |
| **Day 2** | Repository layer, SSRF guard, Web/Academic/RAG/SQL adapters + unit tests + bug fixes | Done |
| **Day 3** | LangGraph state machine, nodes, HITL `interrupt()`, Unicode-safe citation auditor + smoke tests | Done |
| **Day 4** | Local DeepEval JSON-mode judge/metrics/tracing, FastAPI REST/SSE API, BYOK support, pre-seeded demo report, exporters | Done |
| **Day 5** | React + Vite + TypeScript dashboard, BYOK UI, Dockerfile, Vercel config & A/B benchmark results | Done |

---

## Real A/B Benchmark (Solar PV vs. Offshore Wind)

Same complex multi-hop question run across local Ollama vs. Groq Cloud API:

| Dimension | Ollama (`llama3.2:3b`) | Groq (`openai/gpt-oss-120b` + `20b` judge) |
|---|---|---|
| Pipeline Time | `3m 44s` | **`3m 11s`** (`intake_planner`: `2.9s`) |
| DeepEval Time (6 metrics) | `7m 50s` | **`4m 59s`** |
| Evidence Collected | `42` (incl. `/go/v1/` stubs) | **`38`** (clean `http(s)` URLs) |
| True Inline Prose Citations | `0` | **`17`** (`0` broken) |
| **`Faithfulness`** | `38%` (FAIL — inverted math) | **`100%` (PASS)** |
| **`AnswerRelevancy`** | `100%` | `83%` (PASS) |

*(A pre-seeded copy of this verified report loads automatically on first launch so visitors can explore the Evidence Drawer, Citation Audit, and DeepEval scorecard with **zero API calls**.)*

---

## Free Deployment Guide (Approach 3: Demo Seed + BYOK)

1. **Backend — Hugging Face Spaces (Docker, free tier)** or **Render Free**
   - Build context: `backend/` (`backend/Dockerfile` listens on port `7860`).
   - Optional env vars: `LLM_PROVIDER=openai_compatible`, `OPENAI_BASE_URL=https://api.groq.com/openai/v1`, `OPENAI_API_KEY`, `CORS_ORIGINS=https://<your-vercel-app>.vercel.app`.
2. **Frontend — Vercel (free tier)**
   - Root directory: `frontend/` (uses `frontend/vercel.json`).
   - Set env var: `VITE_API_URL=https://<your-backend-url>`.
3. **Visitors can:**
   - Immediately browse the pre-seeded traceable investigation report (**0 API calls**), **and**
   - Paste their own free Groq / OpenRouter API key in **Bring Your Own Free API Key** (stored only in `sessionStorage`, forwarded via HTTPS headers — never stored on the server).

---

## Local Setup (Zero Paid Keys Required)

### 1. Configure Environment
```powershell
Copy-Item .env.example .env
```
By default, Sentinel AI uses **local Ollama** (`qwen3:8b`, `llama3.2:3b`, `nomic-embed-text`). To use a free cloud open-weight endpoint instead (Groq, OpenRouter `:free`, vLLM, LM Studio), set `LLM_PROVIDER=openai_compatible`, `OPENAI_BASE_URL`, and `OPENAI_API_KEY` in `.env`.

### 2. Install Backend Dependencies (Python 3.11)
```powershell
uv venv --python 3.11 backend\.venv
uv pip install --python backend\.venv\Scripts\python.exe -e "backend[dev]"
```

### 3. Never Committed
Local secrets (`.env`, `.env.local`), virtual environments (`.venv/`), runtime databases and uploads (`data/`, `*.db`, `*.sqlite`), and tool caches (`.deepeval/`, `.ruff_cache/`, `node_modules/`) are excluded via `.gitignore`.
