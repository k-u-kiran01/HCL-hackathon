# 04 — Frontend Enterprise Incident War Room (React + TypeScript + Tailwind)

> **Assigned Agent:** Hydrogen Agent 4 (Frontend & UX Engineering Lead)  
> **Project:** Autonomous Incident War Room Agent (Hackathon Edition)  
> **Git Branch:** `feat/agent-4-frontend-war-room`  
> **Status:** Authoritative Implementation Specification (Single Source of Truth)

---

## 1. Project Overview and Problem Context

During a high-severity outage, Site Reliability Engineers (SREs) and Incident Commanders need immediate situational awareness — not a chat window. They must see correlated alerts across the service dependency graph, watch parallel AI agents gather and cross-check evidence in real time, inspect contradictory signals, review ranked root cause hypotheses with transparent heuristic confidence breakdowns, approve or reject allowlisted remediations with cryptographic parameter verification, monitor sandbox execution and recovery checks, publish stakeholder updates, and search past postmortems.

**Agent 4** owns the entire **React + TypeScript + Tailwind CSS Enterprise Incident War Room** frontend (`frontend/**`). It communicates with the backend exclusively via the canonical REST API (`/api/v1/*`) and Server-Sent Events (`/api/v1/stream/incidents`), and supports a clearly badged, config-driven mock mode (`VITE_USE_MOCKS=true`) so Agent 4 can build and verify the complete UI concurrently before backend agents merge.

---

## 2. Relevant Functional Requirements & Traceability Matrix

| ID | Requirement Name | Primary Owner | Agent 4 UI Responsibility |
| :--- | :--- | :--- | :--- |
| **FR-01** | Event Ingestion & Raw Artifacts | Agent 1 | Scenario Trigger Drawer, Raw Artifact Inspector Modal |
| **FR-02** | Correlation, Service Graph & Lifecycle | Agent 1 | Incident List/Filters, Interactive Event Timeline, Service Dependency Graph |
| **FR-03** | Parallel Multi-Agent Investigation | Agent 2 | Live 4-Agent Investigation Board (parallel status, latency, limitations, retries) |
| **FR-04** | Evidence Aggregation & Ranked RCA | Agent 2 | Evidence Explorer (contradiction badges, artifact links) + Ranked RCA & Confidence Breakdown |
| **FR-05** | Structured Remediation Proposal | Agent 3 | Remediation Proposal Cards (allowlisted action, parameters, risk badge, rollback plan) |
| **FR-06** | HITL Approval, RBAC & Reinvestigation | Agent 3 | Role-aware Approve/Reject Modals (displaying `version` & `parameters_sha256` + feedback input) |
| **FR-07** | Policy Validation, Execution & Recovery | Agent 3 | Execution Stepper, Sandbox Output Viewer, Recovery Verification Checks Panel |
| **FR-08** | Stakeholder Comms & Audit Logging | Agent 3 | Multi-Audience Comms Composer/Feed + Hash-Chained Audit Timeline |
| **FR-09** | Postmortem & Historical Knowledge (RAG) | Agent 3 / Agent 2 | Postmortem Trigger & Historical Knowledge Semantic Search Explorer |
| **FR-10** | Enterprise War Room UI & MTTR Dashboard | **Agent 4** | **Primary Owner:** Complete War Room UI, SSE Client, MTTR & RCA Evaluation Dashboard |

---

## 3. Complete Architectural Context

- **Stack:** React 18, TypeScript 5.6 (strict mode), Vite 6, Tailwind CSS 3.4, React Router v6, TanStack Query v5 (`@tanstack/react-query`), Zustand v5, Lucide React icons, Recharts (for MTTR & accuracy charts), React Flow (`@xyflow/react`) for the interactive Service Dependency Graph.
- **Design Language:** High-contrast dark-mode-first **Enterprise SRE Command Center** (deep slate `#0B1120` canvas, `#111827` panels, crisp `1px` `#1F2937` borders, monospace telemetry typography `JetBrains Mono` / `ui-monospace` for IDs, SHA-256 hashes, timestamps, and logs; semantic status colors: SEV1 crimson `#EF4444`, SEV2 amber `#F59E0B`, healthy emerald `#10B981`, active investigation cyan `#06B6D4`). **Never** build a generic chat interface.

---

## 4. Exact Scope and Ownership Boundaries

Agent 4 is the **sole owner** of everything inside `frontend/`:
- `frontend/package.json`, `frontend/tsconfig.json`, `frontend/vite.config.ts`, `frontend/tailwind.config.ts`, `frontend/Dockerfile`, `frontend/.env.example`, `frontend/index.html`.
- All TypeScript types (`frontend/src/types/**`), API client (`frontend/src/api/**`), SSE client (`frontend/src/sse/**`), Zustand stores (`frontend/src/store/**`), contract-compliant mocks (`frontend/src/mocks/**`), components (`frontend/src/components/**`), pages (`frontend/src/pages/**`), and frontend tests (`frontend/src/__tests__/**`).

---

## 5. Responsibilities Explicitly Outside Agent 4's Scope

Agent 4 MUST NOT modify any file outside `frontend/` (no edits to `backend/**`, `docker-compose.yml`, or root `.env.example`).

---

## 6. Canonical Shared Contracts (TypeScript Interfaces & API/SSE Mapping)

> **IMPORTANT:** Every field name, enum string, URL, and SSE event type below matches Artifacts 1, 2, and 3 **verbatim**.

### 6.A Canonical TypeScript Types (`frontend/src/types/contracts.ts`)

```typescript
export type UserRole = 'viewer' | 'responder' | 'approver' | 'admin';
export type ServiceTier = 'tier0' | 'tier1' | 'tier2' | 'tier3';
export type DependencyType = 'sync_http' | 'async_queue' | 'database' | 'cache' | 'auth' | 'external';
export type SeverityLevel = 'sev1' | 'sev2' | 'sev3' | 'sev4';

export type IncidentStatus =
  | 'detected'
  | 'correlating'
  | 'investigating'
  | 'rca_ready'
  | 'remediation_proposed'
  | 'pending_approval'
  | 'approved'
  | 'executing'
  | 'verifying_recovery'
  | 'resolved'
  | 'closed';

export type AgentName =
  | 'monitoring_agent'
  | 'log_analysis_agent'
  | 'security_agent'
  | 'knowledge_retrieval_agent'
  | 'root_cause_agent'
  | 'remediation_agent'
  | 'communication_agent';

export type AgentRunStatus = 'pending' | 'running' | 'completed' | 'failed' | 'skipped';
export type InvestigationStatus = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';
export type InvestigationTrigger = 'initial' | 'rejection_feedback' | 'failed_recovery' | 'manual';
export type EvidenceSourceType = 'metric' | 'log' | 'alert' | 'deployment' | 'security' | 'knowledge_article' | 'topology';
export type HypothesisStatus = 'proposed' | 'accepted' | 'rejected' | 'superseded';

export type RemediationActionType =
  | 'rollback_deployment'
  | 'restart_service'
  | 'scale_replicas'
  | 'adjust_db_pool'
  | 'flush_cache'
  | 'enable_rate_limit'
  | 'block_ip_range'
  | 'toggle_feature_flag';

export type RiskLevel = 'low' | 'medium' | 'high' | 'critical';
export type PolicyStatus = 'pending' | 'passed' | 'failed';
export type RemediationStatus =
  | 'proposed' | 'pending_approval' | 'approved' | 'rejected'
  | 'expired' | 'executing' | 'executed' | 'failed' | 'rolled_back';

export type ApprovalDecision = 'approved' | 'rejected';
export type ExecutionStatus = 'queued' | 'running' | 'succeeded' | 'failed' | 'rolled_back';
export type VerificationStatus = 'pending' | 'passed' | 'failed' | 'inconclusive';
export type CommAudience = 'executive' | 'engineering' | 'customer_status';
export type CommChannel = 'war_room' | 'status_page' | 'slack_sim' | 'email_sim';
export type EvaluationMode = 'agent_assisted' | 'manual_baseline';

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface ApiErrorResponse {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
    request_id?: string;
  };
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
}

export interface LoginResponse {
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
  user: User;
}

export interface ServiceNode {
  id: string;
  name: string;
  display_name: string;
  tier: ServiceTier;
  owner_team: string;
  current_version: string;
  replicas: number;
}

export interface ServiceEdge {
  id: string;
  source_service_id: string;
  target_service_id: string;
  dependency_type: DependencyType;
  is_critical: boolean;
}

export interface Incident {
  id: string;
  incident_key: string;
  title: string;
  summary: string;
  status: IncidentStatus;
  severity: SeverityLevel;
  primary_service_id: string | null;
  primary_service_name?: string;
  correlation_key: string;
  scenario_id: string | null;
  version: number;
  detected_at: string;
  resolved_at: string | null;
  mttr_seconds: number | null;
  event_count?: number;
}

export interface NormalizedEvent {
  id: string;
  source_type: 'alert' | 'metric' | 'log' | 'deployment' | 'security' | 'trace';
  source_system: string;
  event_type: string;
  service_id: string | null;
  service_name: string;
  severity: SeverityLevel;
  occurred_at: string;
  trace_id: string | null;
  deployment_id: string | null;
  error_signature: string | null;
  message: string;
  payload_json: Record<string, unknown>;
  raw_artifact_id: string | null;
  correlation_reason?: string;
  correlation_score?: number;
}

export interface AgentFinding {
  id: string;
  investigation_run_id: string;
  agent_name: AgentName;
  status: AgentRunStatus;
  summary: string;
  confidence: number;
  findings_json: Record<string, unknown>;
  relevant_services_json: string[];
  limitations_json: string[];
  follow_up_checks_json: string[];
  latency_ms: number | null;
  token_usage_json: Record<string, number>;
  created_at: string;
}

export interface InvestigationRun {
  id: string;
  incident_id: string;
  run_number: number;
  status: InvestigationStatus;
  trigger_reason: InvestigationTrigger;
  feedback_text: string | null;
  target_agents_json: AgentName[];
  started_at: string | null;
  completed_at: string | null;
  error_message: string | null;
  agent_findings?: AgentFinding[];
}

export interface EvidenceItem {
  id: string;
  incident_id: string;
  investigation_run_id: string;
  discovered_by_agent: AgentName;
  source_type: EvidenceSourceType;
  source_ref_id: string;
  raw_artifact_id: string | null;
  title: string;
  excerpt: string;
  metadata_json: Record<string, unknown>;
  relevance_score: number;
  is_contradictory: boolean;
  created_at: string;
}

export interface RootCauseHypothesis {
  id: string;
  incident_id: string;
  investigation_run_id: string;
  rank: number;
  title: string;
  description: string;
  confidence: number;
  confidence_basis: string;
  supporting_evidence_ids_json: string[];
  contradicting_evidence_ids_json: string[];
  affected_service_ids_json: string[];
  status: HypothesisStatus;
  created_at: string;
}

export interface HumanApproval {
  id: string;
  remediation_action_id: string;
  action_version: number;
  action_parameters_sha256: string;
  decision: ApprovalDecision;
  decided_by_user_id: string;
  decided_by_email?: string;
  rationale: string;
  expires_at: string;
  decided_at: string;
}

export interface RemediationAction {
  id: string;
  incident_id: string;
  investigation_run_id: string;
  hypothesis_id: string;
  action_type: RemediationActionType;
  target_service_id: string;
  target_service_name?: string;
  title: string;
  description: string;
  parameters_json: Record<string, unknown>;
  parameters_sha256: string;
  version: number;
  risk_level: RiskLevel;
  rollback_plan_json: Record<string, unknown>;
  expected_impact: string;
  policy_validation_status: PolicyStatus;
  policy_violations_json: string[];
  status: RemediationStatus;
  approvals?: HumanApproval[];
  created_at: string;
}

export interface ExecutionRun {
  id: string;
  incident_id: string;
  remediation_action_id: string;
  approval_id: string;
  idempotency_key: string;
  status: ExecutionStatus;
  sandbox_target: string;
  command_summary: string;
  stdout_artifact_id: string | null;
  result_json: Record<string, unknown>;
  started_at: string | null;
  completed_at: string | null;
  error_message: string | null;
}

export interface RecoveryVerification {
  id: string;
  incident_id: string;
  execution_run_id: string;
  status: VerificationStatus;
  checks_json: Array<{ name: string; passed: boolean; observed: string; threshold: string }>;
  metrics_snapshot_json: Record<string, unknown>;
  summary: string;
  verified_at: string;
}

export interface StakeholderUpdate {
  id: string;
  incident_id: string;
  audience: CommAudience;
  channel: CommChannel;
  title: string;
  body_markdown: string;
  incident_status_at_time: IncidentStatus;
  generated_by: string;
  created_at: string;
}

export interface KnowledgeArticle {
  id: string;
  incident_id: string | null;
  title: string;
  summary: string;
  root_cause_summary: string;
  resolution_summary: string;
  prevention_actions_json: string[];
  affected_services_json: string[];
  tags_json: string[];
  raw_artifact_id: string | null;
  is_indexed: boolean;
  created_at: string;
}

export interface AuditLogEntry {
  id: string;
  incident_id: string | null;
  actor_type: 'user' | 'agent' | 'system';
  actor_id: string;
  action: string;
  resource_type: string;
  resource_id: string;
  details_json: Record<string, unknown>;
  prev_hash: string;
  entry_hash: string;
  created_at: string;
}

export interface EvaluationRun {
  id: string;
  scenario_id: string;
  mode: EvaluationMode;
  incident_id: string | null;
  ground_truth_rca: string;
  predicted_rca: string;
  rca_match_score: number;
  precision_at_1: boolean;
  detection_to_rca_seconds: number;
  total_mttr_seconds: number;
  approval_wait_seconds: number;
  recovery_success: boolean;
  created_at: string;
}

export type SSEEventType =
  | 'incident.created' | 'incident.updated' | 'investigation.started'
  | 'agent.started' | 'agent.completed' | 'agent.failed'
  | 'evidence.discovered' | 'rca.generated' | 'remediation.proposed'
  | 'approval.requested' | 'approval.decided' | 'execution.started'
  | 'execution.completed' | 'recovery.verified' | 'communication.generated'
  | 'incident.resolved';

export interface SSEEventEnvelope<T = Record<string, unknown>> {
  event_id: string;
  event_type: SSEEventType;
  incident_id: string;
  sequence_no: number;
  timestamp: string;
  actor: string;
  payload: T;
}
```

### 6.B Frontend Configuration (`frontend/.env.example`)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `VITE_API_BASE_URL` | `http://localhost:8000` | Backend FastAPI origin |
| `VITE_USE_MOCKS` | `false` | When `true`, uses contract-compliant mock adapter AND displays a non-dismissible amber warning banner |

### 6.C File Ownership Matrix & Dependency Matrix (Identical to Artifact 1 Section 7)
Agent 4 owns ONLY `frontend/**`. Zero backend file modifications.

---

## 7. Directory Structure & Component Hierarchy (`frontend/`)

```text
frontend/
├── Dockerfile
├── package.json
├── tsconfig.json
├── vite.config.ts
├── tailwind.config.ts
├── .env.example
├── index.html
└── src/
    ├── main.tsx
    ├── App.tsx
    ├── types/contracts.ts
    ├── api/
    │   ├── client.ts                  # Fetch wrapper (Bearer token, ErrorResponse parser, 401 redirect)
    │   ├── endpoints.ts               # Typed REST methods for all /api/v1/* routes
    │   └── provider.ts                # Switches between live HTTP client & mock adapter via VITE_USE_MOCKS
    ├── sse/
    │   └── sseClient.ts               # Reconnecting SSE client with Last-Event-ID & event_id dedup Set
    ├── store/
    │   ├── authStore.ts               # JWT + User + role helper (hasRole)
    │   └── warRoomStore.ts            # Live SSE connection state, live event ticker, seenEventIds
    ├── mocks/
    │   ├── mockData.ts                # Realistic SCN-01..SCN-04 fixtures matching contracts.ts
    │   └── mockAdapter.ts             # Contract-compliant in-memory mock implementing endpoints.ts
    ├── components/
    │   ├── layout/
    │   │   ├── AppShell.tsx           # Left nav rail + top bar (SSE status pill, user role badge, Mock banner)
    │   │   ├── MockModeBanner.tsx     # Loud, non-dismissible banner when VITE_USE_MOCKS=true
    │   │   └── ProtectedRoute.tsx
    │   ├── common/
    │   │   ├── StatusBadge.tsx        # Incident/Remediation/Severity badges
    │   │   ├── EmptyState.tsx
    │   │   ├── ErrorBanner.tsx
    │   │   └── ArtifactModal.tsx      # Displays raw JSON/log/Markdown artifact from /api/v1/artifacts/{id}
    │   ├── warroom/
    │   │   ├── LifecycleStepper.tsx   # Visual state machine progress bar
    │   │   ├── EventTimeline.tsx      # Filterable chronological normalized events + correlation badges
    │   │   ├── AgentInvestigationBoard.tsx # 4 parallel specialist agent cards + run selector + feedback badge
    │   │   ├── EvidenceExplorer.tsx   # Searchable evidence table, contradiction highlights, artifact modal trigger
    │   │   ├── RcaHypothesesPanel.tsx # Ranked hypotheses, heuristic confidence bar + explicit basis tooltip
    │   │   ├── ServiceTopologyGraph.tsx # React Flow DAG highlighting primary & affected blast-radius services
    │   │   ├── RemediationPanel.tsx   # Action cards, parameter JSON, SHA-256 badge, rollback plan, Approve/Reject/Execute
    │   │   ├── ApprovalModal.tsx      # Shows exact version + parameters_sha256, requires rationale, RBAC-gated
    │   │   ├── RejectionModal.tsx     # Requires feedback rationale + optional target_agents -> triggers reinvestigation
    │   │   ├── ExecutionRecoveryPanel.tsx # Execution log artifact link + recovery check pass/fail rows
    │   │   ├── StakeholderCommsPanel.tsx  # Executive / Engineering / Customer tabs + Generate button
    │   │   └── AuditTimelinePanel.tsx # Hash-chained audit log with chain_valid shield badge
    │   └── scenarios/
    │       └── ScenarioTriggerModal.tsx # Launch SCN-01, SCN-01-R, SCN-02, SCN-03, SCN-04
    ├── pages/
    │   ├── LoginPage.tsx              # Login form + 1-click demo role quick-fill buttons
    │   ├── IncidentListPage.tsx       # Command Center overview, KPI tiles, filters, Launch Scenario CTA
    │   ├── IncidentWarRoomPage.tsx    # Full tabbed/split-pane Incident Detail War Room
    │   ├── TopologyPage.tsx           # Global Service Dependency Graph
    │   ├── KnowledgeExplorerPage.tsx  # Semantic RAG search + knowledge article reader
    │   ├── AuditLogPage.tsx           # Global immutable audit log explorer
    │   └── EvaluationDashboardPage.tsx # MTTR Comparison bar charts, RCA Precision@1, Run Evaluation CTA
    └── __tests__/                     # Vitest + React Testing Library tests
```

---

## 8. Required Routes & State Management Strategy

### Routes
- `/login` — Public login page (displays seeded demo accounts for hackathon convenience: `viewer`, `responder`, `approver`, `admin`).
- `/incidents` — Default authenticated landing page (Incident Command Center list + severity/status filters + Launch Synthetic Scenario button).
- `/incidents/:incidentId` — Live Incident War Room (subscribes to `/api/v1/stream/incidents?incident_id=:id`).
- `/topology` — Global Service Dependency Graph.
- `/knowledge` — Historical Knowledge & Semantic RAG Search Explorer.
- `/audit` — Global Hash-Chained Audit Log.
- `/evaluations` — Reproducible MTTR & RCA Accuracy Evaluation Dashboard.

### State Management Strategy
- **Server State (TanStack Query):** All REST reads (`useQuery`) and writes (`useMutation`).
- **Real-Time SSE Synchronization (`sseClient.ts`):** When an SSE event arrives (`agent.completed`, `rca.generated`, `approval.decided`, `recovery.verified`, `incident.updated`, etc.), immediately invalidate the exact TanStack Query keys (`['incident', id]`, `['investigations', id]`, `['evidence', id]`, `['hypotheses', id]`, `['remediations', id]`, `['executions', id]`, `['verifications', id]`, `['comms', id]`, `['audit', id]`) AND push the event into `warRoomStore.liveFeed` (deduplicated by `event_id`).
- **Auth & RBAC (`authStore.ts`):** Persists JWT + `User` in `sessionStorage`; provides `canRespond` (`responder|approver|admin`), `canApprove` (`approver|admin`), and `isAdmin` (`admin`). Buttons for unauthorized actions MUST be visibly disabled with a tooltip explaining the required role (e.g., `"Requires approver or admin role"`), never silently failing.

---

## 9. Internal and External Dependencies

- **Runtime:** `react`, `react-dom`, `react-router-dom`, `@tanstack/react-query`, `zustand`, `@xyflow/react`, `recharts`, `lucide-react`, `tailwindcss`, `clsx`.
- **Test/Build:** `vite`, `typescript`, `vitest`, `@testing-library/react`, `@testing-library/jest-dom`, `jsdom`.

---

## 10. Detailed Implementation Strategy

1. **Types & API Layer First:** Implement `src/types/contracts.ts`, `src/api/client.ts`, `src/api/endpoints.ts`, and `src/mocks/mockAdapter.ts` so every page builds against real typed contracts immediately.
2. **SSE Client with Reconnect & Dedup:** Implement `sseClient.ts` using `EventSource` (passing `?token=<jwt>`), tracking `lastEventId`, exponential reconnect backoff (`1s -> 2s -> 4s -> max 15s`), connection status (`connected | reconnecting | disconnected`), and bounded `Set` deduplication of `event_id`.
3. **War Room Core Workspace (`/incidents/:id`):**
   - **Header:** Incident key (`INC-2026-0001`), severity badge, status badge, live MTTR timer, SSE status pill, `LifecycleStepper`, and primary contextual action CTA (e.g., `Start Investigation`, `Propose Remediation`, `Generate Postmortem`).
   - **Sub-navigation Tabs (with live count badges):**
     1. `Overview & Agents` (Live 4-agent parallel investigation board + Ranked RCA Hypotheses + Mini Service Blast-Radius Graph)
     2. `Timeline & Evidence` (Interactive Event Timeline + Evidence Explorer with contradictory-signal filter)
     3. `Remediation & Recovery` (Remediation Proposals + Approval/Rejection + Execution & Recovery Verification)
     4. `Communications` (Executive / Engineering / Customer updates)
     5. `Audit Trail` (Hash-chained audit timeline with integrity badge)
4. **Approval Binding UX:** In `ApprovalModal.tsx`, prominently display the `action_type`, `target_service`, formatted `parameters_json`, `version`, and truncated `parameters_sha256` (with copy button), and submit exact `{action_version: action.version, action_parameters_sha256: action.parameters_sha256, rationale}` to `POST /api/v1/remediations/{id}/approve`. On `409 Conflict`, display a clear banner explaining the approval is stale/expired and refresh the action list.

---

## 11. Algorithms and Important Business Logic

- **SSE Deduplication & Reconnect:** Maintain a FIFO ring `Set` of up to 1,000 seen `event_id`s. On `onerror`, transition connection indicator to `reconnecting`, close stale stream, schedule reconnect with backoff, and trigger a TanStack Query refetch on reconnect so UI state never drifts.
- **Confidence Display Integrity:** Always render the `confidence_basis` string alongside the confidence progress bar and explicitly label it `"Heuristic Confidence"` (never claiming calibrated statistical probability).
- **Idempotency Key Generation:** When clicking `Execute Approved Action`, generate a deterministic client-side UUID `idempotency_key` per click-attempt (`crypto.randomUUID()`) and disable the button while the mutation is in flight to prevent double-submission.

---

## 12. PlantUML Diagram — Frontend Architecture & SSE State Flow

```plantuml
@startuml
package "React War Room (Agent 4)" {
  [Pages & War Room Components] --> [TanStack Query Cache]
  [Pages & War Room Components] --> [Zustand: authStore / warRoomStore]
  [TanStack Query Cache] --> [API Provider (Live / Mock)]
  [SSEClient (Last-Event-ID + Dedup)] --> [warRoomStore]
  [SSEClient (Last-Event-ID + Dedup)] ..> [TanStack Query Cache] : invalidateQueries()
}

cloud "FastAPI Backend (Agents 1-3)" {
  [REST /api/v1/*]
  [SSE /api/v1/stream/incidents]
}

[API Provider (Live / Mock)] --> [REST /api/v1/*] : HTTPS / JSON + Bearer JWT
[SSEClient (Last-Event-ID + Dedup)] <-- [SSE /api/v1/stream/incidents] : Live SSE Frames
@enduml
```

---

## 13. Security and Failure Handling Requirements

- **Mock Mode Transparency:** When `VITE_USE_MOCKS=true`, `MockModeBanner` MUST remain pinned at the top of `AppShell` stating `"MOCK DATA MODE — Simulated responses active (not connected to live backend)"` so mocks can never silently appear as real results.
- **XSS Prevention:** Render Markdown safely (never `dangerouslySetInnerHTML` on unescaped telemetry/logs).
- **Empty, Loading, Error & Reconnect States:** Every panel MUST implement skeleton loading states, actionable empty states, `ErrorBanner` parsing `ApiErrorResponse.error.message`, and an SSE reconnect banner when the stream drops.

---

## 14. Integration Instructions with Other Agents

- **Backend Integration:** Set `VITE_USE_MOCKS=false` and `VITE_API_BASE_URL=http://localhost:8000` (configured in Agent 1's `docker-compose.yml`).
- **Smoke Test End-to-End Flow:** Login as `approver@warroom.local` -> Launch `SCN-01` -> Watch live SSE updates as 4 agents complete -> Inspect Evidence & Ranked RCA -> Propose Remediation -> Approve (with version + SHA-256) -> Execute -> Verify Recovery -> Generate Postmortem -> Verify in Knowledge Explorer -> Launch `SCN-01-R` and verify `SCN-01` knowledge article is cited.

---

## 15. Contract-Compliant Mocks / Test Doubles

`frontend/src/mocks/mockAdapter.ts` implements the exact `endpoints.ts` interface using `mockData.ts` (containing realistic `SCN-01`..`SCN-04` incidents, 4 agent findings, verified + contradictory evidence, ranked hypotheses, remediation actions with SHA-256 hashes, audit chain, and evaluation runs) and simulates SSE event emission via `window.setTimeout` when triggering a scenario in mock mode.

---

## 16. Unit, Integration, and Contract Testing Requirements

Located in `frontend/src/__tests__/`:
1. `sseClient.test.ts`: Deduplication by `event_id`, reconnect state transitions, `Last-Event-ID` handling.
2. `rbacUi.test.tsx`: Verifies `viewer` and `responder` users see disabled Approve/Execute buttons while `approver` and `admin` can submit approvals.
3. `approvalModal.test.tsx`: Verifies exact `action_version` and `action_parameters_sha256` are sent on Approve and `rationale` is required on Reject.
4. `mockBanner.test.tsx`: Verifies `MockModeBanner` renders when `VITE_USE_MOCKS=true` and is hidden when `false`.
5. `warRoomPage.test.tsx`: Verifies rendering of Agent Investigation Board, Evidence Explorer contradiction badges, Heuristic Confidence basis, and Recovery Verification status.

---

## 17. Acceptance Criteria

- [ ] `npm run build` succeeds with zero TypeScript errors (`tsc --noEmit`).
- [ ] Login page authenticates against `/api/v1/auth/login` and enforces role-aware UI controls.
- [ ] Incident War Room renders live SSE updates without manual page reload and gracefully shows reconnect banner on disconnect.
- [ ] All 10 functional areas are navigable and functional: Incident List, Event Timeline, 4-Agent Board, Evidence Explorer, Service Dependency Graph, Ranked RCA + Heuristic Confidence, Remediation Review + Approve/Reject/Execute, Comms, Knowledge Explorer, Audit Timeline, and Evaluation/MTTR Dashboard.
- [ ] `VITE_USE_MOCKS=true` works fully standalone and visibly displays `MockModeBanner`.

---

## 18. Definition of Done

1. All files under `frontend/**` implemented, `npm run build` clean, `vitest run` passes 100%.
2. Zero modifications to any file outside `frontend/`.
3. All TypeScript contracts in `src/types/contracts.ts` match Artifacts 1, 2, and 3 verbatim.

---

## 19. Ordered Implementation Checklist

1. Scaffold Vite + React + TypeScript + Tailwind project (`package.json`, `vite.config.ts`, `tsconfig.json`, `tailwind.config.ts`, `Dockerfile`, `.env.example`).
2. Create `src/types/contracts.ts`, `src/api/client.ts`, `src/api/endpoints.ts`, `src/api/provider.ts`.
3. Create `src/mocks/mockData.ts` and `src/mocks/mockAdapter.ts`.
4. Create `src/store/authStore.ts`, `src/store/warRoomStore.ts`, and `src/sse/sseClient.ts`.
5. Build `AppShell`, `MockModeBanner`, `ProtectedRoute`, `StatusBadge`, `ArtifactModal`, and `LoginPage`.
6. Build `IncidentListPage` and `ScenarioTriggerModal`.
7. Build `IncidentWarRoomPage` and all 11 war room components (`LifecycleStepper`, `EventTimeline`, `AgentInvestigationBoard`, `EvidenceExplorer`, `RcaHypothesesPanel`, `ServiceTopologyGraph`, `RemediationPanel`, `ApprovalModal`, `RejectionModal`, `ExecutionRecoveryPanel`, `StakeholderCommsPanel`, `AuditTimelinePanel`).
8. Build `TopologyPage`, `KnowledgeExplorerPage`, `AuditLogPage`, and `EvaluationDashboardPage`.
9. Write and run all Vitest tests in `src/__tests__/`.

---

## 20. Ready-to-Use Implementation Instruction for Hydrogen Agent 4

```text
You are Hydrogen Agent 4, responsible for the React + TypeScript + Tailwind CSS Enterprise Incident War Room frontend of the Autonomous Incident War Room Agent.

Read `docs/implementation/04_FRONTEND_AND_WAR_ROOM.md` in full and treat Section 6 (Canonical TypeScript Contracts, API & SSE Mapping) as a strict, immutable contract.

Your branch is `feat/agent-4-frontend-war-room`.
Rules:
1. Create and modify ONLY files inside `frontend/**`. Do not touch any backend or root files.
2. Design a dark-mode-first, high-density enterprise SRE Incident Command Center (not a chatbot or generic admin template).
3. Implement all routes (`/login`, `/incidents`, `/incidents/:incidentId`, `/topology`, `/knowledge`, `/audit`, `/evaluations`), real-time SSE streaming with `Last-Event-ID` reconnect & `event_id` deduplication, interactive Service Dependency Graph (`@xyflow/react`), live 4-agent investigation board, evidence explorer with contradiction highlights, ranked RCA with explicit heuristic confidence breakdown, RBAC-aware Approve/Reject modals bound to `(action_version, action_parameters_sha256)`, execution & recovery verification stepper, stakeholder comms, knowledge RAG explorer, hash-chained audit timeline, and MTTR evaluation charts (`recharts`).
4. Implement `VITE_USE_MOCKS=true` contract-compliant mock mode so you can build and verify independently before backend integration, and ALWAYS display a prominent non-dismissible `MockModeBanner` when mock mode is active.
5. Verify `npm run build` (`tsc --noEmit`) and `vitest run` pass 100% before finishing.
```
