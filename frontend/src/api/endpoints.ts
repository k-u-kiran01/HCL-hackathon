import type {
  ApproveRemediationRequest,
  AuditListResponse,
  CreateServiceDependencyRequest,
  CreateServiceRequest,
  EvaluationRun,
  EvaluationSummaryResponse,
  EvidenceItem,
  ExecutionRun,
  GenerateCommunicationRequest,
  HealthResponse,
  HumanApproval,
  Incident,
  InvestigationRun,
  KnowledgeArticle,
  KnowledgeSearchResult,
  ListAuditParams,
  ListEvidenceParams,
  ListIncidentsParams,
  LoginResponse,
  NormalizedEvent,
  PaginatedResponse,
  PatchIncidentRequest,
  ProposeRemediationRequest,
  RawArtifactDetail,
  RecoveryVerification,
  RejectRemediationRequest,
  RemediationAction,
  RootCauseHypothesis,
  RunEvaluationRequest,
  ScenarioDefinition,
  ServiceEdge,
  ServiceGraphResponse,
  ServiceNode,
  StakeholderUpdate,
  TriggerInvestigationRequest,
  TriggerInvestigationResponse,
  TriggerScenarioRequest,
  TriggerScenarioResponse,
  User,
} from '../types/contracts';
import { apiRequest, buildQueryString } from './client';

export interface WarRoomApi {
  health(): Promise<HealthResponse>;
  login(email: string, password: string): Promise<LoginResponse>;
  me(): Promise<User>;

  listServices(): Promise<ServiceNode[]>;
  getServiceGraph(): Promise<ServiceGraphResponse>;
  createService(body: CreateServiceRequest): Promise<ServiceNode>;
  createServiceDependency(body: CreateServiceDependencyRequest): Promise<ServiceEdge>;

  listScenarios(): Promise<ScenarioDefinition[]>;
  triggerScenario(scenarioId: string, body?: TriggerScenarioRequest): Promise<TriggerScenarioResponse>;

  listIncidents(params?: ListIncidentsParams): Promise<PaginatedResponse<Incident>>;
  getIncident(incidentId: string): Promise<Incident>;
  patchIncident(incidentId: string, body: PatchIncidentRequest): Promise<Incident>;
  getIncidentEvents(incidentId: string): Promise<NormalizedEvent[]>;

  getArtifact(artifactId: string): Promise<RawArtifactDetail>;
  downloadArtifactContent(artifactId: string): Promise<string>;

  triggerInvestigation(
    incidentId: string,
    body: TriggerInvestigationRequest,
  ): Promise<TriggerInvestigationResponse>;
  listInvestigations(incidentId: string): Promise<InvestigationRun[]>;
  getInvestigation(runId: string): Promise<InvestigationRun>;
  listEvidence(incidentId: string, params?: ListEvidenceParams): Promise<EvidenceItem[]>;
  listHypotheses(incidentId: string, runId?: string): Promise<RootCauseHypothesis[]>;

  proposeRemediation(incidentId: string, body?: ProposeRemediationRequest): Promise<RemediationAction[]>;
  listRemediations(incidentId: string): Promise<RemediationAction[]>;
  approveRemediation(actionId: string, body: ApproveRemediationRequest): Promise<HumanApproval>;
  rejectRemediation(actionId: string, body: RejectRemediationRequest): Promise<HumanApproval>;
  executeRemediation(actionId: string, idempotencyKey: string): Promise<ExecutionRun>;
  listExecutions(incidentId: string): Promise<ExecutionRun[]>;
  listVerifications(incidentId: string): Promise<RecoveryVerification[]>;

  listCommunications(incidentId: string): Promise<StakeholderUpdate[]>;
  generateCommunication(
    incidentId: string,
    body: GenerateCommunicationRequest,
  ): Promise<StakeholderUpdate>;

  listKnowledge(params?: { limit?: number; offset?: number }): Promise<PaginatedResponse<KnowledgeArticle>>;
  searchKnowledge(params: {
    q: string;
    service?: string;
    top_k?: number;
  }): Promise<KnowledgeSearchResult[]>;
  getKnowledgeArticle(articleId: string): Promise<KnowledgeArticle>;
  generatePostmortem(incidentId: string): Promise<KnowledgeArticle>;

  listAuditLogs(params?: ListAuditParams): Promise<AuditListResponse>;
  listIncidentAuditLogs(incidentId: string, params?: ListAuditParams): Promise<AuditListResponse>;

  listEvaluations(params?: { scenario_id?: string; limit?: number; offset?: number }): Promise<PaginatedResponse<EvaluationRun>>;
  runEvaluation(body: RunEvaluationRequest): Promise<EvaluationRun>;
  getEvaluationSummary(): Promise<EvaluationSummaryResponse>;
}

export const liveApi: WarRoomApi = {
  health: () => apiRequest<HealthResponse>('/health', { skipAuthRedirect: true }),

  login: (email, password) =>
    apiRequest<LoginResponse>('/api/v1/auth/login', {
      method: 'POST',
      body: { email, password },
      skipAuthRedirect: true,
    }),

  me: () => apiRequest<User>('/api/v1/auth/me'),

  listServices: () => apiRequest<ServiceNode[]>('/api/v1/services'),

  getServiceGraph: () => apiRequest<ServiceGraphResponse>('/api/v1/services/graph'),

  createService: (body) =>
    apiRequest<ServiceNode>('/api/v1/services', { method: 'POST', body }),

  createServiceDependency: (body) =>
    apiRequest<ServiceEdge>('/api/v1/services/dependencies', { method: 'POST', body }),

  listScenarios: () => apiRequest<ScenarioDefinition[]>('/api/v1/scenarios'),

  triggerScenario: (scenarioId, body = { auto_investigate: true }) =>
    apiRequest<TriggerScenarioResponse>(`/api/v1/scenarios/${encodeURIComponent(scenarioId)}/trigger`, {
      method: 'POST',
      body,
    }),

  listIncidents: (params) =>
    apiRequest<PaginatedResponse<Incident>>(
      `/api/v1/incidents${buildQueryString(params as Record<string, string | number | boolean | undefined>)}`,
    ),

  getIncident: (incidentId) =>
    apiRequest<Incident>(`/api/v1/incidents/${encodeURIComponent(incidentId)}`),

  patchIncident: (incidentId, body) =>
    apiRequest<Incident>(`/api/v1/incidents/${encodeURIComponent(incidentId)}`, {
      method: 'PATCH',
      body,
    }),

  getIncidentEvents: (incidentId) =>
    apiRequest<NormalizedEvent[]>(`/api/v1/incidents/${encodeURIComponent(incidentId)}/events`),

  getArtifact: (artifactId) =>
    apiRequest<RawArtifactDetail>(`/api/v1/artifacts/${encodeURIComponent(artifactId)}`),

  downloadArtifactContent: (artifactId) =>
    apiRequest<string>(`/api/v1/artifacts/${encodeURIComponent(artifactId)}?download=true`, {
      responseType: 'text',
    }),

  triggerInvestigation: (incidentId, body) =>
    apiRequest<TriggerInvestigationResponse>(
      `/api/v1/incidents/${encodeURIComponent(incidentId)}/investigations`,
      { method: 'POST', body },
    ),

  listInvestigations: (incidentId) =>
    apiRequest<InvestigationRun[]>(
      `/api/v1/incidents/${encodeURIComponent(incidentId)}/investigations`,
    ),

  getInvestigation: (runId) =>
    apiRequest<InvestigationRun>(`/api/v1/investigations/${encodeURIComponent(runId)}`),

  listEvidence: (incidentId, params) =>
    apiRequest<EvidenceItem[]>(
      `/api/v1/incidents/${encodeURIComponent(incidentId)}/evidence${buildQueryString(
        params as Record<string, string | number | boolean | undefined>,
      )}`,
    ),

  listHypotheses: (incidentId, runId) =>
    apiRequest<RootCauseHypothesis[]>(
      `/api/v1/incidents/${encodeURIComponent(incidentId)}/hypotheses${buildQueryString({
        run_id: runId,
      })}`,
    ),

  proposeRemediation: (incidentId, body = {}) =>
    apiRequest<RemediationAction[]>(
      `/api/v1/incidents/${encodeURIComponent(incidentId)}/remediations/propose`,
      { method: 'POST', body },
    ),

  listRemediations: (incidentId) =>
    apiRequest<RemediationAction[]>(
      `/api/v1/incidents/${encodeURIComponent(incidentId)}/remediations`,
    ),

  approveRemediation: (actionId, body) =>
    apiRequest<HumanApproval>(`/api/v1/remediations/${encodeURIComponent(actionId)}/approve`, {
      method: 'POST',
      body,
    }),

  rejectRemediation: (actionId, body) =>
    apiRequest<HumanApproval>(`/api/v1/remediations/${encodeURIComponent(actionId)}/reject`, {
      method: 'POST',
      body,
    }),

  executeRemediation: (actionId, idempotencyKey) =>
    apiRequest<ExecutionRun>(`/api/v1/remediations/${encodeURIComponent(actionId)}/execute`, {
      method: 'POST',
      headers: { 'Idempotency-Key': idempotencyKey },
      body: { idempotency_key: idempotencyKey },
    }),

  listExecutions: (incidentId) =>
    apiRequest<ExecutionRun[]>(`/api/v1/incidents/${encodeURIComponent(incidentId)}/executions`),

  listVerifications: (incidentId) =>
    apiRequest<RecoveryVerification[]>(
      `/api/v1/incidents/${encodeURIComponent(incidentId)}/verifications`,
    ),

  listCommunications: (incidentId) =>
    apiRequest<StakeholderUpdate[]>(
      `/api/v1/incidents/${encodeURIComponent(incidentId)}/communications`,
    ),

  generateCommunication: (incidentId, body) =>
    apiRequest<StakeholderUpdate>(
      `/api/v1/incidents/${encodeURIComponent(incidentId)}/communications/generate`,
      { method: 'POST', body },
    ),

  listKnowledge: (params) =>
    apiRequest<PaginatedResponse<KnowledgeArticle>>(
      `/api/v1/knowledge${buildQueryString(params)}`,
    ),

  searchKnowledge: (params) =>
    apiRequest<KnowledgeSearchResult[]>(
      `/api/v1/knowledge/search${buildQueryString(params)}`,
    ),

  getKnowledgeArticle: (articleId) =>
    apiRequest<KnowledgeArticle>(`/api/v1/knowledge/${encodeURIComponent(articleId)}`),

  generatePostmortem: (incidentId) =>
    apiRequest<KnowledgeArticle>(
      `/api/v1/incidents/${encodeURIComponent(incidentId)}/postmortem`,
      { method: 'POST' },
    ),

  listAuditLogs: (params) =>
    apiRequest<AuditListResponse>(
      `/api/v1/audit${buildQueryString(params as Record<string, string | number | boolean | undefined>)}`,
    ),

  listIncidentAuditLogs: (incidentId, params) =>
    apiRequest<AuditListResponse>(
      `/api/v1/incidents/${encodeURIComponent(incidentId)}/audit${buildQueryString(
        params as Record<string, string | number | boolean | undefined>,
      )}`,
    ),

  listEvaluations: (params) =>
    apiRequest<PaginatedResponse<EvaluationRun>>(
      `/api/v1/evaluations${buildQueryString(params)}`,
    ),

  runEvaluation: (body) =>
    apiRequest<EvaluationRun>('/api/v1/evaluations/run', { method: 'POST', body }),

  getEvaluationSummary: () =>
    apiRequest<EvaluationSummaryResponse>('/api/v1/evaluations/summary'),
};
