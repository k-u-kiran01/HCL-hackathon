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
export type EvidenceSourceType =
  | 'metric'
  | 'log'
  | 'alert'
  | 'deployment'
  | 'security'
  | 'knowledge_article'
  | 'topology';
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
  | 'proposed'
  | 'pending_approval'
  | 'approved'
  | 'rejected'
  | 'expired'
  | 'executing'
  | 'executed'
  | 'failed'
  | 'rolled_back';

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
  | 'incident.created'
  | 'incident.updated'
  | 'investigation.started'
  | 'agent.started'
  | 'agent.completed'
  | 'agent.failed'
  | 'evidence.discovered'
  | 'rca.generated'
  | 'remediation.proposed'
  | 'approval.requested'
  | 'approval.decided'
  | 'execution.started'
  | 'execution.completed'
  | 'recovery.verified'
  | 'communication.generated'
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

/* ==================== Supporting Request/Response Shapes ==================== */

export interface HealthResponse {
  status: string;
  database?: string;
  chromadb?: string;
}

export interface ServiceGraphResponse {
  nodes: ServiceNode[];
  edges: ServiceEdge[];
}

export interface CreateServiceRequest {
  name: string;
  display_name: string;
  tier: ServiceTier;
  owner_team: string;
  current_version?: string;
  replicas?: number;
}

export interface CreateServiceDependencyRequest {
  source_service_id: string;
  target_service_id: string;
  dependency_type: DependencyType;
  is_critical: boolean;
}

export interface ScenarioDefinition {
  scenario_id: string;
  title: string;
  description: string;
  severity: SeverityLevel;
  primary_service: string;
  expected_action_type: RemediationActionType;
}

export interface TriggerScenarioRequest {
  auto_investigate?: boolean;
}

export interface TriggerScenarioResponse {
  scenario_id: string;
  incident_id: string;
  incident_key: string;
  ingested_events: number;
  investigation_run_id?: string | null;
}

export interface ListIncidentsParams {
  status?: IncidentStatus;
  severity?: SeverityLevel;
  service_id?: string;
  search?: string;
  limit?: number;
  offset?: number;
}

export interface PatchIncidentRequest {
  title?: string;
  severity?: SeverityLevel;
  status?: IncidentStatus;
}

export interface RawArtifactDetail {
  id: string;
  artifact_type: string;
  content_type: string;
  storage_path: string;
  sha256_checksum: string;
  byte_size: number;
  metadata_json: Record<string, unknown>;
  created_at: string;
  content?: string;
}

export interface TriggerInvestigationRequest {
  trigger_reason?: InvestigationTrigger;
  feedback_text?: string | null;
  target_agents?: AgentName[] | null;
}

export interface TriggerInvestigationResponse {
  investigation_run_id: string;
  incident_id: string;
  run_number: number;
  status: InvestigationStatus;
  langgraph_thread_id: string;
}

export interface ListEvidenceParams {
  run_id?: string;
  source_type?: EvidenceSourceType;
  is_contradictory?: boolean;
}

export interface ProposeRemediationRequest {
  hypothesis_id?: string | null;
}

export interface ApproveRemediationRequest {
  action_version: number;
  action_parameters_sha256: string;
  rationale: string;
}

export interface RejectRemediationRequest {
  rationale: string;
  target_agents?: AgentName[] | null;
}

export interface GenerateCommunicationRequest {
  audience: CommAudience;
  channel: CommChannel;
}

export interface KnowledgeSearchResult {
  article: KnowledgeArticle;
  similarity_score: number;
  rerank_score: number;
}

export interface AuditListResponse {
  items: AuditLogEntry[];
  total: number;
  limit: number;
  offset: number;
  chain_valid: boolean;
}

export interface ListAuditParams {
  actor_type?: 'user' | 'agent' | 'system';
  action?: string;
  limit?: number;
  offset?: number;
}

export interface RunEvaluationRequest {
  scenario_id: string;
  mode: EvaluationMode;
}

export interface EvaluationSummaryResponse {
  total_runs: number;
  agent_assisted_avg_mttr_seconds: number;
  manual_baseline_avg_mttr_seconds: number;
  mttr_reduction_pct: number;
  precision_at_1_rate: number;
  avg_rca_match_score: number;
  recovery_success_rate: number;
  by_scenario: Array<{
    scenario_id: string;
    agent_assisted_mttr_seconds: number | null;
    manual_baseline_mttr_seconds: number | null;
    precision_at_1: boolean | null;
    rca_match_score: number | null;
  }>;
}
