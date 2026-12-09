# 03 — Remediation, HITL Approval, Sandbox Execution, Audit, Knowledge & Evaluation

> **Assigned Agent:** Hydrogen Agent 3 (Operations, Security, Governance & Evaluation Lead)  
> **Project:** Autonomous Incident War Room Agent (Hackathon Edition)  
> **Git Branch:** `feat/agent-3-remediation-ops`  
> **Status:** Authoritative Implementation Specification (Single Source of Truth)

---

## 1. Project Overview and Problem Context

Diagnosing a root cause is only half the battle. Autonomous remediation without strict governance is unacceptable in enterprise production environments: unchecked automation can cause cascading outages, execute stale plans, or bypass security controls. Equally, once an incident is resolved, organizations lose institutional memory unless postmortems are captured, indexed for semantic retrieval, and measured against rigorous MTTR and accuracy benchmarks.

**Agent 3** owns the **Remediation, Governance, Execution, Recovery Verification, Communication, Audit, Knowledge Learning, and Evaluation** subsystem of the **Autonomous Incident War Room Agent**. Every state-mutating action is constrained to an allowlisted catalog, validated by deterministic policy rules, cryptographically bound to a human `approver`'s decision over exact `(action_id, version, parameters_sha256)`, executed idempotently against deterministic sandbox infrastructure, and verified for recovery before closing the loop.

**Core Lifecycle Position:**
`... → Ranked RCA (Agent 2) → [Remediation Proposal → Human Approval → Policy Validation → Controlled Sandbox Execution → Recovery Verification → Stakeholder Comms & Postmortem/Knowledge Indexing (Agent 3)]`
- **Rejection loop:** Human rejection (`POST /remediations/{id}/reject`) immediately invokes Agent 2 via `InvestigationTriggerProtocol` with `trigger_reason="rejection_feedback"`.
- **Failed recovery loop:** Failed verification returns the incident to `investigating` via `InvestigationTriggerProtocol` with `trigger_reason="failed_recovery"` — **never** bypassing future human approval.

---

## 2. Relevant Functional Requirements & Traceability Matrix

| ID | Requirement Name | Primary Owner | Agent 3 Role |
| :--- | :--- | :--- | :--- |
| **FR-01** | Event Ingestion, Normalization & Artifacts | Agent 1 | Uses `ArtifactService` to store execution logs & postmortem Markdown |
| **FR-02** | Correlation, Topology & State Machine | Agent 1 | Enforces state transitions via `IncidentStateMachine` |
| **FR-03** | Parallel Multi-Agent Investigation | Agent 2 | Triggers reinvestigation via `InvestigationTriggerProtocol` |
| **FR-04** | Evidence Aggregation & Ranked RCA | Agent 2 | Consumes persisted `root_cause_hypotheses` & `evidence` |
| **FR-05** | Structured Remediation Proposal & Rollback Planning | **Agent 3** | **Primary Owner:** Remediation Agent, allowlisted actions, parameter hashing, rollback plans |
| **FR-06** | Human Approval Workflow, RBAC & Reinvestigation | **Agent 3** | **Primary Owner:** JWT auth, RBAC, version+hash approval binding, expiry, rejection loop |
| **FR-07** | Policy Validation, Sandbox Execution & Recovery Verification | **Agent 3** | **Primary Owner:** Deterministic policy engine, idempotent sandbox executor, recovery verifier |
| **FR-08** | Stakeholder Communication & Immutable Audit Logging | **Agent 3** | **Primary Owner:** Communication Agent + hash-chained append-only `AuditService` |
| **FR-09** | Postmortem, Knowledge Articles & Incident Learning (RAG) | **Agent 3** | **Primary Owner (Write/Index):** Postmortem generator, KA CRUD, ChromaDB chunking & indexing |
| **FR-10** | War Room UI, Observability & MTTR Evaluation | Agent 4 / **Agent 3** | **Co-Owner (Eval):** Reproducible evaluation harness & MTTR comparison APIs |

---

## 3. Complete Architectural Context

Agent 3 lives inside `backend/app/ops/` as a self-contained vertical slice of the FastAPI modular monolith and registers itself via `backend/app/ops/__init__.py` (`def register(app: FastAPI, registry: ServiceRegistry) -> None`).

### Deterministic vs. LLM Reasoning Boundary (Agent 3)
- **Strictly Deterministic (Zero LLM Trust):** JWT issuance/verification, RBAC role enforcement, canonical JSON `parameters_sha256` computation, approval binding & expiration verification, allowlist & parameter policy validation, idempotent execution locking, sandbox state mutations, recovery metric threshold checks, hash-chained audit logging, ChromaDB chunking/upserting, and MTTR / RCA accuracy evaluation scoring.
- **LLM-Assisted (Structured Output via `registry.llm_provider`):** Drafting remediation action selection/parameters (`RemediationAgent` — subsequently validated by deterministic policy engine), drafting audience-tailored stakeholder communications (`CommunicationAgent`), and drafting postmortem summaries (`PostmortemService`).

---

## 4. Exact Scope and Ownership Boundaries

Agent 3 is the **sole owner** of:
1. **Authentication & RBAC:** `backend/app/ops/auth/jwt_service.py`, `auth_provider.py` (implements `AuthProviderProtocol`).
2. **Remediation Agent & Action Catalog:** `backend/app/ops/remediation/catalog.py`, `remediation_agent.py`, `policy_validator.py`, `approval_service.py`, `sandbox_executor.py`, `recovery_verifier.py`.
3. **Communication Agent & Service:** `backend/app/ops/comms/communication_agent.py`, `comms_service.py`.
4. **Immutable Audit Service:** `backend/app/ops/audit/audit_service.py` (implements `AuditLoggerProtocol`).
5. **Postmortem & Knowledge Indexing Service:** `backend/app/ops/knowledge/postmortem_service.py`, `chunker.py`, `indexer.py`.
6. **Reproducible Evaluation & MTTR Harness:** `backend/app/ops/evaluation/evaluator.py`, `manual_baselines.py`.
7. **Ops Repository & Schemas:** `backend/app/repositories/ops_repo.py`, `backend/app/schemas/auth.py`, `remediation.py`, `ops.py`, `evaluation.py`.
8. **Six REST Routers:** `backend/app/api/routers/auth.py`, `remediations.py`, `communications.py`, `knowledge.py`, `audit.py`, `evaluations.py`.
9. **Module Registration Entrypoint:** `backend/app/ops/__init__.py` (`register(app, registry)`).
10. **Ops/Security/Eval Tests:** `backend/tests/ops/**`.

---

## 5. Responsibilities Explicitly Outside Agent 3's Scope

Agent 3 MUST NOT:
- Modify `backend/app/db/models.py`, Alembic migrations, `main.py`, `docker-compose.yml`, or `pyproject.toml` (`Agent 1`).
- Modify `backend/app/ai/**` or import directly from `backend/app/ai.*` (`Agent 2` — use `ServiceRegistry` protocols exclusively so zero circular dependencies exist).
- Modify `frontend/**` (`Agent 4`).

---

## 6. Canonical Shared Contracts and Schemas

### 6.A Relevant PostgreSQL Tables (Identical to Artifact 1 Section 6.A)

Agent 3 owns business logic for:
- `users` (`id`, `email`, `full_name`, `password_hash`, `role`: `viewer|responder|approver|admin`, `is_active`)
- `remediation_actions` (`id`, `incident_id`, `investigation_run_id`, `hypothesis_id`, `action_type`, `target_service_id`, `title`, `description`, `parameters_json`, `parameters_sha256`, `version`, `risk_level`, `rollback_plan_json`, `expected_impact`, `policy_validation_status`, `policy_violations_json`, `status`)
- `human_approvals` (`id`, `incident_id`, `remediation_action_id`, `action_version`, `action_parameters_sha256`, `decision`, `decided_by_user_id`, `rationale`, `expires_at`, `decided_at`)
- `execution_runs` (`id`, `incident_id`, `remediation_action_id`, `approval_id`, `idempotency_key` UNIQUE, `status`, `sandbox_target`, `command_summary`, `stdout_artifact_id`, `result_json`, `started_at`, `completed_at`, `error_message`)
- `recovery_verifications` (`id`, `incident_id`, `execution_run_id`, `status`, `checks_json`, `metrics_snapshot_json`, `summary`, `verified_at`)
- `stakeholder_updates` (`id`, `incident_id`, `audience`, `channel`, `title`, `body_markdown`, `incident_status_at_time`, `generated_by`, `created_at`)
- `knowledge_articles` (`id`, `incident_id`, `title`, `summary`, `root_cause_summary`, `resolution_summary`, `prevention_actions_json`, `affected_services_json`, `tags_json`, `chroma_doc_ids_json`, `raw_artifact_id`, `is_indexed`)
- `audit_logs` (`id`, `incident_id`, `actor_type`, `actor_id`, `action`, `resource_type`, `resource_id`, `details_json`, `ip_address`, `prev_hash`, `entry_hash` UNIQUE, `created_at`)
- `evaluation_runs` (`id`, `scenario_id`, `mode`, `incident_id`, `ground_truth_rca`, `predicted_rca`, `rca_match_score`, `precision_at_1`, `detection_to_rca_seconds`, `total_mttr_seconds`, `approval_wait_seconds`, `recovery_success`, `details_json`)

### 6.B Allowlisted Remediation Action Catalog (Strict Schema Validation)

Only these 8 `remediation_action_type` enum values are permitted; any other action type is rejected by the Policy Validator:

| `action_type` | Required `parameters_json` Keys & Guardrails | Default Risk |
| :--- | :--- | :--- |
| `rollback_deployment` | `{"target_version": str, "reason": str}` (must differ from current version) | `medium` |
| `restart_service` | `{"rolling": bool, "max_unavailable": int (1..2)}` | `low` |
| `scale_replicas` | `{"desired_replicas": int (1..20)}` (cannot scale to 0) | `low` |
| `adjust_db_pool` | `{"max_pool_size": int (20..200), "pool_timeout_sec": int (5..60)}` | `medium` |
| `flush_cache` | `{"key_prefix": str (non-empty, not "*" for tier0)}` | `medium` |
| `enable_rate_limit` | `{"requests_per_minute": int (10..10000), "endpoint": str}` | `low` |
| `block_ip_range` | `{"cidr": str (valid IPv4 CIDR, prefix >= /16, never 0.0.0.0/0), "ttl_minutes": int (5..1440)}` | `high` |
| `toggle_feature_flag` | `{"flag_name": str, "enabled": bool}` | `low` |

**Canonical Parameter Hashing (`parameters_sha256`):**
```python
import hashlib, json
def compute_parameters_sha256(parameters: dict) -> str:
    canonical = json.dumps(parameters, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
```

### 6.C Canonical Agent 3 REST API Endpoints

All endpoints use canonical `ErrorResponse` and `PaginatedResponse[T]`.

1. **`POST /api/v1/auth/login`** (Public): `{"email": str, "password": str}` -> `{"access_token": str, "token_type": "bearer", "expires_in": 28800, "user": {id, email, full_name, role}}`.
2. **`GET /api/v1/auth/me`** (Any Auth): Current user profile.
3. **`POST /api/v1/incidents/{incident_id}/remediations/propose`** (`responder+`): Body `{"hypothesis_id": "uuid | null"}` (defaults to rank-1 hypothesis). Invokes Remediation Agent + Policy Pre-Check, transitions incident `rca_ready -> remediation_proposed -> pending_approval`, emits `remediation.proposed` & `approval.requested`.
4. **`GET /api/v1/incidents/{incident_id}/remediations`** (`viewer+`): List all remediation actions with embedded approvals & policy status.
5. **`POST /api/v1/remediations/{action_id}/approve`** (`approver` or `admin` ONLY — returns `403` for `viewer`/`responder`):
   ```json
   // Request
   {
     "action_version": 1,
     "action_parameters_sha256": "e3b0c44298fc1c149afbf4c8996fb924...",
     "rationale": "Verified rollback target v2.13.4 is last known good release."
   }
   ```
   - Validates `action.version == req.action_version` and `action.parameters_sha256 == req.action_parameters_sha256` (else `409 Conflict / STALE_APPROVAL_MISMATCH`).
   - Persists `HumanApproval` with `expires_at = NOW() + APPROVAL_TTL_MINUTES`, transitions action & incident to `approved`, emits `approval.decided`, logs audit.
6. **`POST /api/v1/remediations/{action_id}/reject`** (`approver` or `admin` ONLY):
   - Request: `{"rationale": str (min 5 chars), "target_agents": list[str] | null}`
   - Persists `HumanApproval(decision='rejected')`, marks action `rejected`, transitions incident `pending_approval -> investigating`, calls `registry.investigation_trigger.start_investigation(db, incident_id, trigger_reason="rejection_feedback", feedback_text=req.rationale, target_agents=req.target_agents)`.
7. **`POST /api/v1/remediations/{action_id}/execute`** (`approver` or `admin` ONLY):
   - Header or Body `idempotency_key` (required).
   - **Strict Gate (All 6 Checks Must Pass):**
     1. Action status is `approved` and incident status is `approved`.
     2. Latest `HumanApproval` for `action_id` has `decision == 'approved'`.
     3. `approval.action_version == action.version` AND `approval.action_parameters_sha256 == action.parameters_sha256`.
     4. `approval.expires_at > NOW()` (else marks action `expired`, returns `409 Conflict / APPROVAL_EXPIRED`).
     5. Policy Validator re-runs and returns `passed` (else `422 Unprocessable Entity / POLICY_VIOLATION`).
     6. `idempotency_key` not previously executed (if duplicate key exists, returns existing `ExecutionRun` with `200 OK` without re-executing).
   - Executes against `SandboxStateStore`, stores execution log as `raw_artifact`, automatically triggers `RecoveryVerifier`, transitions to `resolved` (on pass) or back to `investigating` (on fail, triggering `failed_recovery` reinvestigation).
8. **`GET /api/v1/incidents/{incident_id}/executions`** (`viewer+`) & **`GET /api/v1/incidents/{incident_id}/verifications`** (`viewer+`).
9. **`GET /api/v1/incidents/{incident_id}/communications`** (`viewer+`) & **`POST /api/v1/incidents/{incident_id}/communications/generate`** (`responder+`): Body `{"audience": "executive"|"engineering"|"customer_status", "channel": "war_room"|"status_page"|"slack_sim"|"email_sim"}`.
10. **`GET /api/v1/knowledge`**, **`GET /api/v1/knowledge/search?q=...&service=...&top_k=5`**, **`GET /api/v1/knowledge/{article_id}`** (`viewer+`), **`POST /api/v1/incidents/{incident_id}/postmortem`** (`responder+`): Generates postmortem Markdown artifact, creates `KnowledgeArticle`, chunks & upserts into ChromaDB `incident_knowledge_articles`, sets `is_indexed=True`, transitions resolved incident to `closed`.
11. **`GET /api/v1/audit`**, **`GET /api/v1/incidents/{incident_id}/audit`** (`viewer+`): Returns hash-chained audit records + `chain_valid: bool` integrity indicator.
12. **`GET /api/v1/evaluations`**, **`POST /api/v1/evaluations/run`** (`responder+`), **`GET /api/v1/evaluations/summary`** (`viewer+`).

### 6.D Canonical Vector Database Write Contract (Identical to Artifact 2 Section 6.D)
- Collection: `incident_knowledge_articles` (`{"hnsw:space": "cosine"}`).
- Chunking: Markdown heading-aware + max `512` tokens / `64` overlap.
- Deterministic ID: `ka:{article_id}:chunk:{chunk_index}`.
- Metadata fields: `article_id`, `incident_id`, `raw_artifact_id`, `affected_services`, `primary_service`, `severity`, `tags`, `section`, `created_at_epoch`.
- Embedding model: `all-MiniLM-L6-v2` (or `MockEmbeddingProvider` when `EMBEDDING_PROVIDER=mock`).

### 6.E Canonical SSE Events Emitted by Agent 3
`remediation.proposed`, `approval.requested`, `approval.decided`, `execution.started`, `execution.completed`, `recovery.verified`, `communication.generated`, `incident.resolved` (exact payload schemas identical to Artifact 1 Section 6.D).

### 6.F File Ownership Matrix & Dependency Matrix (Identical to Artifact 1 Section 7)
Agent 3 owns ONLY:
- `backend/app/ops/**`
- `backend/app/schemas/auth.py`, `remediation.py`, `ops.py`, `evaluation.py`
- `backend/app/repositories/ops_repo.py`
- `backend/app/api/routers/auth.py`, `remediations.py`, `communications.py`, `knowledge.py`, `audit.py`, `evaluations.py`
- `backend/tests/ops/**`

---

## 7. Directory Structure (Agent 3 Slice)

```text
backend/app/
├── ops/
│   ├── __init__.py                     # register(app, registry)
│   ├── auth/
│   │   ├── jwt_service.py              # HS256 JWT + bcrypt helpers
│   │   └── auth_provider.py            # JWTAuthProvider (AuthProviderProtocol)
│   ├── remediation/
│   │   ├── catalog.py                  # Allowlisted action schemas & parameter hash
│   │   ├── remediation_agent.py        # LLM-assisted proposal generator + fallback
│   │   ├── policy_validator.py         # Deterministic policy & guardrail checks
│   │   ├── approval_service.py         # HITL approve/reject + hash/version/TTL checks
│   │   ├── sandbox_executor.py         # Idempotent executor mutating SandboxStateStore
│   │   └── recovery_verifier.py        # Post-execution health checks + fail loop-back
│   ├── comms/
│   │   ├── communication_agent.py      # Audience-tailored update generator
│   │   └── comms_service.py
│   ├── audit/
│   │   └── audit_service.py            # Hash-chained append-only AuditLoggerProtocol
│   ├── knowledge/
│   │   ├── postmortem_service.py       # Postmortem Markdown + KnowledgeArticle creation
│   │   ├── chunker.py                  # Section + 512/64 sliding window chunker
│   │   └── indexer.py                  # ChromaDB upsert for incident_knowledge_articles
│   └── evaluation/
│       ├── manual_baselines.py         # Reproducible manual triage step definitions
│       └── evaluator.py                # Automated evaluation runner & MTTR comparator
├── repositories/
│   └── ops_repo.py
├── schemas/
│   ├── auth.py
│   ├── remediation.py
│   ├── ops.py
│   └── evaluation.py
└── api/routers/
    ├── auth.py
    ├── remediations.py
    ├── communications.py
    ├── knowledge.py
    ├── audit.py
    └── evaluations.py
```

---

## 8. Required Classes, Functions, Modules, and Interfaces

- `JWTAuthProvider` (implements `AuthProviderProtocol`): Supports `Authorization: Bearer <token>` header AND `?token=<token>` query param for SSE. Exposes `require_roles(*roles)` FastAPI dependency raising `401`/`403`.
- `AuditService` (implements `AuditLoggerProtocol`): Computes `entry_hash = sha256(f"{prev_hash}|{actor_type}|{actor_id}|{action}|{resource_type}|{resource_id}|{canonical_details}|{created_at_iso}")`. Genesis `prev_hash` is `"0" * 64`. Exposes `verify_chain(db, incident_id=None) -> bool`.
- `PolicyValidator.validate(action: RemediationAction, target_service: Service) -> PolicyResult`: Deterministic validation against `catalog.py` rules (e.g., blocks `0.0.0.0/0` CIDR, blocks `desired_replicas == 0`, blocks `flush_cache("*")` on `tier0`, requires non-empty `rollback_plan_json`).
- `SandboxExecutor.execute(db, action, approval, idempotency_key)`: Runs the 6-step gate, applies the deterministic mutation to Agent 1's `SandboxStateStore` (e.g., `rollback_deployment` sets `checkout-service` version to `v2.13.4` and drops simulated DB pool usage from `50/50` to `11/50`; `block_ip_range` adds `198.51.100.0/24` to WAF deny list and drops auth error rate from `99.1%` to `0.4%`), writes command stdout to `ArtifactService`, and returns `ExecutionRun`.
- `RecoveryVerifier.verify(db, incident, execution_run)`: Evaluates 3 deterministic checks against `SandboxStateStore` (error rate threshold, latency p95 threshold, resource saturation threshold). If all pass -> `status='passed'`, transitions incident to `resolved`, computes `mttr_seconds = int((resolved_at - detected_at).total_seconds())`, emits `recovery.verified` & `incident.resolved`. If any fails -> `status='failed'`, transitions incident to `investigating`, invokes `InvestigationTriggerProtocol.start_investigation(..., trigger_reason="failed_recovery")`.

---

## 9. Internal and External Dependencies

- **Internal (from Agent 1):** `app.core.config`, `app.core.interfaces`, `app.core.registry`, `app.db.models`, `app.services.state_machine`, `app.services.artifact_service`, `app.fixtures.sandbox_state`, `app.fixtures.scenarios`.
- **Internal (from Agent 2 via `ServiceRegistry` ONLY):** `registry.llm_provider`, `registry.investigation_trigger`, `registry.vector_search`.
- **External:** `PyJWT`, `passlib[bcrypt]`, `chromadb`, `sentence-transformers`, `pydantic`.

---

## 10. Detailed Implementation Strategy

1. **Auth & Audit First:** Implement `JWTAuthProvider` and `AuditService` and register both into `ServiceRegistry` inside `ops/__init__.py` so all protected routes and audit trails work immediately.
2. **Governance Core (Catalog + Policy + Approval):** Implement `catalog.py`, `policy_validator.py`, and `approval_service.py` with exhaustive unit tests proving approval bypass, stale hash, expired TTL, and low-privilege execution are impossible.
3. **Sandbox Execution & Recovery Verification:** Wire `SandboxExecutor` and `RecoveryVerifier` to `SandboxStateStore` so all 4 synthetic scenarios (`SCN-01`..`SCN-04`) plus `SCN-01-R` recover cleanly when the right action is approved, and deterministically fail verification when a wrong action (e.g., `flush_cache` on a DB pool leak) is executed!
4. **Comms, Postmortem & ChromaDB Indexing:** Implement `CommunicationAgent`, `PostmortemService`, and `KnowledgeIndexer` writing to `incident_knowledge_articles` so resolving `SCN-01` immediately enables RAG reuse in `SCN-01-R`.
5. **Reproducible Evaluation Harness:** Implement `EvaluationRunner` measuring real execution timings and RCA ground-truth matching without ever fabricating metrics.

---

## 11. Algorithms and Important Business Logic

### 11.A Hash-Chained Audit Log Integrity
- On every `AuditService.log()`, acquire a lightweight DB transaction lock (`SELECT entry_hash FROM audit_logs ORDER BY created_at DESC, id DESC LIMIT 1 FOR UPDATE`), compute `entry_hash`, and `INSERT`.
- Never expose `UPDATE` or `DELETE` methods on `audit_logs`.

### 11.B Reproducible MTTR & RCA Evaluation Methodology (Never Fabricated)
- **Ground Truth:** Loaded directly from Agent 1's `backend/app/fixtures/scenarios.py` (`expected_rca_keywords`, `expected_primary_service`, `expected_action_type`).
- **Agent-Assisted Mode (`mode='agent_assisted'`):** Actually runs the live pipeline (`trigger scenario -> wait for investigation -> propose remediation -> simulate approver latency if configured or measure real timestamp -> execute -> verify`) and records **actual measured wall-clock seconds** (`detection_to_rca_seconds`, `total_mttr_seconds`, `approval_wait_seconds`), `precision_at_1` (whether rank-1 hypothesis matches ground truth service + root cause keywords >= 0.70), and `recovery_success`.
- **Manual Baseline Mode (`mode='manual_baseline'`):** Uses a transparent, documented manual-workflow timing model (or interactive manual stopwatch run recorded via API) based on explicit, auditable step durations (alert triage, log grep, dependency trace, runbook lookup, change execution, verification) clearly tagged `manual_baseline` in `details_json` so judges can inspect every assumption and compare apples-to-apples without fabricated numbers.

---

## 12. PlantUML Sequence Diagram — HITL Approval, Execution & Recovery Loop

```plantuml
@startuml
actor "Approver" as usr
participant "POST /remediations/{id}/approve" as app_api
participant "POST /remediations/{id}/execute" as exec_api
participant "PolicyValidator" as pol
participant "SandboxExecutor" as sbx
participant "RecoveryVerifier" as ver
participant "InvestigationTrigger\n(Agent 2 via Protocol)" as inv
participant "AuditService" as aud

usr -> app_api : approve(version, parameters_sha256, rationale)
app_api -> app_api : Check RBAC (approver|admin) & hash/version match
app_api -> aud : log("remediation.approved")
app_api --> usr : 200 OK (HumanApproval, expires_at)

usr -> exec_api : execute(idempotency_key)
exec_api -> exec_api : Verify approved + hash/version + not expired + idempotency
exec_api -> pol : validate(action, target_service)
pol --> exec_api : PASSED
exec_api -> sbx : execute_in_sandbox(action)
sbx --> exec_api : ExecutionRun(succeeded, stdout_artifact_id)
exec_api -> ver : verify(incident, execution_run)
alt Recovery Checks PASS
  ver -> aud : log("incident.resolved")
  ver --> exec_api : RecoveryVerification(passed) -> Incident RESOLVED
else Recovery Checks FAIL
  ver -> aud : log("recovery.failed_reinvestigating")
  ver -> inv : start_investigation(trigger_reason="failed_recovery")
  ver --> exec_api : RecoveryVerification(failed) -> Incident INVESTIGATING (No approval bypass!)
end
@enduml
```

---

## 13. Security and Failure Handling Requirements

- **Zero Approval Bypass:** `SandboxExecutor` refuses to run unless a valid, unexpired `HumanApproval(decision='approved')` matching exact `(action_version, action_parameters_sha256)` exists in PostgreSQL.
- **RBAC Enforcement:** `viewer` (read-only), `responder` (ingest, investigate, propose, comms, postmortem), `approver` (responder + approve/reject/execute), `admin` (all + service topology).
- **Idempotency:** Duplicate `POST /execute` with the same `idempotency_key` returns the existing `ExecutionRun` safely without mutating sandbox state twice.
- **ChromaDB Indexing Resilience:** If ChromaDB is temporarily unreachable during postmortem creation, persist `KnowledgeArticle(is_indexed=False)` in PostgreSQL and return a warning rather than losing the postmortem.

---

## 14. Integration Instructions with Other Agents

- **With Agent 1:** Call `register(app, registry)` in `ops/__init__.py` to register `JWTAuthProvider`, `AuditService`, and mount all 6 routers. Mutate/read `SandboxStateStore` from `app.fixtures.sandbox_state`.
- **With Agent 2:** Never import `app.ai.*`. Call `registry.investigation_trigger.start_investigation(...)` on rejection and failed recovery, `registry.llm_provider.generate_structured(...)` in `RemediationAgent`/`CommunicationAgent`, and `registry.vector_search.search_knowledge(...)` in `GET /api/v1/knowledge/search`.
- **With Agent 4:** Return `action.version` and `action.parameters_sha256` on `GET /remediations` so Agent 4's Approve modal sends them back verbatim on `POST /approve`.

---

## 15. Contract-Compliant Mocks / Test Doubles

For independent testing before Agent 2 merges:
- `FakeLLMProvider` (in `backend/tests/ops/conftest.py`) implementing `LLMProviderProtocol` returning deterministic `RemediationProposalItem` and `StakeholderUpdate` payloads.
- `SpyInvestigationTrigger` recording calls to `start_investigation(trigger_reason, feedback_text)` so Agent 3 can assert rejection & failed-recovery loops without Agent 2's LangGraph running.

---

## 16. Unit, Integration, and Contract Testing Requirements

Located in `backend/tests/ops/`:
1. `test_auth_rbac.py`: JWT issuance, expiry, role enforcement (`viewer` & `responder` get `403` on `/approve` and `/execute`).
2. `test_policy_validator.py`: Allowlist enforcement, `0.0.0.0/0` CIDR blocked, `replicas=0` blocked, missing rollback plan blocked.
3. `test_approval_security.py`: Stale version rejected (`409`), tampered `parameters_sha256` rejected (`409`), expired approval rejected (`409`), direct execute without approval rejected (`409`), duplicate `idempotency_key` does not double-execute.
4. `test_rejection_and_failed_recovery.py`: Rejection triggers `start_investigation(trigger_reason='rejection_feedback')`; wrong remediation fails recovery verification and loops back to `investigating` without bypassing approval.
5. `test_audit_chain.py`: Verifies hash chain integrity passes normally and detects tampered DB row.
6. `test_postmortem_and_indexing.py`: Postmortem creates Markdown artifact, `KnowledgeArticle`, and indexes chunks into ChromaDB with deterministic `ka:{id}:chunk:{idx}` IDs.
7. `test_evaluation_harness.py`: Runs `SCN-01` evaluation and verifies real non-fabricated metrics persisted to `evaluation_runs`.

---

## 17. Acceptance Criteria

- [ ] `POST /api/v1/auth/login` authenticates seeded users and enforces RBAC across all endpoints.
- [ ] Approval is cryptographically bound to `(version, parameters_sha256)` and expires after `APPROVAL_TTL_MINUTES`.
- [ ] Rejecting a remediation transitions incident to `investigating` and triggers targeted reinvestigation with rationale.
- [ ] Executing an approved remediation for `SCN-01`..`SCN-04` mutates `SandboxStateStore`, passes `RecoveryVerifier`, transitions incident to `resolved`, and records `mttr_seconds`.
- [ ] Executing an ineffective remediation fails `RecoveryVerifier` and returns incident to `investigating` without bypassing future approval.
- [ ] `POST /api/v1/incidents/{id}/postmortem` creates a `KnowledgeArticle` and indexes chunks in ChromaDB (`is_indexed=True`).
- [ ] `GET /api/v1/audit` returns hash-chained entries with `chain_valid: true`.

---

## 18. Definition of Done

1. All files owned by Agent 3 implemented, type-checked, and `ruff check` clean.
2. `pytest backend/tests/ops` passes 100%.
3. Zero imports from `backend/app/ai/**` and zero edits to files owned by Agents 1, 2, or 4.
4. `register(app, registry)` cleanly wires Agent 3 into Agent 1's `main.py`.

---

## 19. Ordered Implementation Checklist

1. Create schemas `backend/app/schemas/auth.py`, `remediation.py`, `ops.py`, `evaluation.py`.
2. Implement `backend/app/repositories/ops_repo.py`.
3. Implement `backend/app/ops/auth/` (`jwt_service.py`, `auth_provider.py`) and `backend/app/api/routers/auth.py`.
4. Implement `backend/app/ops/audit/audit_service.py` and `backend/app/api/routers/audit.py`.
5. Implement `backend/app/ops/remediation/` (`catalog.py`, `policy_validator.py`, `remediation_agent.py`, `approval_service.py`, `sandbox_executor.py`, `recovery_verifier.py`) and `remediations.py` router.
6. Implement `backend/app/ops/comms/` and `communications.py` router.
7. Implement `backend/app/ops/knowledge/` (`chunker.py`, `indexer.py`, `postmortem_service.py`) and `knowledge.py` router.
8. Implement `backend/app/ops/evaluation/` (`manual_baselines.py`, `evaluator.py`) and `evaluations.py` router.
9. Implement `backend/app/ops/__init__.py` (`register(app, registry)`).
10. Write and run all tests in `backend/tests/ops/`.

---

## 20. Ready-to-Use Implementation Instruction for Hydrogen Agent 3

```text
You are Hydrogen Agent 3, responsible for Authentication/RBAC, Remediation Agent, Human-in-the-Loop Approval Workflow, Policy Validation, Controlled Sandbox Execution, Recovery Verification, Communication Agent, Immutable Hash-Chained Audit Logging, Postmortem & Knowledge Indexing (ChromaDB), and the Reproducible MTTR Evaluation Harness.

Read `docs/implementation/03_REMEDIATION_AND_OPERATIONS.md` in full and treat Section 6 (Canonical Shared Contracts) and Section 7 (File Ownership) as strict, immutable contracts.

Your branch is `feat/agent-3-remediation-ops`.
Rules:
1. Create and modify ONLY files assigned to Agent 3 (`backend/app/ops/**`, `backend/app/schemas/{auth,remediation,ops,evaluation}.py`, `backend/app/repositories/ops_repo.py`, `backend/app/api/routers/{auth,remediations,communications,knowledge,audit,evaluations}.py`, `backend/tests/ops/**`).
2. Never import from `backend/app/ai/**`; communicate with Agent 2 strictly through `ServiceRegistry` protocols (`investigation_trigger`, `llm_provider`, `vector_search`).
3. Enforce zero approval bypass: every execution MUST verify `approver|admin` RBAC, an active unexpired `HumanApproval(decision='approved')` matching exact `(version, parameters_sha256)`, deterministic policy validation against the 8 allowlisted actions, and `Idempotency-Key` uniqueness.
4. Route human rejections and failed recovery verifications back to `investigating` via `registry.investigation_trigger.start_investigation(...)` without bypassing future approval.
5. Implement hash-chained append-only audit logging, postmortem generation + ChromaDB indexing (`ka:{article_id}:chunk:{idx}`), and a reproducible, non-fabricated MTTR evaluation harness.
6. Export `register(app, registry)` in `backend/app/ops/__init__.py` and verify 100% pass rate on `pytest backend/tests/ops`.
```
