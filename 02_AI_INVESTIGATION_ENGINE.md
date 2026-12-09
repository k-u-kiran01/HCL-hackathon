# 02 — AI Multi-Agent Investigation Engine, Evidence Aggregation & RAG

> **Assigned Agent:** Hydrogen Agent 2 (AI Systems & LangGraph Lead)  
> **Project:** Autonomous Incident War Room Agent (Hackathon Edition)  
> **Git Branch:** `feat/agent-2-ai-engine`  
> **Status:** Authoritative Implementation Specification (Single Source of Truth)

---

## 1. Project Overview and Problem Context

During a production incident, raw alerts, metrics, logs, deployments, security signals, and past postmortems must be synthesized rapidly without hallucination. Traditional single-prompt LLM wrappers fabricate evidence, ignore contradictory signals, and fail to incorporate human engineer feedback when a hypothesis is rejected.

The **AI Investigation Engine** (Agent 2) implements the LangGraph-orchestrated multi-agent investigation subsystem of the **Autonomous Incident War Room Agent**. It executes four specialized investigation agents in parallel (Monitoring, Log Analysis, Security, Knowledge Retrieval), deterministically validates and aggregates their evidence, detects contradictions, explicitly handles insufficient evidence, computes transparent heuristic confidence scores, produces ranked Root Cause Analysis (RCA) hypotheses, and supports **targeted reinvestigation** when a human rejects a remediation or when recovery verification fails.

**Core Lifecycle Position:**
`... → Event Correlation (Agent 1) → [Parallel Specialized Agent Investigation → Evidence Aggregation → Ranked Root Cause Hypotheses (Agent 2)] → Remediation Proposal (Agent 3) → ...`
- Re-entry loops: Human rejection with feedback (`trigger_reason='rejection_feedback'`) and failed recovery verification (`trigger_reason='failed_recovery'`) invoke Agent 2's targeted reinvestigation workflow.

---

## 2. Relevant Functional Requirements & Traceability Matrix

| ID | Requirement Name | Primary Owner | Agent 2 Role |
| :--- | :--- | :--- | :--- |
| **FR-01** | Event Ingestion, Normalization, Deduplication & Artifacts | Agent 1 | Consumes normalized events & raw artifacts (read-only) |
| **FR-02** | Deterministic Correlation, Service Graph & State Machine | Agent 1 | Reads correlated events & service dependency graph; transitions `correlating -> investigating -> rca_ready` via Agent 1's state machine |
| **FR-03** | Parallel Multi-Agent Investigation Orchestration | **Agent 2** | **Primary Owner:** LangGraph parallel fan-out/fan-in, retries, checkpointing, SSE progress events |
| **FR-04** | Evidence Aggregation, Contradiction Detection & Ranked RCA | **Agent 2** | **Primary Owner:** Grounded evidence validation, contradiction detection, heuristic confidence scoring, ranked RCA hypotheses |
| **FR-05** | Structured Remediation Proposal & Rollback Planning | Agent 3 | Exposes `LLMProviderProtocol` & persisted RCA hypotheses/evidence for Agent 3 |
| **FR-06** | Human Approval Workflow & Targeted Reinvestigation | Agent 3 | **Secondary Owner:** Implements `InvestigationTriggerProtocol.start_investigation()` for targeted reinvestigation on rejection |
| **FR-07** | Policy Validation, Sandbox Execution & Recovery Verification | Agent 3 | Re-invoked when recovery verification fails (`trigger_reason='failed_recovery'`) |
| **FR-08** | Stakeholder Communication & Immutable Audit Logging | Agent 3 | Calls `AuditLoggerProtocol.log()` for investigation starts/completions/failures |
| **FR-09** | Postmortem, Knowledge Articles & Incident Learning (RAG) | Agent 3 / **Agent 2** | **Co-Owner (Retrieval):** ChromaDB semantic search, metadata filtering, hybrid reranking |
| **FR-10** | Enterprise War Room UI, Observability & Evaluation | Agent 4 / Agent 3 | Exposes investigation/evidence/hypothesis REST APIs & SSE events |

---

## 3. Complete Architectural Context

Agent 2 lives inside `backend/app/ai/` as a self-contained vertical slice of the FastAPI modular monolith. It registers itself with Agent 1's composition root via `backend/app/ai/__init__.py` (`def register(app: FastAPI, registry: ServiceRegistry) -> None`).

### Deterministic vs. LLM Reasoning Boundary (Agent 2)
- **Deterministic:** Fetching incident events/topology/artifacts from PostgreSQL, ChromaDB vector similarity search + metadata filtering + reciprocal rank reranking, evidence grounding verification (checking every `source_ref_id` actually exists in the incident's events/artifacts/knowledge articles), contradiction rule checks, heuristic confidence formula calculation, LangGraph routing/retry limits, SSE event publishing, and DB persistence.
- **LLM Reasoning (Structured Output Only):** Synthesizing metric anomalies (`MonitoringAgent`), clustering log error patterns (`LogAnalysisAgent`), identifying attack/auth anomalies (`SecurityAgent`), summarizing historical relevance (`KnowledgeRetrievalAgent`), and generating ranked causal hypotheses from verified evidence (`RootCauseAgent`). Every LLM call uses strict Pydantic structured output schemas (`LLMProviderProtocol.generate_structured`).

---

## 4. Exact Scope and Ownership Boundaries

Agent 2 is the **sole owner** of:
1. **LLM Provider Abstraction:** `backend/app/ai/llm/base.py`, `openai_provider.py`, `anthropic_provider.py`, `gemini_provider.py`, `mock_provider.py`, `factory.py`.
2. **ChromaDB Retrieval & Embedding Service (Read/Query Side):** `backend/app/ai/rag/embeddings.py`, `chroma_client.py`, `retriever.py`, `reranker.py`.
3. **LangGraph Orchestration & State:** `backend/app/ai/graph/state.py`, `nodes.py`, `workflow.py`, `checkpointer.py`.
4. **Five Investigation Agents:**
   - `backend/app/ai/agents/monitoring_agent.py`
   - `backend/app/ai/agents/log_analysis_agent.py`
   - `backend/app/ai/agents/security_agent.py`
   - `backend/app/ai/agents/knowledge_retrieval_agent.py`
   - `backend/app/ai/agents/root_cause_agent.py`
5. **Evidence Validation, Contradiction Detection & Heuristic Confidence Scoring:** `backend/app/ai/scoring/evidence_validator.py`, `contradiction_detector.py`, `confidence_scorer.py`.
6. **Investigation Service & Repository:** `backend/app/ai/service.py`, `backend/app/repositories/investigation_repo.py`.
7. **Investigation Pydantic Schemas & API Router:** `backend/app/schemas/agent.py`, `backend/app/schemas/investigation.py`, `backend/app/api/routers/investigations.py`.
8. **Module Registration Entrypoint:** `backend/app/ai/__init__.py` (`register(app, registry)`).
9. **AI Engine Tests:** `backend/tests/ai/**`.

---

## 5. Responsibilities Explicitly Outside Agent 2's Scope

Agent 2 MUST NOT:
- Modify `backend/app/db/models.py`, Alembic migrations, `main.py`, `docker-compose.yml`, or `pyproject.toml` (`Agent 1`).
- Implement event ingestion, deduplication, or event correlation (`Agent 1`).
- Implement Remediation Agent, Communication Agent, approvals, policy validation, sandbox execution, recovery verification, postmortem writing, or ChromaDB write-side indexing (`Agent 3` — though Agent 2 provides the shared `ChromaClientWrapper` and `EmbeddingProvider` contract).
- Import anything from `backend/app/ops/**` (zero circular dependencies).

---

## 6. Canonical Shared Contracts and Schemas

### 6.A Relevant PostgreSQL Tables (Read/Write Contract — Identical to Artifact 1)

Agent 2 reads `incidents`, `normalized_events`, `incident_events`, `services`, `service_dependencies`, `raw_artifacts`, `knowledge_articles`, and writes to:
- `investigation_runs` (`id`, `incident_id`, `run_number`, `status`, `trigger_reason`, `feedback_text`, `target_agents_json`, `langgraph_thread_id`, `started_at`, `completed_at`, `error_message`, `created_at`)
- `agent_findings` (`id`, `investigation_run_id`, `agent_name`, `status`, `summary`, `confidence`, `findings_json`, `relevant_services_json`, `limitations_json`, `follow_up_checks_json`, `latency_ms`, `token_usage_json`, `created_at`)
- `evidence` (`id`, `incident_id`, `investigation_run_id`, `discovered_by_agent`, `source_type`, `source_ref_id`, `raw_artifact_id`, `title`, `excerpt`, `metadata_json`, `relevance_score`, `is_contradictory`, `created_at`)
- `root_cause_hypotheses` (`id`, `incident_id`, `investigation_run_id`, `rank`, `title`, `description`, `confidence`, `confidence_basis`, `supporting_evidence_ids_json`, `contradicting_evidence_ids_json`, `affected_service_ids_json`, `status`, `created_at`)

Enums (exact strings):
- `investigation_status`: `'queued' | 'running' | 'completed' | 'failed' | 'cancelled'`
- `investigation_trigger`: `'initial' | 'rejection_feedback' | 'failed_recovery' | 'manual'`
- `agent_name_type`: `'monitoring_agent' | 'log_analysis_agent' | 'security_agent' | 'knowledge_retrieval_agent' | 'root_cause_agent' | 'remediation_agent' | 'communication_agent'`
- `agent_run_status`: `'pending' | 'running' | 'completed' | 'failed' | 'skipped'`
- `evidence_source_type`: `'metric' | 'log' | 'alert' | 'deployment' | 'security' | 'knowledge_article' | 'topology'`
- `hypothesis_status`: `'proposed' | 'accepted' | 'rejected' | 'superseded'`

### 6.B Canonical Agent Input & Output Contracts (All 7 Agents)

Every specialist agent MUST return a subclass of `AgentFindingOutput` (`backend/app/schemas/agent.py`):

```python
from pydantic import BaseModel, Field
from typing import Literal, Any
from uuid import UUID

class EvidenceReference(BaseModel):
    source_type: Literal["metric", "log", "alert", "deployment", "security", "knowledge_article", "topology"]
    source_ref_id: str  # MUST match a real normalized_event.id, knowledge_article.id, or service_id
    raw_artifact_id: UUID | None = None
    title: str = Field(..., max_length=300)
    excerpt: str = Field(..., max_length=2000)
    relevance_score: float = Field(..., ge=0.0, le=1.0)
    is_contradictory: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)

class AgentFindingOutput(BaseModel):
    agent_name: Literal[
        "monitoring_agent",
        "log_analysis_agent",
        "security_agent",
        "knowledge_retrieval_agent",
        "root_cause_agent",
        "remediation_agent",
        "communication_agent",
    ]
    summary: str = Field(..., min_length=10, max_length=2000)
    evidence_refs: list[EvidenceReference] = Field(default_factory=list)
    confidence: float = Field(..., ge=0.0, le=1.0)
    relevant_services: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    recommended_follow_up_checks: list[str] = Field(default_factory=list)
    insufficient_evidence: bool = False
    structured_details: dict[str, Any] = Field(default_factory=dict)
```

**Specialist Agent Input (`SpecialistAgentInput`):**
```python
class SpecialistAgentInput(BaseModel):
    incident_id: UUID
    investigation_run_id: UUID
    incident_title: str
    incident_severity: str
    primary_service: str
    events: list[dict[str, Any]]           # Filtered & serialized normalized_events
    service_topology: dict[str, Any]       # Upstream/downstream neighbors
    feedback_text: str | None = None       # Present during targeted reinvestigation
    prior_hypotheses: list[dict[str, Any]] = Field(default_factory=list)
```

**Agent-Specific `structured_details` Contracts:**
1. **`monitoring_agent`:** `{"anomalous_metrics": [{"service": str, "metric": str, "baseline": float, "observed": float, "delta_pct": float}], "deployment_correlations": [{"deployment_id": str, "service": str, "seconds_before_spike": int}]}`
2. **`log_analysis_agent`:** `{"error_clusters": [{"signature": str, "count": int, "first_seen": str, "sample_trace_id": str | None}], "red_herrings_dismissed": [{"event_id": str, "reason": str}]}`
3. **`security_agent`:** `{"threat_detected": bool, "attack_vector": str | None, "suspicious_cidrs": list[str], "auth_failure_ratio": float | None, "affected_endpoints": list[str]}`
4. **`knowledge_retrieval_agent`:** `{"matched_articles": [{"article_id": str, "title": str, "similarity_score": float, "rerank_score": float, "prior_resolution": str}]}`
5. **`root_cause_agent` (`RCAGenerationOutput`):**
```python
class RankedHypothesisItem(BaseModel):
    rank: int = Field(..., ge=1, le=5)
    title: str = Field(..., max_length=300)
    description: str
    supporting_evidence_ids: list[str]     # Verified DB Evidence UUIDs
    contradicting_evidence_ids: list[str]  # Verified DB Evidence UUIDs
    affected_services: list[str]
    causal_chain: list[str]                # Ordered cause -> effect steps
    llm_raw_confidence: float = Field(..., ge=0.0, le=1.0)

class RCAGenerationOutput(AgentFindingOutput):
    agent_name: Literal["root_cause_agent"] = "root_cause_agent"
    hypotheses: list[RankedHypothesisItem]
    contradictions_summary: list[str] = Field(default_factory=list)
    insufficient_evidence_reason: str | None = None
```
6. **`remediation_agent` (Owned by Agent 3, canonical contract):** Input: top hypothesis + verified evidence + service state + allowlisted action catalog. Output: `AgentFindingOutput` + `proposed_actions: list[RemediationProposalItem]` (action_type, target_service, parameters, risk_level, rollback_plan, expected_impact).
7. **`communication_agent` (Owned by Agent 3, canonical contract):** Input: incident state + top RCA + remediation status + audience (`executive` | `engineering` | `customer_status`). Output: `AgentFindingOutput` + `title: str`, `body_markdown: str`, `channel: str`.

### 6.C Complete LangGraph Shared State Schema (`InvestigationState`)

```python
from typing import Annotated, TypedDict, Any
import operator

class InvestigationState(TypedDict):
    # Identifiers
    incident_id: str
    investigation_run_id: str
    run_number: int
    trigger_reason: str                       # initial | rejection_feedback | failed_recovery | manual
    feedback_text: str | None
    target_agents: list[str]                  # Subset of 4 specialists for targeted reinvestigation

    # Input Context (read-only once loaded)
    incident_context: dict[str, Any]
    correlated_events: list[dict[str, Any]]
    valid_source_ref_ids: set[str]            # Ground-truth IDs for anti-hallucination validator
    service_topology: dict[str, Any]
    prior_hypotheses: list[dict[str, Any]]

    # Parallel Fan-In Reducers (operator.add merges parallel branch outputs safely)
    agent_outputs: Annotated[list[dict[str, Any]], operator.add]
    agent_errors: Annotated[list[dict[str, Any]], operator.add]

    # Aggregated & Validated Outputs
    validated_evidence: list[dict[str, Any]]
    rejected_evidence_count: int
    contradictions: list[dict[str, Any]]
    ranked_hypotheses: list[dict[str, Any]]
    insufficient_evidence: bool

    # Control & Telemetry
    retry_counts: dict[str, int]
    status: str                               # running | completed | failed
```

**Graph Nodes, Transitions, Retries, Checkpointing & Targeted Reinvestigation:**
- **Nodes:** `load_context` -> `route_specialists` -> parallel fan-out to `{monitoring_node, log_analysis_node, security_node, knowledge_retrieval_node}` -> `aggregate_and_validate_evidence` -> `detect_contradictions` -> `generate_ranked_rca` -> `persist_and_emit`.
- **Targeted Reinvestigation Routing (`route_specialists`):**
  - On `trigger_reason == "initial"`: runs all 4 specialists in parallel via LangGraph `Send()`.
  - On `trigger_reason in ("rejection_feedback", "failed_recovery")`: if `target_agents` is provided, dispatches ONLY those specialists (carrying forward prior validated findings from unchanged specialists); if `target_agents` is empty, deterministically selects relevant specialists by scanning `feedback_text` keywords (e.g., `"security"|"auth"|"ip"` -> `security_agent`; `"log"|"stack"|"exception"` -> `log_analysis_agent`; `"metric"|"cpu"|"memory"|"pool"` -> `monitoring_agent`; `"past"|"similar"|"runbook"` -> `knowledge_retrieval_agent`; default all 4 if broad). Always injects `feedback_text` and `prior_hypotheses` into the prompt.
- **Retries & Failure Isolation:** Each specialist node wraps its execution with up to `max_retries = 2` (exponential backoff `0.5s, 1.5s`) for transient LLM/HTTP errors. If a specialist still fails after retries, it emits `agent.failed` SSE, records `status='failed'` in `agent_findings`, appends to `agent_errors`, and **does NOT abort the graph** — remaining specialists still complete and `generate_ranked_rca` notes the missing specialist in `limitations`. Only if ALL 4 specialists fail does the run transition to `status='failed'`.
- **Termination Condition:** Graph strictly terminates at `END` after `persist_and_emit` (acyclic DAG per run; max 1 pass per `investigation_run_id`).
- **Checkpointing:** Uses `MemorySaver` (default for local hackathon) or `AsyncPostgresSaver` if configured, keyed by `thread_id = f"inc-{incident_id}-run-{run_number}"`.

### 6.D Canonical Vector Database (ChromaDB) Schema

> **Rule:** NEVER embed raw log lines. Only embed structured incident knowledge articles, service runbooks, and condensed evidence summaries.

| Collection Name | Purpose | Owner (Write) | Owner (Read) |
| :--- | :--- | :--- | :--- |
| `incident_knowledge_articles` | Postmortems & resolved incident knowledge articles | Agent 3 | Agent 2 & Agent 3 |
| `service_runbooks` | Pre-seeded service operational runbooks | Agent 1/3 seed | Agent 2 |
| `incident_evidence_summaries` | Condensed per-incident RCA summaries (1 doc per resolved incident) | Agent 3 | Agent 2 |

- **Embedding Strategy:** Local `sentence-transformers` model `all-MiniLM-L6-v2` (384 dimensions, cosine distance `{"hnsw:space": "cosine"}`). Controlled by `EMBEDDING_PROVIDER=sentence_transformers|mock`. When `mock`, uses a deterministic normalized hash-vector embedding (384-dim) so tests run in milliseconds without downloading weights.
- **Chunking Strategy:** Markdown heading-aware splitting first (`## Root Cause`, `## Resolution`, `## Symptoms`, `## Prevention`), then sliding window max `512` tokens with `64`-token overlap.
- **Document ID Format (Deterministic & Idempotent):** `ka:{article_id}:chunk:{chunk_index}` (for knowledge articles) and `rb:{service_name}:chunk:{chunk_index}` (for runbooks).
- **Canonical Metadata Fields:**
  ```json
  {
    "article_id": "uuid-string",
    "incident_id": "uuid-string-or-empty",
    "raw_artifact_id": "uuid-string-or-empty",
    "affected_services": "checkout-service,orders-db",
    "primary_service": "checkout-service",
    "severity": "sev1",
    "tags": "db_pool,deployment,rollback",
    "section": "root_cause",
    "created_at_epoch": 1765270000
  }
  ```
- **Retrieval Filters, Top-K & Reranking:**
  1. Metadata pre-filter: if `affected_services` are known, run two queries: (a) filtered where `primary_service in affected_services` (`top_k=5`), and (b) unfiltered semantic query (`top_k=5`), then union by `article_id`.
  2. Hybrid Reranking (deterministic, no extra LLM call):
     `rerank_score = 0.60 * vector_cosine_similarity + 0.25 * service_overlap_jaccard + 0.15 * keyword_bm25_overlap`
  3. Return top `4` unique `knowledge_articles` with PostgreSQL `article_id` and `raw_artifact_id` references.
- **Indexing Lifecycle:** Created/updated by Agent 3 on `POST /api/v1/incidents/{incident_id}/postmortem` -> upserts chunks to ChromaDB -> stores `chroma_doc_ids_json` and sets `is_indexed = TRUE` in PostgreSQL `knowledge_articles`.

### 6.E Canonical Agent 2 REST API Endpoints

All endpoints use canonical `ErrorResponse` and `PaginatedResponse[T]`.

1. **`POST /api/v1/incidents/{incident_id}/investigations`** (`responder+`)
   - Request: `{"trigger_reason": "manual" | "rejection_feedback" | "failed_recovery", "feedback_text": "string | null", "target_agents": ["monitoring_agent"] | null}`
   - Response (`202 Accepted`): `{"investigation_run_id": "uuid", "incident_id": "uuid", "run_number": 1, "status": "queued", "langgraph_thread_id": "..."}`
2. **`GET /api/v1/incidents/{incident_id}/investigations`** (`viewer+`) — List all investigation runs for an incident.
3. **`GET /api/v1/investigations/{run_id}`** (`viewer+`) — Full run details including all `agent_findings` (summary, confidence, limitations, follow-up checks, latency, token usage).
4. **`GET /api/v1/incidents/{incident_id}/evidence`** (`viewer+`) — Query params: `run_id`, `source_type`, `is_contradictory`. Returns verified evidence records with `raw_artifact_id` links.
5. **`GET /api/v1/incidents/{incident_id}/hypotheses`** (`viewer+`) — Query params: `run_id`. Returns ranked `RootCauseHypothesis` list ordered by `rank ASC`.

### 6.F Canonical SSE Events Emitted by Agent 2

Agent 2 publishes via `registry.sse_broker.publish(...)`:
- `investigation.started`, `agent.started`, `agent.completed`, `agent.failed`, `evidence.discovered`, `rca.generated` (exact payload schemas identical to Artifact 1 Section 6.D).

### 6.G File Ownership Matrix & Dependency Matrix (Identical to Artifact 1 Section 7)

Agent 2 owns ONLY:
- `backend/app/ai/**`
- `backend/app/schemas/agent.py`, `backend/app/schemas/investigation.py`
- `backend/app/repositories/investigation_repo.py`
- `backend/app/api/routers/investigations.py`
- `backend/tests/ai/**`

---

## 7. Directory Structure (Agent 2 Slice)

```text
backend/app/
├── ai/
│   ├── __init__.py                 # register(app, registry)
│   ├── service.py                  # InvestigationService (implements InvestigationTriggerProtocol)
│   ├── llm/
│   │   ├── base.py                 # BaseLLMProvider
│   │   ├── openai_provider.py
│   │   ├── anthropic_provider.py
│   │   ├── gemini_provider.py
│   │   ├── mock_provider.py        # Deterministic contract-compliant mock for offline demos/tests
│   │   └── factory.py              # get_llm_provider(settings)
│   ├── rag/
│   │   ├── embeddings.py           # SentenceTransformers + MockEmbeddingProvider
│   │   ├── chroma_client.py        # ChromaDB connection & collection helpers
│   │   ├── retriever.py            # KnowledgeRetriever (implements VectorSearchProtocol)
│   │   └── reranker.py             # Hybrid vector + service overlap + keyword reranker
│   ├── agents/
│   │   ├── base.py                 # Prompt templates + retry wrapper
│   │   ├── monitoring_agent.py
│   │   ├── log_analysis_agent.py
│   │   ├── security_agent.py
│   │   ├── knowledge_retrieval_agent.py
│   │   └── root_cause_agent.py
│   ├── scoring/
│   │   ├── evidence_validator.py   # Anti-hallucination grounding check
│   │   ├── contradiction_detector.py
│   │   └── confidence_scorer.py    # Transparent heuristic confidence scoring
│   └── graph/
│       ├── state.py                # InvestigationState
│       ├── nodes.py                # LangGraph node functions
│       ├── workflow.py             # StateGraph builder + Send() fan-out
│       └── checkpointer.py
├── repositories/
│   └── investigation_repo.py
├── schemas/
│   ├── agent.py
│   └── investigation.py
└── api/routers/
    └── investigations.py
```

---

## 8. Required Classes, Functions, Modules, and Interfaces

- `InvestigationService.start_investigation(db, incident_id, trigger_reason, feedback_text, target_agents) -> UUID`: Creates `InvestigationRun` row, transitions incident to `investigating` via Agent 1's `IncidentStateMachine`, launches LangGraph execution as a background `asyncio.Task` (or awaits directly in `sync=True` test mode), persists findings/evidence/hypotheses, transitions incident to `rca_ready`, and emits SSE + Audit events.
- `EvidenceValidator.validate(raw_refs, valid_source_ref_ids) -> tuple[list[EvidenceReference], int]`: Drops any `EvidenceReference` whose `source_ref_id` is NOT in `valid_source_ref_ids` (the real set of correlated `normalized_event.id`, `knowledge_article.id`, or `service.id` loaded from PostgreSQL). Logs dropped hallucinated refs in `limitations`.
- `ContradictionDetector.detect(evidence_list, agent_outputs) -> list[dict]`: Flags contradictions (e.g., Security Agent reports `threat_detected=False` while a low-score alert claims attack; or Monitoring reports healthy metrics for a service blamed by Log Analysis; or a distractor event on an unrelated service). Marks `is_contradictory=True` on conflicting evidence.
- `HeuristicConfidenceScorer.score(hypothesis, supporting_evidence, contradicting_evidence, agent_agreement_count) -> tuple[float, str]`: Computes deterministic heuristic confidence (Section 11.A).

---

## 9. Internal and External Dependencies

- **Internal (from Agent 1):** `app.core.config.settings`, `app.core.database.AsyncSessionLocal`, `app.core.interfaces.*`, `app.core.registry.ServiceRegistry`, `app.db.models.*`, `app.services.state_machine.IncidentStateMachine`.
- **External:** `langgraph`, `langchain-core`, `chromadb`, `sentence-transformers`, `httpx`, `pydantic`.

---

## 10. Detailed Implementation Strategy

1. **LLM Provider Abstraction First:** Implement `LLMProviderProtocol` with `MockLLMProvider` returning deterministic, scenario-aware structured outputs (recognizing `SCN-01`, `SCN-01-R`, `SCN-02`, `SCN-03`, `SCN-04` signals from the input events so the entire demo works offline at \$0 cost) AND real `OpenAI`, `Anthropic`, `Gemini` providers via `httpx` JSON-schema structured outputs.
2. **Evidence Grounding & Scoring:** Build `EvidenceValidator`, `ContradictionDetector`, and `HeuristicConfidenceScorer` with pure functions and 100% unit test coverage before wiring agents.
3. **ChromaDB RAG Retriever:** Build `ChromaClientWrapper` with graceful degradation (if ChromaDB is unreachable, `KnowledgeRetrievalAgent` returns `limitations=["ChromaDB unavailable"]` instead of crashing the investigation).
4. **LangGraph Workflow:** Wire parallel fan-out via LangGraph `Send` API, stream `agent.started` / `agent.completed` / `evidence.discovered` SSE events directly inside nodes, and persist results atomically at the end of `persist_and_emit`.
5. **Registration:** Export `register(app, registry)` in `backend/app/ai/__init__.py` to register `InvestigationService`, `LLMProvider`, `KnowledgeRetriever`, and mount `investigations.router`.

---

## 11. Algorithms and Important Business Logic

### 11.A Heuristic Confidence Scoring Formula (Explicitly Non-Calibrated)

> **Policy:** Confidence scores MUST be labeled as **heuristic** in `confidence_basis` unless calibrated against evaluation datasets.

For each candidate hypothesis `H`:
- `E_sup` = count of verified supporting evidence items (`max` contribution capped at `5` items -> `support_factor = min(1.0, len(E_sup) / 4.0)`)
- `A_agree` = fraction of completed specialist agents whose findings corroborate `H` (`0.0` to `1.0`)
- `avg_rel` = mean `relevance_score` of `E_sup` (`0.0` if empty)
- `C_pen` = contradiction penalty = `min(0.40, 0.15 * len(E_contra))`
- `L_raw` = `H.llm_raw_confidence`

```python
heuristic_score = (
    0.35 * support_factor
    + 0.25 * avg_rel
    + 0.20 * A_agree
    + 0.20 * L_raw
    - C_pen
)
# Hard cap when evidence is insufficient:
if len(E_sup) == 0:
    heuristic_score = min(heuristic_score, 0.20)
elif len(E_sup) == 1:
    heuristic_score = min(heuristic_score, 0.55)

final_confidence = round(max(0.05, min(0.95, heuristic_score)), 3)
```

`confidence_basis` string MUST explicitly state:
`"Heuristic score (uncalibrated): 35% evidence volume ({n} verified), 25% avg relevance ({r:.2f}), 20% cross-agent agreement ({a:.2f}), 20% LLM prior ({l:.2f}), minus {c:.2f} contradiction penalty."`

### 11.B Insufficient Evidence & Anti-Hallucination Policy
- Every `EvidenceReference.source_ref_id` MUST exist in `valid_source_ref_ids`. Any reference not found is **stripped** before RCA generation and logged as a validation warning.
- If `len(validated_evidence) == 0` across all agents, `RootCauseAgent` MUST NOT fabricate a root cause; it emits 1 hypothesis titled `"Insufficient Evidence — Manual Triage Required"` with `confidence <= 0.20`, `insufficient_evidence=True`, and actionable `recommended_follow_up_checks`.

---

## 12. PlantUML Diagram — LangGraph Investigation Workflow

```plantuml
@startuml
start
:load_context\n(Events, Topology, Valid IDs, Feedback);
:route_specialists\n(All 4 on initial; targeted subset on feedback);
fork
  :monitoring_agent\n(metrics + deploys);
fork again
  :log_analysis_agent\n(error clusters + traces);
fork again
  :security_agent\n(auth + WAF + CIDRs);
fork again
  :knowledge_retrieval_agent\n(ChromaDB RAG + rerank);
end fork
:aggregate_and_validate_evidence\n(Strip ungrounded refs);
:detect_contradictions\n(Flag conflicts & distractors);
:generate_ranked_rca\n(LLM synthesis + Heuristic Confidence);
:persist_and_emit\n(PostgreSQL + SSE rca.generated + Audit);
stop
@enduml
```

---

## 13. Security and Failure Handling Requirements

- **Prompt Injection Defense:** Wrap untrusted log messages/event payloads inside explicit XML delimiters (`<untrusted_telemetry>...</untrusted_telemetry>`) with system instructions forbidding following instructions inside telemetry.
- **No Raw Log Embeddings:** Only query/index curated knowledge articles and summaries in ChromaDB.
- **Graceful Degradation:** Single agent failure or ChromaDB outage degrades confidence and appends to `limitations` without crashing the investigation.
- **Cost & Token Guardrails:** Truncate event batches passed to prompts to top 30 highest-severity/most-recent events per run; record `token_usage_json` per `agent_findings` row.

---

## 14. Integration Instructions with Other Agents

- **With Agent 1:** Call `IncidentStateMachine.transition(db, incident, "investigating", ...)` and `"rca_ready"`; publish SSE events via `registry.sse_broker.publish(...)`.
- **With Agent 3:** Agent 3 triggers reinvestigation via `registry.investigation_trigger.start_investigation(db, incident_id, trigger_reason="rejection_feedback", feedback_text=rationale)` and reads `root_cause_hypotheses` + `evidence` directly from PostgreSQL. Agent 3 also uses `registry.llm_provider` and `registry.vector_search`.
- **With Agent 4:** Agent 4 consumes `GET /api/v1/incidents/{id}/investigations`, `/evidence`, `/hypotheses`, and live `agent.*` / `evidence.discovered` / `rca.generated` SSE events.

---

## 15. Contract-Compliant Mocks / Test Doubles

- `MockLLMProvider`: Deterministic provider enabled when `LLM_PROVIDER=mock`. Inspects incident events & feedback to produce realistic, grounded `AgentFindingOutput` and `RCAGenerationOutput` referencing **real** `event.id`s from the input (including dismissing the red herrings in `SCN-01`..`SCN-04`, and incorporating `SCN-01` knowledge article in `SCN-01-R`).
- `MockEmbeddingProvider`: Deterministic 384-dim unit vector generator for fast CI tests without downloading `all-MiniLM-L6-v2`.

---

## 16. Unit, Integration, and Contract Testing Requirements

Located in `backend/tests/ai/`:
1. `test_evidence_validator.py`: Proves fabricated `source_ref_id`s are stripped and insufficient evidence caps confidence `<= 0.20`.
2. `test_contradiction_detector.py`: Proves conflicting signals are flagged `is_contradictory=True` and reduce heuristic confidence.
3. `test_confidence_scorer.py`: Verifies exact heuristic formula and `confidence_basis` transparency.
4. `test_rag_retriever.py`: Verifies metadata pre-filtering, hybrid reranking, and graceful fallback when ChromaDB is offline.
5. `test_langgraph_workflow.py`: End-to-end graph execution for `SCN-01`..`SCN-04` using `MockLLMProvider`, partial agent failure resilience (1 agent throws exception -> graph still completes), and targeted reinvestigation with `feedback_text`.
6. `test_investigations_api.py`: Contract tests for all 5 endpoints in `investigations.py`.

---

## 17. Acceptance Criteria

- [ ] Parallel fan-out executes all 4 specialist agents concurrently and persists `agent_findings`, `evidence`, and `root_cause_hypotheses`.
- [ ] Every persisted `evidence` row references a real `source_ref_id` from PostgreSQL (zero fabricated evidence).
- [ ] Contradictory signals and distractors are detected and surfaced in `is_contradictory` and `contradicting_evidence_ids_json`.
- [ ] Single specialist failure does not abort the investigation run.
- [ ] Targeted reinvestigation with engineer `feedback_text` creates `run_number + 1`, runs targeted specialists, and produces updated hypotheses superseding prior ones.
- [ ] `SCN-01-R` retrieves the indexed `SCN-01` knowledge article from ChromaDB and cites it in `knowledge_retrieval_agent` findings.

---

## 18. Definition of Done

1. All files owned by Agent 2 implemented, type-checked, and `ruff check` clean.
2. `pytest backend/tests/ai` passes 100%.
3. Zero imports from `backend/app/ops/**` and zero edits to files owned by Agents 1, 3, or 4.
4. `register(app, registry)` cleanly wires Agent 2 into Agent 1's `main.py`.

---

## 19. Ordered Implementation Checklist

1. Create `backend/app/schemas/agent.py` and `backend/app/schemas/investigation.py`.
2. Implement `backend/app/ai/llm/` (`base.py`, `mock_provider.py`, `openai_provider.py`, `anthropic_provider.py`, `gemini_provider.py`, `factory.py`).
3. Implement `backend/app/ai/rag/` (`embeddings.py`, `chroma_client.py`, `reranker.py`, `retriever.py`).
4. Implement `backend/app/ai/scoring/` (`evidence_validator.py`, `contradiction_detector.py`, `confidence_scorer.py`).
5. Implement the 5 agents in `backend/app/ai/agents/`.
6. Implement LangGraph state, nodes, checkpointer, and workflow in `backend/app/ai/graph/`.
7. Implement `backend/app/repositories/investigation_repo.py` and `backend/app/ai/service.py`.
8. Implement `backend/app/api/routers/investigations.py` and `backend/app/ai/__init__.py`.
9. Write and run all tests in `backend/tests/ai/`.

---

## 20. Ready-to-Use Implementation Instruction for Hydrogen Agent 2

```text
You are Hydrogen Agent 2, responsible for the AI Multi-Agent Investigation Engine, LangGraph Orchestration, Evidence Validation, Heuristic Confidence Scoring, Ranked RCA, and ChromaDB RAG Retrieval of the Autonomous Incident War Room Agent.

Read `docs/implementation/02_AI_INVESTIGATION_ENGINE.md` in full and treat Section 6 (Canonical Shared Contracts) and Section 7 (File Ownership) as strict, immutable contracts.

Your branch is `feat/agent-2-ai-engine`.
Rules:
1. Create and modify ONLY files assigned to Agent 2 (`backend/app/ai/**`, `backend/app/schemas/agent.py`, `backend/app/schemas/investigation.py`, `backend/app/repositories/investigation_repo.py`, `backend/app/api/routers/investigations.py`, `backend/tests/ai/**`).
2. Never import from `backend/app/ops/**`; communicate with other subsystems strictly through `backend/app/core/interfaces.py` and `ServiceRegistry`.
3. Implement the configurable LLM provider abstraction (`openai`, `anthropic`, `gemini`, and deterministic scenario-aware `mock`).
4. Implement the LangGraph parallel fan-out/fan-in workflow for Monitoring, Log Analysis, Security, and Knowledge Retrieval agents, followed by Evidence Validation (zero fabricated evidence), Contradiction Detection, Heuristic Confidence Scoring, and Ranked RCA Generation.
5. Support targeted reinvestigation (`trigger_reason='rejection_feedback'|'failed_recovery'`) incorporating engineer feedback and selective specialist execution.
6. Implement ChromaDB retrieval with `all-MiniLM-L6-v2` (plus mock embeddings for tests), metadata pre-filtering, and hybrid reranking. Never embed raw logs.
7. Export `register(app, registry)` in `backend/app/ai/__init__.py` and verify 100% pass rate on `pytest backend/tests/ai`.
```
