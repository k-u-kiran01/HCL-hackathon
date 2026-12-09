import { isMockMode } from '../sse/sseClient';
import { mockApi } from '../mocks/mockAdapter';
import { liveApi, type WarRoomApi } from './endpoints';

export function getApiClient(): WarRoomApi {
  return isMockMode() ? mockApi : liveApi;
}

export const api: WarRoomApi = {
  health: () => getApiClient().health(),
  login: (email, password) => getApiClient().login(email, password),
  me: () => getApiClient().me(),

  listServices: () => getApiClient().listServices(),
  getServiceGraph: () => getApiClient().getServiceGraph(),
  createService: (body) => getApiClient().createService(body),
  createServiceDependency: (body) => getApiClient().createServiceDependency(body),

  listScenarios: () => getApiClient().listScenarios(),
  triggerScenario: (scenarioId, body) => getApiClient().triggerScenario(scenarioId, body),

  listIncidents: (params) => getApiClient().listIncidents(params),
  getIncident: (incidentId) => getApiClient().getIncident(incidentId),
  patchIncident: (incidentId, body) => getApiClient().patchIncident(incidentId, body),
  getIncidentEvents: (incidentId) => getApiClient().getIncidentEvents(incidentId),

  getArtifact: (artifactId) => getApiClient().getArtifact(artifactId),
  downloadArtifactContent: (artifactId) => getApiClient().downloadArtifactContent(artifactId),

  triggerInvestigation: (incidentId, body) => getApiClient().triggerInvestigation(incidentId, body),
  listInvestigations: (incidentId) => getApiClient().listInvestigations(incidentId),
  getInvestigation: (runId) => getApiClient().getInvestigation(runId),
  listEvidence: (incidentId, params) => getApiClient().listEvidence(incidentId, params),
  listHypotheses: (incidentId, runId) => getApiClient().listHypotheses(incidentId, runId),

  proposeRemediation: (incidentId, body) => getApiClient().proposeRemediation(incidentId, body),
  listRemediations: (incidentId) => getApiClient().listRemediations(incidentId),
  approveRemediation: (actionId, body) => getApiClient().approveRemediation(actionId, body),
  rejectRemediation: (actionId, body) => getApiClient().rejectRemediation(actionId, body),
  executeRemediation: (actionId, idempotencyKey) =>
    getApiClient().executeRemediation(actionId, idempotencyKey),
  listExecutions: (incidentId) => getApiClient().listExecutions(incidentId),
  listVerifications: (incidentId) => getApiClient().listVerifications(incidentId),

  listCommunications: (incidentId) => getApiClient().listCommunications(incidentId),
  generateCommunication: (incidentId, body) => getApiClient().generateCommunication(incidentId, body),

  listKnowledge: (params) => getApiClient().listKnowledge(params),
  searchKnowledge: (params) => getApiClient().searchKnowledge(params),
  getKnowledgeArticle: (articleId) => getApiClient().getKnowledgeArticle(articleId),
  generatePostmortem: (incidentId) => getApiClient().generatePostmortem(incidentId),

  listAuditLogs: (params) => getApiClient().listAuditLogs(params),
  listIncidentAuditLogs: (incidentId, params) => getApiClient().listIncidentAuditLogs(incidentId, params),

  listEvaluations: (params) => getApiClient().listEvaluations(params),
  runEvaluation: (body) => getApiClient().runEvaluation(body),
  getEvaluationSummary: () => getApiClient().getEvaluationSummary(),
};
