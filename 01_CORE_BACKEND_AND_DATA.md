# 01 — Core Backend, Data Layer, Ingestion & Event Correlation

> **Assigned Agent:** Hydrogen Agent 1 (Core Backend & Data Lead)  
> **Project:** Autonomous Incident War Room Agent (Hackathon Edition)  
> **Git Branch:** `feat/agent-1-core-backend`  
> **Status:** Authoritative Implementation Specification (Single Source of Truth)

---

## 1. Project Overview and Problem Context

Modern distributed systems generate floods of noisy alerts, metrics, structured logs, deployment notifications, and security signals during production outages. On-call engineers waste critical Mean Time To Resolution (MTTR) manually correlating alerts across services, searching logs, recalling past incidents, drafting remediation steps, and writing stakeholder updates.

The **Autonomous Incident War Room Agent** is a locally demonstrable, enterprise-grade modular monolith that automates incident triage, parallel multi-agent investigation, evidence-backed Root Cause Analysis (RCA), policy-validated remediation with mandatory Human-in-the-Loop (HITL) approval, controlled sandbox execution, recovery verification, stakeholder communication, and continuous incident learning via RAG.

**Core Lifecycle:**
`Ingestion → Normalization → Deduplication → Event Correlation → Parallel Specialized Agent Investigation → Evidence Aggregation → Ranked Root Cause Hypotheses → Remediation Proposal → Human Approval → Policy Validation → Controlled Execution → Recovery Verification → Incident Learning`

- **Rejection loop:** Human rejection of a proposed remediation triggers targeted reinvestigation incorporating engineer feedback.
- **Failed recovery loop:** Failed post-execution recovery verification returns the incident to investigation without ever bypassing future human approval requirements.
- **Cross-cutting:** Stakeholder communication and immutable audit logging operate continuously across the lifecycle.

---

## 2. Relevant Functional Requirements & Traceability Matrix

### Canonical Functional Requirements (FR-01 through FR-10)

| ID | Requirement Name | Summary | Primary Owner | Secondary / Integration |
| :--- | :--- | :--- | :--- | :--- |
| **FR-01** | Multi-Source Event Ingestion, Normalization, Deduplication & Raw Artifact Storage | Ingest alerts, metrics, logs, deployments, and security events; normalize into canonical schema; deduplicate via deterministic hash; persist raw artifacts on disk with SHA-256 checksums. | **Agent 1** | Agent 4 (UI trigger) |
| **FR-02** | Deterministic Event Correlation, Service Dependency Graph & Incident Lifecycle | Correlate normalized events into incidents using temporal proximity, service dependency topology, trace IDs, deployments, and error signatures; enforce incident state machine. | **Agent 1** | Agent 2, Agent 3, Agent 4 |
| **FR-03** | Parallel Multi-Agent Investigation Orchestration | Execute Monitoring, Log Analysis, Security, and Knowledge Retrieval agents in parallel via LangGraph with checkpointing, retries, and failure isolation. | **Agent 2** | Agent 1 (state/events) |
| **FR-04** | Evidence Aggregation, Contradiction Detection & Ranked RCA | Aggregate verified evidence, detect contradictions, prevent fabricated evidence, compute heuristic confidence scores, and rank root cause hypotheses. | **Agent 2** | Agent 1 (DB), Agent 4 (UI) |
| **FR-05** | Structured Remediation Proposal & Rollback Planning | Generate allowlisted, parameterized remediation proposals with risk levels, expected impact, and structured rollback plans linked to RCA hypotheses. | **Agent 3** | Agent 2 (RCA context) |
| **FR-06** | Human Approval Workflow, RBAC & Targeted Reinvestigation | Enforce JWT auth + RBAC (`approver`/`admin`), bind approvals to exact `(action_id, version, parameters_sha256)` with expiration, prevent bypass; route rejections to targeted reinvestigation. | **Agent 3** | Agent 2 (reinvestigation), Agent 4 (UI) |
| **FR-07** | Policy Validation, Sandbox Execution & Recovery Verification | Validate allowlist/policy rules before execution, enforce idempotency keys, execute actions against deterministic sandbox infrastructure, verify recovery metrics, loop back on failure. | **Agent 3** | Agent 1 (sandbox state/SSE) |
| **FR-08** | Stakeholder Communication & Immutable Audit Logging | Generate executive/engineering/customer updates throughout lifecycle; record hash-chained, append-only audit logs for every human, agent, and system action. | **Agent 3** | Agent 1, Agent 2, Agent 4 |
| **FR-09** | Postmortem Generation, Knowledge Articles & Incident Learning (RAG) | Generate postmortems and knowledge articles upon resolution, chunk & index into ChromaDB, and reuse them in future incidents to accelerate RCA. | **Agent 3** (creation/indexing) | **Agent 2** (ChromaDB retrieval) |
| **FR-10** | Real-Time Enterprise War Room UI, Observability & MTTR Evaluation | Enterprise React War Room with live SSE streaming, service dependency graph, evidence/RCA/approval workflows, Prometheus `/metrics`, synthetic scenarios, and reproducible MTTR evaluation harness. | **Agent 4** (UI) & **Agent 3** (Eval) | **Agent 1** (SSE, `/metrics`, scenarios) |

### Agent 1 Direct Requirements
Agent 1 directly owns **FR-01**, **FR-02**, the **shared database/migration foundation** for FR-01–FR-10, the **SSE real-time broadcast infrastructure**, **Prometheus observability (`/metrics`)**, the **application composition root**, **Docker Compose**, and the **synthetic incident scenario ingestion fixtures** (supporting FR-10).

---

## 3. Complete Architectural Context

```
┌────────────────────────────────────────────────────────────────────────────┐
│                   Frontend: React + TS + Tailwind (Agent 4)                │
│         Enterprise Incident War Room  |  REST Client  |  SSE Client        │
└───────────────────────────────┬──────────────────────┬─────────────────────┘
                                │ REST (/api/v1/*)     │ SSE (/api/v1/stream)
┌───────────────────────────────▼──────────────────────▼─────────────────────┐
│             Backend: FastAPI Modular Monolith (Composition Root: Agent 1)  │
│  ┌───────────────────────┐  ┌─────────────────────┐  ┌──────────────────┐  │
│  │ Core Backend & Data   │  │ AI Investigation    │  │ Remediation &    │  │
│  │ (Agent 1)             │  │ Engine (Agent 2)    │  │ Ops (Agent 3)    │  │
│  │ - Ingestion & Norm    │  │ - LangGraph Engine  │  │ - Auth / RBAC    │  │
│  │ - Dedup & Correlation │  │ - 4 Parallel Agents │  │ - Remediation Ag │  │
│  │ - Service Topology    │  │ - Evidence & RCA    │  │ - HITL Approval  │  │
│  │ - Raw Artifact Store  │  │ - ChromaDB RAG Read │  │ - Policy & Exec  │  │
│  │ - SQLAlchemy/Alembic  │  │ - LLM Abstraction   │  │ - Recovery Verif │  │
│  │ - SSE Broker & Metrics│  │ - Targeted Reinvest │  │ - Comms & Audit  │  │
│  │ - Synthetic Scenarios │  │                     │  │ - Postmortem/Eval│  │
│  └───────────┬───────────┘  └──────────┬──────────┘  └────────┬─────────┘  │
└──────────────┼─────────────────────────┼──────────────────────┼────────────┘
               │                         │                      │
    ┌──────────▼──────────┐   ┌──────────▼──────────┐   ┌───────▼───────────┐
    │   PostgreSQL 16     │   │      ChromaDB       │   │ Local Artifact FS │
    │ Authoritative State │   │ Semantic Knowledge  │   │ ./data/artifacts  │
    └─────────────────────┘   └─────────────────────┘   └───────────────────┘
```

### Deterministic Processing vs. LLM Reasoning Boundary
- **Strictly Deterministic (Agent 1 & Agent 3):** Event ingestion, schema normalization, SHA-256 deduplication, multi-signal incident correlation, state machine transitions, RBAC authorization, approval hash/version binding, policy allowlist validation, idempotent sandbox execution, recovery metric threshold checks, hash-chained audit logging, and MTTR calculation.
- **LLM-Assisted with Structured Outputs (Agent 2 & Agent 3):** Log/metric/security pattern synthesis, evidence-backed hypothesis reasoning, remediation parameter drafting (within strict allowlisted schemas), stakeholder update drafting, and postmortem summarization.

---

## 4. Exact Scope and Ownership Boundaries

Agent 1 is the **sole owner** of:
1. **FastAPI Application Foundation & Composition Root:** `backend/app/main.py`, `backend/app/core/config.py`, `backend/app/core/database.py`, `backend/app/core/logging.py`, `backend/app/core/metrics.py`, `backend/app/core/exceptions.py`, `backend/app/core/interfaces.py`, `backend/app/core/registry.py`.
2. **PostgreSQL ORM Models & Canonical Migrations:** All 19 tables in `backend/app/db/models.py`, Alembic configuration (`backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/versions/0001_initial_schema.py`), and seed script (`backend/app/db/seed.py`).
3. **Core Repositories:** `backend/app/repositories/base.py`, `incident_repo.py`, `event_repo.py`, `service_repo.py`, `artifact_repo.py`.
4. **Canonical Shared Pydantic Schemas:** `backend/app/schemas/common.py`, `incident.py`, `event.py`, `service.py`, `sse.py`.
5. **Ingestion, Normalization, Deduplication & Correlation Engine:** `backend/app/services/ingestion_service.py`, `normalization_service.py`, `correlation_service.py`, `artifact_service.py`, `service_topology_service.py`, `state_machine.py`.
6. **SSE Broker & Event Replay Infrastructure:** `backend/app/services/sse_broker.py` and `backend/app/api/routers/stream.py`.
7. **Core REST Routers:** `health.py`, `services.py`, `events.py`, `incidents.py`, `artifacts.py`, `scenarios.py`.
8. **Synthetic Incident Scenarios & Sandbox State Fixtures:** `backend/app/fixtures/scenarios.py`, `backend/app/fixtures/seed_topology.py`, `backend/app/fixtures/sandbox_state.py`.
9. **Infrastructure & Shared Config:** `docker-compose.yml`, `.env.example`, `backend/Dockerfile`, `backend/pyproject.toml`.

---

## 5. Responsibilities Explicitly Outside Agent 1's Scope

Agent 1 MUST NOT implement:
- LangGraph workflows, LLM providers, Monitoring/Log/Security/Knowledge/RCA agents, or ChromaDB retrieval (`Agent 2`).
- JWT token issuance/verification internals, Remediation Agent, Communication Agent, approval decision business logic, policy validator, sandbox executor, recovery verifier, audit hash-chain service, postmortem/knowledge indexing, or MTTR evaluation runner (`Agent 3`). *(Agent 1 only defines the Protocol interfaces in `core/interfaces.py` and wires Agent 3's concrete implementations at startup in `main.py` using optional/fallback registration so Agent 1 runs standalone before merge.)*
- React frontend code, Tailwind styles, or Vite config (`Agent 4`).

---

## 6. Canonical Shared Contracts and Schemas

> **IMPORTANT:** The contracts in Section 6 are canonical and reproduced identically across all four implementation artifacts. Do NOT modify table names, column names, enum values, URLs, or payload fields without cross-agent approval.

### 6.A Canonical PostgreSQL Schema (SQL DDL)

All timestamps use `TIMESTAMPTZ NOT NULL DEFAULT NOW()` in UTC. All primary keys use `UUID` (`gen_random_uuid()`).

```sql
-- Enable pgcrypto for gen_random_uuid()
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ==================== ENUMS ====================
CREATE TYPE user_role AS ENUM ('viewer', 'responder', 'approver', 'admin');
CREATE TYPE service_tier AS ENUM ('tier0', 'tier1', 'tier2', 'tier3');
CREATE TYPE dependency_type AS ENUM ('sync_http', 'async_queue', 'database', 'cache', 'auth', 'external');
CREATE TYPE severity_level AS ENUM ('sev1', 'sev2', 'sev3', 'sev4');

CREATE TYPE incident_status AS ENUM (
    'detected',
    'correlating',
    'investigating',
    'rca_ready',
    'remediation_proposed',
    'pending_approval',
    'approved',
    'executing',
    'verifying_recovery',
    'resolved',
    'closed'
);

CREATE TYPE event_source_type AS ENUM ('alert', 'metric', 'log', 'deployment', 'security', 'trace');
CREATE TYPE artifact_type AS ENUM ('raw_log', 'metric_snapshot', 'alert_payload', 'execution_output', 'postmortem_md', 'security_trace');

CREATE TYPE investigation_status AS ENUM ('queued', 'running', 'completed', 'failed', 'cancelled');
CREATE TYPE investigation_trigger AS ENUM ('initial', 'rejection_feedback', 'failed_recovery', 'manual');

CREATE TYPE agent_name_type AS ENUM (
    'monitoring_agent',
    'log_analysis_agent',
    'security_agent',
    'knowledge_retrieval_agent',
    'root_cause_agent',
    'remediation_agent',
    'communication_agent'
);
CREATE TYPE agent_run_status AS ENUM ('pending', 'running', 'completed', 'failed', 'skipped');

CREATE TYPE evidence_source_type AS ENUM ('metric', 'log', 'alert', 'deployment', 'security', 'knowledge_article', 'topology');
CREATE TYPE hypothesis_status AS ENUM ('proposed', 'accepted', 'rejected', 'superseded');

CREATE TYPE remediation_action_type AS ENUM (
    'rollback_deployment',
    'restart_service',
    'scale_replicas',
    'adjust_db_pool',
    'flush_cache',
    'enable_rate_limit',
    'block_ip_range',
    'toggle_feature_flag'
);
CREATE TYPE risk_level AS ENUM ('low', 'medium', 'high', 'critical');
CREATE TYPE policy_status AS ENUM ('pending', 'passed', 'failed');
CREATE TYPE remediation_status AS ENUM (
    'proposed',
    'pending_approval',
    'approved',
    'rejected',
    'expired',
    'executing',
    'executed',
    'failed',
    'rolled_back'
);

CREATE TYPE approval_decision AS ENUM ('approved', 'rejected');
CREATE TYPE execution_status AS ENUM ('queued', 'running', 'succeeded', 'failed', 'rolled_back');
CREATE TYPE verification_status AS ENUM ('pending', 'passed', 'failed', 'inconclusive');

CREATE TYPE comm_audience AS ENUM ('executive', 'engineering', 'customer_status');
CREATE TYPE comm_channel AS ENUM ('war_room', 'status_page', 'slack_sim', 'email_sim');
CREATE TYPE audit_actor_type AS ENUM ('user', 'agent', 'system');
CREATE TYPE evaluation_mode AS ENUM ('agent_assisted', 'manual_baseline');

-- ==================== TABLES ====================

-- 1. Users
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) NOT NULL UNIQUE,
    full_name VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role user_role NOT NULL DEFAULT 'viewer',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Services
CREATE TABLE services (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(120) NOT NULL UNIQUE,
    display_name VARCHAR(200) NOT NULL,
    tier service_tier NOT NULL DEFAULT 'tier1',
    owner_team VARCHAR(120) NOT NULL,
    repository_url VARCHAR(500),
    current_version VARCHAR(64) NOT NULL DEFAULT '1.0.0',
    replicas INTEGER NOT NULL DEFAULT 2 CHECK (replicas >= 0),
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Service Dependencies (directed: source depends on target)
CREATE TABLE service_dependencies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_service_id UUID NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    target_service_id UUID NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    dependency_type dependency_type NOT NULL DEFAULT 'sync_http',
    is_critical BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_service_dep UNIQUE (source_service_id, target_service_id, dependency_type),
    CONSTRAINT ck_no_self_dep CHECK (source_service_id <> target_service_id)
);
CREATE INDEX idx_service_deps_source ON service_dependencies(source_service_id);
CREATE INDEX idx_service_deps_target ON service_dependencies(target_service_id);

-- 4. Raw Artifacts
CREATE TABLE raw_artifacts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    artifact_type artifact_type NOT NULL,
    content_type VARCHAR(120) NOT NULL DEFAULT 'application/json',
    storage_path VARCHAR(500) NOT NULL UNIQUE,
    sha256_checksum CHAR(64) NOT NULL,
    byte_size BIGINT NOT NULL CHECK (byte_size >= 0),
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_raw_artifacts_sha256 ON raw_artifacts(sha256_checksum);

-- 5. Incidents
CREATE TABLE incidents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_key VARCHAR(32) NOT NULL UNIQUE, -- e.g. INC-2026-0001
    title VARCHAR(300) NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    status incident_status NOT NULL DEFAULT 'detected',
    severity severity_level NOT NULL DEFAULT 'sev2',
    primary_service_id UUID REFERENCES services(id) ON DELETE SET NULL,
    correlation_key VARCHAR(255) NOT NULL,
    scenario_id VARCHAR(64),
    version INTEGER NOT NULL DEFAULT 1, -- optimistic locking
    detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ,
    mttr_seconds INTEGER CHECK (mttr_seconds IS NULL OR mttr_seconds >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_incidents_status ON incidents(status);
CREATE INDEX idx_incidents_severity ON incidents(severity);
CREATE INDEX idx_incidents_correlation_key ON incidents(correlation_key);
CREATE INDEX idx_incidents_detected_at ON incidents(detected_at DESC);

-- 6. Normalized Events
CREATE TABLE normalized_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_type event_source_type NOT NULL,
    source_system VARCHAR(100) NOT NULL, -- e.g. prometheus, loki, github_actions, waf
    event_type VARCHAR(120) NOT NULL,
    service_id UUID REFERENCES services(id) ON DELETE SET NULL,
    service_name VARCHAR(120) NOT NULL,
    severity severity_level NOT NULL DEFAULT 'sev3',
    occurred_at TIMESTAMPTZ NOT NULL,
    trace_id VARCHAR(128),
    deployment_id VARCHAR(128),
    error_signature VARCHAR(255),
    message TEXT NOT NULL,
    dedup_hash CHAR(64) NOT NULL UNIQUE, -- Idempotency & deduplication key
    payload_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    raw_artifact_id UUID REFERENCES raw_artifacts(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_norm_events_service_time ON normalized_events(service_id, occurred_at DESC);
CREATE INDEX idx_norm_events_trace ON normalized_events(trace_id) WHERE trace_id IS NOT NULL;
CREATE INDEX idx_norm_events_deploy ON normalized_events(deployment_id) WHERE deployment_id IS NOT NULL;
CREATE INDEX idx_norm_events_err_sig ON normalized_events(error_signature) WHERE error_signature IS NOT NULL;

-- 7. Incident-Event Associations
CREATE TABLE incident_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    event_id UUID NOT NULL REFERENCES normalized_events(id) ON DELETE CASCADE,
    correlation_reason VARCHAR(120) NOT NULL, -- e.g. trace_id_match, dependency_hop_1, deploy_window
    correlation_score NUMERIC(4,3) NOT NULL CHECK (correlation_score >= 0 AND correlation_score <= 1),
    linked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_incident_event UNIQUE (incident_id, event_id)
);
CREATE INDEX idx_incident_events_incident ON incident_events(incident_id);

-- 8. Investigation Runs
CREATE TABLE investigation_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    run_number INTEGER NOT NULL CHECK (run_number >= 1),
    status investigation_status NOT NULL DEFAULT 'queued',
    trigger_reason investigation_trigger NOT NULL DEFAULT 'initial',
    feedback_text TEXT,
    target_agents_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    langgraph_thread_id VARCHAR(128) NOT NULL,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_investigation_run_num UNIQUE (incident_id, run_number)
);
CREATE INDEX idx_inv_runs_incident ON investigation_runs(incident_id);

-- 9. Agent Findings
CREATE TABLE agent_findings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    investigation_run_id UUID NOT NULL REFERENCES investigation_runs(id) ON DELETE CASCADE,
    agent_name agent_name_type NOT NULL,
    status agent_run_status NOT NULL DEFAULT 'pending',
    summary TEXT NOT NULL DEFAULT '',
    confidence NUMERIC(4,3) NOT NULL DEFAULT 0.000 CHECK (confidence >= 0 AND confidence <= 1),
    findings_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    relevant_services_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    limitations_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    follow_up_checks_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    latency_ms INTEGER CHECK (latency_ms IS NULL OR latency_ms >= 0),
    token_usage_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_run_agent UNIQUE (investigation_run_id, agent_name)
);

-- 10. Evidence
CREATE TABLE evidence (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    investigation_run_id UUID NOT NULL REFERENCES investigation_runs(id) ON DELETE CASCADE,
    discovered_by_agent agent_name_type NOT NULL,
    source_type evidence_source_type NOT NULL,
    source_ref_id VARCHAR(255) NOT NULL, -- normalized_event.id, knowledge_article.id, etc.
    raw_artifact_id UUID REFERENCES raw_artifacts(id) ON DELETE SET NULL,
    title VARCHAR(300) NOT NULL,
    excerpt TEXT NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    relevance_score NUMERIC(4,3) NOT NULL DEFAULT 0.500 CHECK (relevance_score >= 0 AND relevance_score <= 1),
    is_contradictory BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_evidence_incident ON evidence(incident_id);
CREATE INDEX idx_evidence_run ON evidence(investigation_run_id);

-- 11. Root Cause Hypotheses
CREATE TABLE root_cause_hypotheses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    investigation_run_id UUID NOT NULL REFERENCES investigation_runs(id) ON DELETE CASCADE,
    rank INTEGER NOT NULL CHECK (rank >= 1),
    title VARCHAR(300) NOT NULL,
    description TEXT NOT NULL,
    confidence NUMERIC(4,3) NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    confidence_basis TEXT NOT NULL, -- explicitly notes heuristic scoring & breakdown
    supporting_evidence_ids_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    contradicting_evidence_ids_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    affected_service_ids_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    status hypothesis_status NOT NULL DEFAULT 'proposed',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_run_hypothesis_rank UNIQUE (investigation_run_id, rank)
);
CREATE INDEX idx_hypotheses_incident ON root_cause_hypotheses(incident_id);

-- 12. Remediation Actions
CREATE TABLE remediation_actions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    investigation_run_id UUID NOT NULL REFERENCES investigation_runs(id) ON DELETE CASCADE,
    hypothesis_id UUID NOT NULL REFERENCES root_cause_hypotheses(id) ON DELETE RESTRICT,
    action_type remediation_action_type NOT NULL,
    target_service_id UUID NOT NULL REFERENCES services(id) ON DELETE RESTRICT,
    title VARCHAR(300) NOT NULL,
    description TEXT NOT NULL,
    parameters_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    parameters_sha256 CHAR(64) NOT NULL, -- Canonical JSON SHA-256 for approval binding
    version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
    risk_level risk_level NOT NULL DEFAULT 'medium',
    rollback_plan_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    expected_impact TEXT NOT NULL,
    policy_validation_status policy_status NOT NULL DEFAULT 'pending',
    policy_violations_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    status remediation_status NOT NULL DEFAULT 'proposed',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_remediations_incident ON remediation_actions(incident_id);
CREATE INDEX idx_remediations_status ON remediation_actions(status);

-- 13. Human Approvals
CREATE TABLE human_approvals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    remediation_action_id UUID NOT NULL REFERENCES remediation_actions(id) ON DELETE CASCADE,
    action_version INTEGER NOT NULL,
    action_parameters_sha256 CHAR(64) NOT NULL,
    decision approval_decision NOT NULL,
    decided_by_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    rationale TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    decided_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_approvals_remediation ON human_approvals(remediation_action_id);

-- 14. Execution Runs
CREATE TABLE execution_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    remediation_action_id UUID NOT NULL REFERENCES remediation_actions(id) ON DELETE RESTRICT,
    approval_id UUID NOT NULL REFERENCES human_approvals(id) ON DELETE RESTRICT,
    idempotency_key VARCHAR(128) NOT NULL UNIQUE,
    status execution_status NOT NULL DEFAULT 'queued',
    sandbox_target VARCHAR(200) NOT NULL,
    command_summary TEXT NOT NULL,
    stdout_artifact_id UUID REFERENCES raw_artifacts(id) ON DELETE SET NULL,
    result_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_executions_incident ON execution_runs(incident_id);

-- 15. Recovery Verifications
CREATE TABLE recovery_verifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    execution_run_id UUID NOT NULL REFERENCES execution_runs(id) ON DELETE CASCADE,
    status verification_status NOT NULL DEFAULT 'pending',
    checks_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    metrics_snapshot_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    summary TEXT NOT NULL DEFAULT '',
    verified_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_verifications_incident ON recovery_verifications(incident_id);

-- 16. Stakeholder Updates
CREATE TABLE stakeholder_updates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    audience comm_audience NOT NULL,
    channel comm_channel NOT NULL DEFAULT 'war_room',
    title VARCHAR(300) NOT NULL,
    body_markdown TEXT NOT NULL,
    incident_status_at_time incident_status NOT NULL,
    generated_by VARCHAR(100) NOT NULL DEFAULT 'communication_agent',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_comms_incident ON stakeholder_updates(incident_id, created_at DESC);

-- 17. Knowledge Articles
CREATE TABLE knowledge_articles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id UUID REFERENCES incidents(id) ON DELETE SET NULL,
    title VARCHAR(300) NOT NULL,
    summary TEXT NOT NULL,
    root_cause_summary TEXT NOT NULL,
    resolution_summary TEXT NOT NULL,
    prevention_actions_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    affected_services_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    tags_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    chroma_doc_ids_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    raw_artifact_id UUID REFERENCES raw_artifacts(id) ON DELETE SET NULL,
    is_indexed BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_knowledge_incident ON knowledge_articles(incident_id);

-- 18. Audit Logs (Append-Only, Hash-Chained)
CREATE TABLE audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id UUID REFERENCES incidents(id) ON DELETE SET NULL,
    actor_type audit_actor_type NOT NULL,
    actor_id VARCHAR(128) NOT NULL,
    action VARCHAR(120) NOT NULL,
    resource_type VARCHAR(80) NOT NULL,
    resource_id VARCHAR(128) NOT NULL,
    details_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address VARCHAR(64),
    prev_hash CHAR(64) NOT NULL,
    entry_hash CHAR(64) NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_audit_incident_time ON audit_logs(incident_id, created_at DESC);
CREATE INDEX idx_audit_created_at ON audit_logs(created_at DESC);

-- 19. Evaluation Runs
CREATE TABLE evaluation_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scenario_id VARCHAR(64) NOT NULL,
    mode evaluation_mode NOT NULL,
    incident_id UUID REFERENCES incidents(id) ON DELETE SET NULL,
    ground_truth_rca TEXT NOT NULL,
    predicted_rca TEXT NOT NULL,
    rca_match_score NUMERIC(4,3) NOT NULL CHECK (rca_match_score >= 0 AND rca_match_score <= 1),
    precision_at_1 BOOLEAN NOT NULL DEFAULT FALSE,
    detection_to_rca_seconds INTEGER NOT NULL CHECK (detection_to_rca_seconds >= 0),
    total_mttr_seconds INTEGER NOT NULL CHECK (total_mttr_seconds >= 0),
    approval_wait_seconds INTEGER NOT NULL DEFAULT 0 CHECK (approval_wait_seconds >= 0),
    recovery_success BOOLEAN NOT NULL DEFAULT FALSE,
    details_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_eval_scenario ON evaluation_runs(scenario_id, mode);
```

### 6.B PlantUML Entity-Relationship Diagram

```plantuml
@startuml
hide circle
skinparam linetype ortho

entity "users" as users {
  * id : UUID <<PK>>
  --
  email : VARCHAR(255) <<UQ>>
  role : user_role
}

entity "services" as services {
  * id : UUID <<PK>>
  --
  name : VARCHAR(120) <<UQ>>
  tier : service_tier
  current_version : VARCHAR(64)
}

entity "service_dependencies" as svc_deps {
  * id : UUID <<PK>>
  --
  * source_service_id : UUID <<FK>>
  * target_service_id : UUID <<FK>>
  dependency_type : dependency_type
}

entity "raw_artifacts" as artifacts {
  * id : UUID <<PK>>
  --
  storage_path : VARCHAR(500) <<UQ>>
  sha256_checksum : CHAR(64)
}

entity "incidents" as incidents {
  * id : UUID <<PK>>
  --
  incident_key : VARCHAR(32) <<UQ>>
  status : incident_status
  severity : severity_level
  primary_service_id : UUID <<FK>>
  version : INTEGER
}

entity "normalized_events" as events {
  * id : UUID <<PK>>
  --
  service_id : UUID <<FK>>
  raw_artifact_id : UUID <<FK>>
  dedup_hash : CHAR(64) <<UQ>>
  trace_id : VARCHAR(128)
}

entity "incident_events" as inc_events {
  * id : UUID <<PK>>
  --
  * incident_id : UUID <<FK>>
  * event_id : UUID <<FK>>
  correlation_score : NUMERIC
}

entity "investigation_runs" as inv_runs {
  * id : UUID <<PK>>
  --
  * incident_id : UUID <<FK>>
  run_number : INTEGER
  status : investigation_status
  trigger_reason : investigation_trigger
}

entity "agent_findings" as findings {
  * id : UUID <<PK>>
  --
  * investigation_run_id : UUID <<FK>>
  agent_name : agent_name_type
  confidence : NUMERIC
}

entity "evidence" as evidence {
  * id : UUID <<PK>>
  --
  * incident_id : UUID <<FK>>
  * investigation_run_id : UUID <<FK>>
  raw_artifact_id : UUID <<FK>>
  is_contradictory : BOOLEAN
}

entity "root_cause_hypotheses" as rca {
  * id : UUID <<PK>>
  --
  * incident_id : UUID <<FK>>
  * investigation_run_id : UUID <<FK>>
  rank : INTEGER
  confidence : NUMERIC
}

entity "remediation_actions" as rem {
  * id : UUID <<PK>>
  --
  * incident_id : UUID <<FK>>
  * hypothesis_id : UUID <<FK>>
  * target_service_id : UUID <<FK>>
  parameters_sha256 : CHAR(64)
  version : INTEGER
  status : remediation_status
}

entity "human_approvals" as appr {
  * id : UUID <<PK>>
  --
  * remediation_action_id : UUID <<FK>>
  * decided_by_user_id : UUID <<FK>>
  action_version : INTEGER
  action_parameters_sha256 : CHAR(64)
  decision : approval_decision
}

entity "execution_runs" as execs {
  * id : UUID <<PK>>
  --
  * remediation_action_id : UUID <<FK>>
  * approval_id : UUID <<FK>>
  idempotency_key : VARCHAR(128) <<UQ>>
  status : execution_status
}

entity "recovery_verifications" as verif {
  * id : UUID <<PK>>
  --
  * execution_run_id : UUID <<FK>>
  status : verification_status
}

entity "stakeholder_updates" as comms {
  * id : UUID <<PK>>
  --
  * incident_id : UUID <<FK>>
  audience : comm_audience
}

entity "knowledge_articles" as ka {
  * id : UUID <<PK>>
  --
  incident_id : UUID <<FK>>
  is_indexed : BOOLEAN
}

entity "audit_logs" as audit {
  * id : UUID <<PK>>
  --
  incident_id : UUID <<FK>>
  prev_hash : CHAR(64)
  entry_hash : CHAR(64) <<UQ>>
}

entity "evaluation_runs" as evals {
  * id : UUID <<PK>>
  --
  incident_id : UUID <<FK>>
  scenario_id : VARCHAR(64)
  mode : evaluation_mode
}

services ||--o{ svc_deps : source
services ||--o{ svc_deps : target
services ||--o{ incidents : primary
services ||--o{ events : emits
artifacts ||--o{ events : raw
incidents ||--o{ inc_events
events ||--o{ inc_events
incidents ||--o{ inv_runs
inv_runs ||--o{ findings
inv_runs ||--o{ evidence
inv_runs ||--o{ rca
incidents ||--o{ rem
rca ||--o{ rem
rem ||--o{ appr
users ||--o{ appr : decides
rem ||--o{ execs
appr ||--o{ execs : authorizes
execs ||--o{ verif
incidents ||--o{ comms
incidents ||--o{ ka
incidents ||--o{ audit
incidents ||--o{ evals
@enduml
```

### 6.C Canonical REST API Contract (Full Surface & Agent 1 Endpoints)

**Common Error Response Envelope (all non-2xx responses):**
```json
{
  "error": {
    "code": "INVALID_STATE_TRANSITION",
    "message": "Cannot transition incident from pending_approval to executing without an active approved record.",
    "details": {"current_status": "pending_approval", "requested_status": "executing"},
    "request_id": "req_01JXYZ..."
  }
}
```

**Common Pagination Envelope:**
```json
{
  "items": [],
  "total": 42,
  "limit": 20,
  "offset": 0
}
```

| Method | Exact URL | Auth / Role | Owner | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Agent 1 | Liveness + PostgreSQL/ChromaDB readiness |
| `GET` | `/metrics` | Public | Agent 1 | Prometheus scrape endpoint |
| `POST` | `/api/v1/auth/login` | Public | Agent 3 | Issue JWT access token |
| `GET` | `/api/v1/auth/me` | Any Auth | Agent 3 | Current user profile & role |
| `GET` | `/api/v1/services` | `viewer+` | Agent 1 | List services |
| `GET` | `/api/v1/services/graph` | `viewer+` | Agent 1 | Full service dependency graph (nodes + edges) |
| `POST` | `/api/v1/services` | `admin` | Agent 1 | Register service |
| `POST` | `/api/v1/services/dependencies` | `admin` | Agent 1 | Register dependency edge |
| `POST` | `/api/v1/events/ingest` | `responder+` or API Key | Agent 1 | Ingest single raw event, normalize, dedup, correlate |
| `POST` | `/api/v1/events/ingest/batch` | `responder+` or API Key | Agent 1 | Ingest batch of raw events |
| `GET` | `/api/v1/scenarios` | `viewer+` | Agent 1 | List synthetic incident scenarios |
| `POST` | `/api/v1/scenarios/{scenario_id}/trigger` | `responder+` | Agent 1 | Replay synthetic scenario events + optionally auto-start investigation |
| `GET` | `/api/v1/incidents` | `viewer+` | Agent 1 | List incidents (`status`, `severity`, `service_id`, `search`, `limit`, `offset`) |
| `GET` | `/api/v1/incidents/{incident_id}` | `viewer+` | Agent 1 | Get incident detail with summary counts |
| `PATCH` | `/api/v1/incidents/{incident_id}` | `responder+` | Agent 1 | Update severity/title or close resolved incident |
| `GET` | `/api/v1/incidents/{incident_id}/events` | `viewer+` | Agent 1 | Correlated normalized events timeline |
| `GET` | `/api/v1/artifacts/{artifact_id}` | `viewer+` | Agent 1 | Fetch raw artifact metadata or `?download=true` raw content |
| `GET` | `/api/v1/stream/incidents` | `viewer+` (`?token=` or Bearer) | Agent 1 | SSE stream (global or `?incident_id=<uuid>`, supports `Last-Event-ID`) |
| `POST` | `/api/v1/incidents/{incident_id}/investigations` | `responder+` | Agent 2 | Trigger new investigation or targeted reinvestigation |
| `GET` | `/api/v1/incidents/{incident_id}/investigations` | `viewer+` | Agent 2 | List investigation runs for incident |
| `GET` | `/api/v1/investigations/{run_id}` | `viewer+` | Agent 2 | Full investigation run detail + agent findings |
| `GET` | `/api/v1/incidents/{incident_id}/evidence` | `viewer+` | Agent 2 | List evidence (`source_type`, `is_contradictory`, `run_id`) |
| `GET` | `/api/v1/incidents/{incident_id}/hypotheses` | `viewer+` | Agent 2 | Ranked root cause hypotheses |
| `POST` | `/api/v1/incidents/{incident_id}/remediations/propose` | `responder+` | Agent 3 | Generate remediation proposals for top RCA hypothesis |
| `GET` | `/api/v1/incidents/{incident_id}/remediations` | `viewer+` | Agent 3 | List remediation actions & approvals |
| `POST` | `/api/v1/remediations/{action_id}/approve` | `approver` or `admin` | Agent 3 | Approve remediation bound to exact `(version, parameters_sha256)` |
| `POST` | `/api/v1/remediations/{action_id}/reject` | `approver` or `admin` | Agent 3 | Reject remediation with feedback -> triggers targeted reinvestigation |
| `POST` | `/api/v1/remediations/{action_id}/execute` | `approver` or `admin` | Agent 3 | Policy-validate & execute approved action with `Idempotency-Key` |
| `GET` | `/api/v1/incidents/{incident_id}/executions` | `viewer+` | Agent 3 | Execution runs & sandbox output |
| `GET` | `/api/v1/incidents/{incident_id}/verifications` | `viewer+` | Agent 3 | Recovery verification results |
| `GET` | `/api/v1/incidents/{incident_id}/communications` | `viewer+` | Agent 3 | List stakeholder updates |
| `POST` | `/api/v1/incidents/{incident_id}/communications/generate` | `responder+` | Agent 3 | Generate update for `executive`/`engineering`/`customer_status` |
| `GET` | `/api/v1/knowledge` | `viewer+` | Agent 3 | List historical knowledge articles |
| `GET` | `/api/v1/knowledge/search` | `viewer+` | Agent 3 | Semantic search via ChromaDB (`?q=...&service=...&top_k=5`) |
| `GET` | `/api/v1/knowledge/{article_id}` | `viewer+` | Agent 3 | Get knowledge article detail |
| `POST` | `/api/v1/incidents/{incident_id}/postmortem` | `responder+` | Agent 3 | Generate postmortem, create knowledge article & index in ChromaDB |
| `GET` | `/api/v1/audit` | `viewer+` | Agent 3 | Global audit log (`actor_type`, `action`, `limit`, `offset`) |
| `GET` | `/api/v1/incidents/{incident_id}/audit` | `viewer+` | Agent 3 | Incident-scoped audit timeline |
| `GET` | `/api/v1/evaluations` | `viewer+` | Agent 3 | List evaluation runs |
| `POST` | `/api/v1/evaluations/run` | `responder+` | Agent 3 | Run reproducible scenario evaluation (`agent_assisted` / `manual_baseline`) |
| `GET` | `/api/v1/evaluations/summary` | `viewer+` | Agent 3 | Aggregated MTTR & RCA accuracy comparison metrics |

#### Example Payloads for Agent 1 Endpoints

**`POST /api/v1/events/ingest` (201 Created / 200 OK if deduplicated):**
```json
// Request
{
  "source_type": "alert",
  "source_system": "prometheus",
  "event_type": "db_pool_exhausted",
  "service_name": "checkout-service",
  "severity": "sev1",
  "occurred_at": "2026-12-09T10:02:15Z",
  "trace_id": "tr-9f8e7d6c5b",
  "deployment_id": "dep-checkout-v2.14.0",
  "error_signature": "SQLAlchemyTimeoutError:QueuePoolLimitReached",
  "message": "Connection pool exhausted: 50/50 active connections, 142 waiting",
  "payload": {"active_connections": 50, "max_connections": 50, "wait_queue": 142}
}

// Response (201 Created)
{
  "event_id": "a7f2c1b0-4d3e-4a1b-9c2d-111111111111",
  "deduplicated": false,
  "incident_id": "b8e3d2c1-5e4f-4b2c-8d3e-222222222222",
  "incident_key": "INC-2026-0001",
  "incident_created": true,
  "correlation_reason": "new_incident_seed",
  "correlation_score": 1.0,
  "raw_artifact_id": "c9f4e3d2-6f50-4c3d-9e4f-333333333333"
}
```

### 6.D Canonical SSE Event Contract

Every SSE frame follows:
```
id: <event_id>
event: <event_type>
data: <JSON SSEEventEnvelope>

```

**Canonical `SSEEventEnvelope`:**
```json
{
  "event_id": "b8e3d2c1-5e4f-4b2c-8d3e-222222222222:14",
  "event_type": "agent.completed",
  "incident_id": "b8e3d2c1-5e4f-4b2c-8d3e-222222222222",
  "sequence_no": 14,
  "timestamp": "2026-12-09T10:02:41.215Z",
  "actor": "log_analysis_agent",
  "payload": {
    "investigation_run_id": "d1a2b3c4-...",
    "agent_name": "log_analysis_agent",
    "status": "completed",
    "confidence": 0.86,
    "evidence_count": 4,
    "latency_ms": 1420
  }
}
```

**Canonical Event Types (16):**
1. `incident.created` — `{incident_key, title, severity, primary_service, status}`
2. `incident.updated` — `{incident_key, previous_status, status, severity, version}`
3. `investigation.started` — `{investigation_run_id, run_number, trigger_reason, target_agents}`
4. `agent.started` — `{investigation_run_id, agent_name}`
5. `agent.completed` — `{investigation_run_id, agent_name, status, confidence, evidence_count, latency_ms}`
6. `agent.failed` — `{investigation_run_id, agent_name, error_message, retry_count}`
7. `evidence.discovered` — `{investigation_run_id, evidence_id, source_type, title, relevance_score, is_contradictory}`
8. `rca.generated` — `{investigation_run_id, hypothesis_count, top_hypothesis_id, top_title, top_confidence}`
9. `remediation.proposed` — `{remediation_action_id, action_type, target_service, risk_level, version, parameters_sha256}`
10. `approval.requested` — `{remediation_action_id, version, parameters_sha256, risk_level}`
11. `approval.decided` — `{remediation_action_id, approval_id, decision, decided_by, rationale}`
12. `execution.started` — `{execution_run_id, remediation_action_id, sandbox_target, command_summary}`
13. `execution.completed` — `{execution_run_id, remediation_action_id, status, error_message}`
14. `recovery.verified` — `{verification_id, execution_run_id, status, summary}`
15. `communication.generated` — `{update_id, audience, channel, title}`
16. `incident.resolved` — `{incident_key, resolved_at, mttr_seconds, knowledge_article_id}`

**Ordering, Replay & Deduplication Rules:**
- `sequence_no` is monotonically increasing per `incident_id` (and globally tracked in an in-memory ring buffer of 2,000 events per incident + global buffer).
- `event_id` format is `{incident_id}:{sequence_no}`.
- Reconnecting clients send `Last-Event-ID: <event_id>`. The SSE broker replays all buffered events with `sequence_no > last_seq` before streaming live events.
- Heartbeat comment `: ping\n\n` every 15 seconds keeps proxies/browsers alive.
- Clients MUST deduplicate by `event_id` using a bounded `Set`.

### 6.E Canonical Incident State Machine

```plantuml
@startuml
[*] --> detected : Event ingested (no active match)
detected --> correlating : Correlation engine links signals
correlating --> investigating : Investigation run started
investigating --> rca_ready : RCA hypotheses ranked
investigating --> investigating : Targeted reinvestigation (manual/retry)
rca_ready --> remediation_proposed : Remediation Agent proposes actions
remediation_proposed --> pending_approval : Policy pre-check passes & submitted
pending_approval --> approved : Human approver approves (hash+version bound)
pending_approval --> investigating : Human rejects w/ feedback (targeted reinvestigation)
approved --> executing : Policy re-validation + idempotent execution starts
executing --> verifying_recovery : Sandbox execution succeeds
executing --> investigating : Sandbox execution fails (requires new plan & approval)
verifying_recovery --> resolved : Recovery checks pass
verifying_recovery --> investigating : Recovery checks fail (NO approval bypass)
resolved --> closed : Postmortem & knowledge article indexed
closed --> [*]
@enduml
```

**Explicitly Forbidden Transitions (MUST raise `409 Conflict / INVALID_STATE_TRANSITION`):**
- `pending_approval -> executing` (approval bypass forbidden)
- `rca_ready -> executing` (proposal & approval bypass forbidden)
- `remediation_proposed -> executing` (approval bypass forbidden)
- `verifying_recovery -> executing` (failed recovery MUST go through `investigating -> ... -> approved`)
- `closed -> *` (closed incidents are terminal)

### 6.F Canonical Shared Configuration

**Owner:** Agent 1 owns `.env.example`, `docker-compose.yml`, `backend/pyproject.toml`, `backend/app/core/config.py`.

| Variable | Default (Local Dev) | Description |
| :--- | :--- | :--- |
| `APP_ENV` | `development` | `development`, `test`, `production` |
| `BACKEND_PORT` | `8000` | FastAPI listen port |
| `FRONTEND_PORT` | `5173` | Vite dev server port |
| `DATABASE_URL` | `postgresql+asyncpg://warroom:warroom@postgres:5432/warroom` | Async SQLAlchemy URL |
| `DATABASE_URL_SYNC` | `postgresql+psycopg://warroom:warroom@postgres:5432/warroom` | Sync URL for Alembic |
| `CHROMA_HOST` | `chromadb` | ChromaDB hostname |
| `CHROMA_PORT` | `8001` | ChromaDB HTTP port |
| `ARTIFACT_STORAGE_DIR` | `/app/data/artifacts` | Local disk path for raw artifacts |
| `LLM_PROVIDER` | `mock` | `openai`, `anthropic`, `gemini`, `mock` |
| `LLM_MODEL` | `gemini-2.5-flash` | Default model identifier |
| `LLM_API_KEY` | `""` | Provider API key (empty allowed when `LLM_PROVIDER=mock`) |
| `EMBEDDING_PROVIDER` | `sentence_transformers` | `sentence_transformers` or `mock` |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Local 384-dim Sentence Transformers model |
| `JWT_SECRET_KEY` | `dev-change-me-32-bytes-minimum-secret` | HS256 signing secret |
| `JWT_EXPIRE_MINUTES` | `480` | Access token TTL |
| `APPROVAL_TTL_MINUTES` | `30` | Approval expiration window |
| `INGESTION_API_KEY` | `dev-ingest-key` | Optional machine-to-machine ingestion key |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed frontend origins |
| `LOG_LEVEL` | `INFO` | Structured JSON logging level |

**Pinned Core Backend Dependencies (`backend/pyproject.toml`):**
- Python `>=3.11,<3.13`
- `fastapi==0.115.6`, `uvicorn[standard]==0.32.1`, `pydantic==2.10.3`, `pydantic-settings==2.6.1`
- `sqlalchemy[asyncio]==2.0.36`, `asyncpg==0.30.0`, `psycopg[binary]==3.2.3`, `alembic==1.14.0`
- `langgraph==0.2.60`, `langchain-core==0.3.28`, `chromadb==0.5.23`, `sentence-transformers==3.3.1`
- `httpx==0.28.1`, `prometheus-client==0.21.1`, `PyJWT==2.10.1`, `passlib[bcrypt]==1.7.4`, `python-multipart==0.0.20`
- Dev/Test: `pytest==8.3.4`, `pytest-asyncio==0.24.0`, `ruff==0.8.4`

**Docker Compose Services (`docker-compose.yml`):**
- `postgres` (`postgres:16-alpine`, port `5432:5432`, healthcheck `pg_isready`)
- `chromadb` (`chromadb/chroma:0.5.23`, port `8001:8000`)
- `backend` (builds `./backend`, port `8000:8000`, mounts `./data/artifacts:/app/data/artifacts`, depends on `postgres` healthy & `chromadb`)
- `frontend` (builds `./frontend`, port `5173:5173`, depends on `backend`)

---

## 7. Directory Structure, File Ownership Matrix & Dependency Matrix

### Canonical File Ownership Matrix (Zero Overlap Across All 4 Agents)

| Path / Glob | Owner | Notes |
| :--- | :--- | :--- |
| `docker-compose.yml`, `.env.example`, `README.md` | **Agent 1** | Shared infra & root docs |
| `backend/Dockerfile`, `backend/pyproject.toml`, `backend/alembic.ini` | **Agent 1** | Backend packaging & Alembic |
| `backend/alembic/**` | **Agent 1** | All canonical DB migrations |
| `backend/app/main.py` | **Agent 1** | Composition root & router wiring |
| `backend/app/core/**` (`config.py`, `database.py`, `interfaces.py`, `registry.py`, `logging.py`, `metrics.py`, `exceptions.py`) | **Agent 1** | Core infra & cross-agent Protocols |
| `backend/app/db/**` (`models.py`, `seed.py`) | **Agent 1** | Canonical SQLAlchemy ORM & seed |
| `backend/app/repositories/base.py`, `incident_repo.py`, `event_repo.py`, `service_repo.py`, `artifact_repo.py` | **Agent 1** | Core repositories |
| `backend/app/schemas/common.py`, `incident.py`, `event.py`, `service.py`, `sse.py` | **Agent 1** | Core API/SSE schemas |
| `backend/app/services/ingestion_service.py`, `normalization_service.py`, `correlation_service.py`, `artifact_service.py`, `service_topology_service.py`, `state_machine.py`, `sse_broker.py` | **Agent 1** | Ingestion, correlation, SSE |
| `backend/app/api/routers/health.py`, `services.py`, `events.py`, `incidents.py`, `artifacts.py`, `scenarios.py`, `stream.py` | **Agent 1** | Core REST & SSE routers |
| `backend/app/fixtures/**` (`scenarios.py`, `seed_topology.py`, `sandbox_state.py`) | **Agent 1** | Synthetic scenarios & sandbox state |
| `backend/app/ai/**` (LLM providers, LangGraph state/graph, 5 investigation agents, evidence aggregator, ChromaDB reader, confidence scorer) | **Agent 2** | Complete AI Investigation Engine |
| `backend/app/schemas/investigation.py`, `agent.py` | **Agent 2** | Investigation & Agent Pydantic schemas |
| `backend/app/repositories/investigation_repo.py` | **Agent 2** | Investigation, finding, evidence, RCA repo |
| `backend/app/api/routers/investigations.py` | **Agent 2** | Investigation, evidence & RCA router |
| `backend/app/ops/**` (auth/RBAC, Remediation Agent, Communication Agent, approval service, policy validator, sandbox executor, recovery verifier, audit service, postmortem/knowledge indexer, evaluation harness) | **Agent 3** | Remediation, Security, Audit, Eval |
| `backend/app/schemas/remediation.py`, `auth.py`, `ops.py`, `evaluation.py` | **Agent 3** | Ops, Auth, Eval Pydantic schemas |
| `backend/app/repositories/ops_repo.py` | **Agent 3** | Remediation, approval, exec, audit, KA, eval repo |
| `backend/app/api/routers/auth.py`, `remediations.py`, `communications.py`, `knowledge.py`, `audit.py`, `evaluations.py` | **Agent 3** | Ops & Auth routers |
| `frontend/**` | **Agent 4** | Entire React + TS + Tailwind War Room |
| `backend/tests/core/**` | **Agent 1** | Core unit/integration tests |
| `backend/tests/ai/**` | **Agent 2** | AI engine tests |
| `backend/tests/ops/**` | **Agent 3** | Remediation/ops/security tests |

### Cross-Agent Dependency Matrix (Acyclic via `backend/app/core/interfaces.py`)

| Consumer | Depends On | Interface / Mechanism |
| :--- | :--- | :--- |
| **Agent 1** (`main.py`, `scenarios.py`) | Agent 2, Agent 3 | Dynamic registration via `ServiceRegistry` (`InvestigationTriggerProtocol`, `AuthProviderProtocol`, `AuditLoggerProtocol`); falls back to no-op/stub if not yet merged. |
| **Agent 2** (`ai/*`) | Agent 1 | Imports ORM models (`db/models.py`), `Session`, `SSEBrokerProtocol`, `AuditLoggerProtocol`, `StateMachine`. Never imports `app.ops.*`. |
| **Agent 3** (`ops/*`) | Agent 1, Agent 2 (via Protocol only) | Imports ORM models (`db/models.py`), `SSEBrokerProtocol`, `StateMachine`, `SandboxState`, and calls `InvestigationTriggerProtocol` & `LLMProviderProtocol` via `ServiceRegistry` (zero direct circular imports to `app.ai.*`). |
| **Agent 4** (`frontend/*`) | Agent 1, 2, 3 (HTTP/SSE only) | Consumes REST `/api/v1/*` and SSE `/api/v1/stream/incidents`; uses `VITE_USE_MOCKS=true` contract-compliant mock mode until backend is up. |

---

## 8. Required Classes, Functions, Modules, and Interfaces

### `backend/app/core/interfaces.py` (Critical Cross-Agent Contracts)
Define `typing.Protocol` classes so Agents 1, 2, and 3 remain decoupled:

```python
from typing import Any, Protocol
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

class AuthenticatedUser(Protocol):
    id: UUID
    email: str
    full_name: str
    role: str  # 'viewer' | 'responder' | 'approver' | 'admin'

class AuthProviderProtocol(Protocol):
    async def get_current_user(self, token: str, db: AsyncSession) -> AuthenticatedUser: ...
    def require_roles(self, *allowed_roles: str) -> Any: ...  # FastAPI Depends callable

class SSEBrokerProtocol(Protocol):
    async def publish(
        self,
        incident_id: UUID,
        event_type: str,
        payload: dict[str, Any],
        actor: str = "system",
    ) -> dict[str, Any]: ...

class AuditLoggerProtocol(Protocol):
    async def log(
        self,
        db: AsyncSession,
        *,
        actor_type: str,
        actor_id: str,
        action: str,
        resource_type: str,
        resource_id: str,
        incident_id: UUID | None = None,
        details: dict[str, Any] | None = None,
        ip_address: str | None = None,
    ) -> UUID: ...

class InvestigationTriggerProtocol(Protocol):
    async def start_investigation(
        self,
        db: AsyncSession,
        incident_id: UUID,
        trigger_reason: str = "initial",
        feedback_text: str | None = None,
        target_agents: list[str] | None = None,
    ) -> UUID: ...

class LLMProviderProtocol(Protocol):
    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[Any],
        temperature: float = 0.1,
    ) -> Any: ...

class VectorSearchProtocol(Protocol):
    async def search_knowledge(
        self,
        query: str,
        affected_services: list[str] | None = None,
        top_k: int = 4,
    ) -> list[dict[str, Any]]: ...
```

### `backend/app/core/registry.py`
A lightweight `ServiceRegistry` singleton holding registered implementations (`sse_broker`, `audit_logger`, `investigation_trigger`, `llm_provider`, `vector_search`, `auth_provider`) with safe defaults (`StubAuthProvider` for local dev when Agent 3 isn't merged yet, `NoOpAuditLogger`, `NoOpInvestigationTrigger`).

### Core Services Owned by Agent 1
- `ArtifactService`: `store_json(artifact_type, data, metadata) -> RawArtifact`, `store_text(artifact_type, text, content_type, metadata) -> RawArtifact`, `read_bytes(artifact_id) -> tuple[bytes, str]`. Computes SHA-256 checksum, writes atomically under `ARTIFACT_STORAGE_DIR/YYYY/MM/DD/<uuid>.<ext>`.
- `NormalizationService`: `normalize(raw_event: IngestEventRequest) -> NormalizedEventCreate` — normalizes service names (lowercase, trimmed), timestamps (UTC), severity mapping, extracts `error_signature` if missing via regex/template normalizer (strips UUIDs, IPs, numeric IDs), and computes deterministic `dedup_hash = sha256(f"{source_type}|{service_name}|{event_type}|{error_signature}|{time_bucket_60s}|{trace_id or ''}")`.
- `CorrelationService`: `correlate_and_attach(db, event: NormalizedEvent) -> CorrelationResult` (algorithm detailed in Section 11).
- `IncidentStateMachine`: `transition(db, incident, target_status, actor, sse_broker, audit_logger)` — enforces valid transitions + optimistic version increment (`version = version + 1`), raises `InvalidStateTransitionError` (HTTP 409) on forbidden transitions.
- `SSEBroker`: `publish(...)`, `subscribe(incident_id: UUID | None, last_event_id: str | None) -> AsyncIterator[str]` — uses per-subscriber `asyncio.Queue(maxsize=256)` + bounded `collections.deque(maxlen=2000)` replay buffer.

---

## 9. Internal and External Dependencies

- **Internal:** All modules inside `backend/app/core`, `db`, `repositories`, `schemas`, `services`, `fixtures`, `api/routers`. Optional lazy-import registration hooks in `main.py` for Agent 2 (`app.ai.register`) and Agent 3 (`app.ops.register`).
- **External:** PostgreSQL 16 (`asyncpg`, `psycopg`), Alembic, FastAPI, Pydantic v2, `prometheus-client`, `uvicorn`.

---

## 10. Detailed Implementation Strategy

1. **Database & Migrations First:** Define all 19 SQLAlchemy 2.x mapped classes in `backend/app/db/models.py` matching Section 6.A **column-for-column**. Generate `0001_initial_schema.py` creating all enums, tables, constraints, and indexes.
2. **Seed Data (`backend/app/db/seed.py`):** Idempotent startup/CLI seeder creating:
   - 4 demo users (`viewer@warroom.local`, `responder@warroom.local`, `approver@warroom.local`, `admin@warroom.local` with bcrypt-hashed password `warroom123` for local hackathon demo).
   - 8 realistic microservices (`api-gateway`, `auth-service`, `checkout-service`, `order-service`, `payment-gateway-proxy`, `inventory-service`, `catalog-service`, `analytics-worker`) + 2 data stores (`orders-db`, `redis-cache`) and their directed `service_dependencies`.
   - 1 pre-seeded historical `knowledge_article` (unrelated baseline runbook) so Knowledge Explorer is non-empty on boot.
3. **Composition Root (`backend/app/main.py`):**
   - Lifespan context initializes DB engine, runs optional seed check, instantiates `SSEBroker`, and attempts to call `app.ai.register(app, registry)` and `app.ops.register(app, registry)` inside `try/except ImportError` blocks so Agent 1 can run and pass tests before Agents 2 & 3 merge.
   - Registers request-ID middleware, CORS middleware, structured JSON request logger, Prometheus HTTP latency/count middleware, and global exception handlers returning canonical `ErrorResponse`.
4. **Synthetic Scenarios & Sandbox State (`backend/app/fixtures/`):**
   - Implement all 5 scenarios (`SCN-01`, `SCN-01-R`, `SCN-02`, `SCN-03`, `SCN-04`) described in Section 11.B.
   - Implement `SandboxStateStore` (in-memory + persisted JSON snapshot in `data/artifacts/sandbox_state.json`) tracking simulated service versions, replica counts, DB pool sizes, cache state, rate-limit rules, blocked IPs, and live simulated health/error-rate metrics so Agent 3's sandbox executor can mutate state and Agent 3's recovery verifier can read real post-remediation recovery metrics!

---

## 11. Algorithms and Important Business Logic

### 11.A Deterministic Event Correlation Algorithm (`CorrelationService`)

Given a newly persisted `NormalizedEvent` `E` (already deduplicated via `dedup_hash`):

1. **Candidate Incident Window:** Query active incidents (`status NOT IN ('resolved', 'closed')`) with `detected_at >= E.occurred_at - INTERVAL '30 minutes'`.
2. **Multi-Signal Scoring (deterministic weighted sum, capped at `1.0`):**
   - **Exact `trace_id` match** with any event in incident `I`: `+0.60` (`reason = "trace_id_match"`)
   - **Exact `deployment_id` match** within ±15 min: `+0.45` (`reason = "deployment_window_match"`)
   - **Same `service_id` AND same `error_signature`** within ±10 min: `+0.50` (`reason = "same_service_error_signature"`)
   - **Same `service_id`** within ±10 min: `+0.30` (`reason = "same_service_temporal"`)
   - **Service dependency graph proximity** (BFS up to 2 hops in `service_dependencies` between `E.service_id` and any service already in incident `I`):
     - 1 hop (direct upstream/downstream): `+0.35` (`reason = "dependency_hop_1"`)
     - 2 hops: `+0.20` (`reason = "dependency_hop_2"`)
   - **Temporal decay multiplier:** `decay = max(0.5, 1.0 - (abs(delta_seconds) / 1800.0) * 0.5)`. Final score = `min(1.0, raw_score * decay)`.
3. **Decision Threshold:**
   - If `best_score >= 0.45`: Attach `E` to `best_incident` via `incident_events`. Escalate `best_incident.severity` if `E.severity` is higher (e.g., `sev1 < sev2`). Publish `incident.updated` SSE event.
   - Else (if `E.severity in ('sev1', 'sev2')` or `E.source_type in ('alert', 'security')`): Create a new `Incident` with generated `incident_key` (`INC-YYYY-NNNN`), `status='detected'`, `correlation_key=f"{E.service_name}:{E.error_signature or E.event_type}"`, attach `E` with `score=1.0, reason="new_incident_seed"`, and publish `incident.created` SSE event.
   - Else (low-severity standalone noise like `sev4` log with no active incident): Persist `NormalizedEvent` without creating a noisy incident.

### 11.B Canonical Synthetic Incident Scenarios (`backend/app/fixtures/scenarios.py`)

Agent 1 owns the canonical fixtures for all 4 core scenarios + 1 recurrence scenario:

1. **`SCN-01` — Database Connection Pool Exhaustion After Deployment**
   - **Ground-Truth RCA:** Deployment `dep-checkout-v2.14.0` to `checkout-service` introduced an unclosed DB session leak and lowered pool timeout, exhausting `orders-db` connection pool (50/50 active, 142 waiting).
   - **Timeline:** `T+0s` deploy `checkout-service v2.14.0`; `T+45s` `orders-db` active connections spike 12 -> 50; `T+60s` `checkout-service` logs `SQLAlchemyTimeoutError:QueuePoolLimitReached`; `T+75s` `api-gateway` 504 errors on `/checkout`.
   - **Distractor / Red Herring:** `T+50s` minor CDN 404 spike on `catalog-service` static assets (`sev3`, unrelated).
   - **Expected Remediation:** `rollback_deployment` on `checkout-service` to `v2.13.4` (or `adjust_db_pool` temporary mitigation).
   - **Expected Recovery:** `orders-db` active connections drop < 15, `checkout-service` 5xx rate < 0.5%.

2. **`SCN-02` — Cascading Microservice Failure**
   - **Ground-Truth RCA:** `payment-gateway-proxy` external timeout storm (upstream latency 12s, no circuit breaker) exhausted `order-service` worker threads, cascading 503s to `api-gateway`.
   - **Timeline:** `T+0s` `payment-gateway-proxy` p99 latency spikes 180ms -> 11,800ms; `T+20s` `order-service` thread pool 100% saturated (`ThreadPoolExhausted`); `T+35s` `api-gateway` 503 surge on `/orders`.
   - **Distractor / Red Herring:** `T+15s` scheduled nightly backup CPU blip (78%) on `analytics-worker`.
   - **Expected Remediation:** `toggle_feature_flag` (`payment_circuit_breaker=true`) or `scale_replicas` + `restart_service` on `payment-gateway-proxy`.
   - **Expected Recovery:** `order-service` queue drains, `api-gateway` 503 rate drops < 0.2%.

3. **`SCN-03` — Memory Leak Causing Resource Exhaustion**
   - **Ground-Truth RCA:** Config change `cfg-inv-cache-ttl-9999` on `inventory-service` disabled LRU eviction on in-memory SKU cache, causing heap growth to 98%, GC thrashing, and repeated OOMKills.
   - **Timeline:** `T+0s` deploy/config event `cfg-inv-cache-ttl-9999`; `T+30s` `inventory-service` RSS memory 45% -> 97%; `T+55s` Kubernetes `OOMKilled (exit 137)` + restart loop.
   - **Distractor / Red Herring:** `T+40s` single transient `redis-cache` client reconnect warning (`sev4`).
   - **Expected Remediation:** `rollback_deployment` on `inventory-service` + `restart_service`.
   - **Expected Recovery:** `inventory-service` memory stabilizes < 55%, zero OOMKills for 3 consecutive checks.

4. **`SCN-04` — Suspicious Traffic & Authentication Anomaly**
   - **Ground-Truth RCA:** Coordinated credential-stuffing attack from rotating CIDR `198.51.100.0/24` targeting `auth-service` `/oauth/token` (4,800 failed logins/min, 99.1% failure ratio), saturating bcrypt CPU and degrading legitimate logins.
   - **Timeline:** `T+0s` WAF anomaly alert `BruteForceAuthSpike` from `198.51.100.0/24`; `T+15s` `auth-service` CPU 96%, token latency 4.2s; `T+30s` `api-gateway` 401/429 spike.
   - **Distractor / Red Herring:** `T+10s` normal +18% marketing campaign GET traffic on `catalog-service` (200 OK).
   - **Expected Remediation:** `block_ip_range` (`cidr="198.51.100.0/24"`) + `enable_rate_limit` on `auth-service`.
   - **Expected Recovery:** Failed login rate drops > 95%, `auth-service` CPU < 35%, login p95 < 150ms.

5. **`SCN-01-R` — Recurrence of DB Pool Exhaustion (Historical Knowledge Reuse Demo)**
   - Triggered AFTER `SCN-01` is resolved and its postmortem is indexed into ChromaDB. Emits a similar pool exhaustion pattern on `checkout-service` (`v2.15.0`) so the Knowledge Retrieval Agent retrieves `SCN-01`'s knowledge article and surfaces the prior resolution immediately.

---

## 12. Subsystem PlantUML Sequence Diagram (Ingestion & Correlation)

```plantuml
@startuml
actor "Monitoring / Scenario" as src
participant "POST /events/ingest" as api
participant "ArtifactService" as art
participant "NormalizationService" as norm
participant "CorrelationService" as corr
database "PostgreSQL" as db
participant "SSEBroker" as sse

src -> api : Raw Event JSON
api -> art : store_json(raw_payload)
art --> api : RawArtifact (sha256, path)
api -> norm : normalize(raw_event)
norm --> api : NormalizedEvent + dedup_hash
api -> db : INSERT normalized_events ON CONFLICT (dedup_hash) DO NOTHING
alt Duplicate event
  api --> src : 200 OK {deduplicated: true}
else New event
  api -> corr : correlate_and_attach(event)
  corr -> db : Query active incidents (30m) + service_dependencies
  alt Score >= 0.45
    corr -> db : INSERT incident_events + UPDATE incident
    corr -> sse : publish("incident.updated")
  else New incident
    corr -> db : INSERT incidents + incident_events
    corr -> sse : publish("incident.created")
  end
  corr --> api : CorrelationResult
  api --> src : 201 Created
end
@enduml
```

---

## 13. Security and Failure Handling Requirements

- **Path Traversal Prevention:** `ArtifactService` generates UUID filenames and resolves `Path.resolve()` verifying it stays strictly inside `ARTIFACT_STORAGE_DIR`.
- **SQL Injection Prevention:** Exclusively parameterized SQLAlchemy 2.x queries; never interpolate strings into SQL.
- **Optimistic Locking:** `incidents.version` checked on state transitions to prevent concurrent race conditions.
- **SSE Backpressure:** If a slow browser client's `asyncio.Queue` fills up, drop the client gracefully and force reconnect with `Last-Event-ID` rather than blocking publishers.
- **Idempotency:** Duplicate event ingestion returns `200 OK` with `deduplicated: true` without creating duplicate `incident_events` or incidents.

---

## 14. Integration Instructions with Other Agents

- **For Agent 2:** Call `registry.register_investigation_trigger(service)`, `registry.register_llm_provider(provider)`, `registry.register_vector_search(searcher)`, and include `investigations.router` via `app.ai.register(app, registry)`.
- **For Agent 3:** Call `registry.register_auth_provider(auth)`, `registry.register_audit_logger(audit)`, and include Agent 3's 6 routers via `app.ops.register(app, registry)`.
- **For Agent 4:** Expose CORS for `http://localhost:5173`, serve OpenAPI at `/openapi.json`, and provide `/api/v1/stream/incidents` with query param `?token=<jwt>` fallback (since browser `EventSource` cannot send custom `Authorization` headers).

---

## 15. Contract-Compliant Mocks / Test Doubles

To allow Agent 1 to run and pass tests independently before Agent 2 & Agent 3 merge:
- `StubAuthProvider` (active ONLY when `APP_ENV in ('development', 'test')` AND Agent 3's auth provider is not registered): accepts `Bearer dev-admin` or returns a seeded `admin` user for local development; logs a loud warning. Replaced automatically once Agent 3 registers `JWTAuthProvider`.
- `NoOpAuditLogger` and `NoOpInvestigationTrigger`: log structured info messages and return deterministic UUIDs until Agents 2 & 3 register real implementations.

---

## 16. Unit, Integration, and Contract Testing Requirements

Located in `backend/tests/core/`:
1. **Unit Tests:**
   - `test_normalization.py`: Dedup hash determinism, error signature normalization, UTC conversion.
   - `test_correlation.py`: Verify all 5 correlation signals (trace ID, deployment window, same service + signature, 1-hop & 2-hop dependency graph, temporal decay) and noise filtering.
   - `test_state_machine.py`: Verify all valid transitions succeed and ALL forbidden transitions (`pending_approval -> executing`, `verifying_recovery -> executing`, `closed -> *`) raise `InvalidStateTransitionError`.
   - `test_artifact_service.py`: SHA-256 verification, atomic writes, path traversal rejection.
   - `test_sse_broker.py`: Multi-subscriber fan-out, `Last-Event-ID` replay, sequence monotonicity.
2. **Integration Tests (against PostgreSQL):**
   - `test_ingestion_api.py`: End-to-end `POST /api/v1/events/ingest`, duplicate handling, `GET /api/v1/incidents`, `GET /api/v1/services/graph`.
   - `test_scenarios_api.py`: Triggering `SCN-01` through `SCN-04` creates expected correlated incidents and events.
3. **Contract Tests:**
   - Assert every DB table & enum in `models.py` matches Section 6.A DDL.
   - Assert `/openapi.json` contains all Agent 1 routes with exact HTTP methods and response schemas.

---

## 17. Acceptance Criteria

- [ ] `docker compose up postgres backend` starts cleanly, runs `alembic upgrade head`, seeds users/services/topology, and `/health` returns `200 OK` with DB connected.
- [ ] All 19 tables, enums, indexes, and foreign key constraints exist in PostgreSQL.
- [ ] Ingesting `SCN-01` correlates deploy + DB pool + checkout + gateway events into 1 incident while keeping the unrelated CDN distractor properly scored/low-weight or separate.
- [ ] Duplicate event ingestion is idempotent (`deduplicated: true`).
- [ ] Forbidden state machine transitions return `409 Conflict` with canonical `ErrorResponse`.
- [ ] `/api/v1/stream/incidents` streams SSE events and replays missed events when `Last-Event-ID` is provided.
- [ ] `/metrics` returns valid Prometheus exposition format including custom incident/event counters.

---

## 18. Definition of Done

1. All files owned by Agent 1 in Section 7 are implemented, type-checked, and lint-clean (`ruff check`).
2. `pytest backend/tests/core` passes 100%.
3. Zero modifications to files owned by Agents 2, 3, or 4.
4. No hardcoded secrets; `.env.example` documents every variable.
5. `ServiceRegistry` hooks cleanly accept Agent 2 and Agent 3 registrations without circular imports.

---

## 19. Ordered Implementation Checklist

1. Create `docker-compose.yml`, `.env.example`, `backend/Dockerfile`, `backend/pyproject.toml`.
2. Implement `backend/app/core/config.py`, `logging.py`, `exceptions.py`, `metrics.py`, `interfaces.py`, `registry.py`, `database.py`.
3. Implement all 19 SQLAlchemy models in `backend/app/db/models.py` + Alembic migration `0001_initial_schema.py`.
4. Implement `backend/app/fixtures/seed_topology.py`, `sandbox_state.py`, `scenarios.py`, and `backend/app/db/seed.py`.
5. Implement repositories (`base.py`, `service_repo.py`, `artifact_repo.py`, `event_repo.py`, `incident_repo.py`).
6. Implement Pydantic schemas (`common.py`, `service.py`, `event.py`, `incident.py`, `sse.py`).
7. Implement services (`artifact_service.py`, `normalization_service.py`, `service_topology_service.py`, `correlation_service.py`, `state_machine.py`, `sse_broker.py`, `ingestion_service.py`).
8. Implement routers (`health.py`, `services.py`, `events.py`, `incidents.py`, `artifacts.py`, `scenarios.py`, `stream.py`) and composition root `backend/app/main.py`.
9. Write and run all tests in `backend/tests/core/`.

---

## 20. Ready-to-Use Implementation Instruction for Hydrogen Agent 1

```text
You are Hydrogen Agent 1, responsible for the Core Backend, Database Schema, Ingestion, Normalization, Deduplication, Deterministic Correlation, SSE Broker, Synthetic Scenarios, and Infrastructure of the Autonomous Incident War Room Agent.

Read `docs/implementation/01_CORE_BACKEND_AND_DATA.md` in full and treat Section 6 (Canonical Shared Contracts) and Section 7 (File Ownership Matrix) as strict, immutable contracts.

Your branch is `feat/agent-1-core-backend`.
Rules:
1. Create and modify ONLY files assigned to Agent 1 in the File Ownership Matrix.
2. Implement ALL 19 PostgreSQL tables, enums, indexes, and constraints verbatim in SQLAlchemy 2.x (`backend/app/db/models.py`) and Alembic (`0001_initial_schema.py`).
3. Define `backend/app/core/interfaces.py` and `backend/app/core/registry.py` so Agents 2 and 3 can register their services and routers without circular imports or editing `main.py`.
4. Implement deterministic multi-signal event correlation, SHA-256 deduplication, local raw artifact storage, strict incident state machine enforcement, SSE live streaming with `Last-Event-ID` replay, Prometheus `/metrics`, and all 5 synthetic scenarios (`SCN-01`, `SCN-01-R`, `SCN-02`, `SCN-03`, `SCN-04`) plus `SandboxStateStore`.
5. Ensure the backend runs standalone (with dev stub fallbacks when Agent 2/3 modules are absent) and passes all unit, integration, and contract tests in `backend/tests/core/`.
6. Follow the Ordered Implementation Checklist in Section 19 and verify every Acceptance Criterion in Section 17 before finishing.
```
