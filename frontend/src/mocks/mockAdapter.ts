import { ApiClientError } from '../api/client';
import type { WarRoomApi } from '../api/endpoints';
import { emitMockSseEvent } from '../sse/sseClient';
import { useAuthStore } from '../store/authStore';
import type {
  AgentFinding,
  AgentName,
  ApproveRemediationRequest,
  AuditLogEntry,
  EvaluationRun,
  EvaluationSummaryResponse,
  EvidenceItem,
  ExecutionRun,
  GenerateCommunicationRequest,
  HumanApproval,
  Incident,
  InvestigationRun,
  KnowledgeArticle,
  KnowledgeSearchResult,
  ListAuditParams,
  ListEvidenceParams,
  ListIncidentsParams,
  NormalizedEvent,
  PatchIncidentRequest,
  ProposeRemediationRequest,
  RawArtifactDetail,
  RecoveryVerification,
  RejectRemediationRequest,
  RemediationAction,
  RemediationActionType,
  RootCauseHypothesis,
  RunEvaluationRequest,
  ScenarioDefinition,
  ServiceEdge,
  ServiceNode,
  SSEEventType,
  StakeholderUpdate,
  TriggerInvestigationRequest,
  TriggerScenarioRequest,
  UserRole,
} from '../types/contracts';
import {
  INITIAL_ARTIFACTS,
  INITIAL_AUDIT_LOGS,
  INITIAL_COMMS,
  INITIAL_EVALUATIONS,
  INITIAL_EVIDENCE,
  INITIAL_HYPOTHESES,
  INITIAL_INCIDENTS,
  INITIAL_INVESTIGATIONS,
  INITIAL_KNOWLEDGE_ARTICLES,
  INITIAL_REMEDIATIONS,
  INITIAL_EVENTS,
  SCENARIO_DEFINITIONS,
  SEED_EDGES,
  SEED_SERVICES,
  SEED_USERS,
} from './mockData';

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function fakeSha256(input: string): string {
  let h1 = 0xdeadbeef ^ input.length;
  let h2 = 0x41c6ce57 ^ input.length;
  for (let i = 0; i < input.length; i += 1) {
    const ch = input.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761);
    h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  const part1 = (h1 >>> 0).toString(16).padStart(8, '0');
  const part2 = (h2 >>> 0).toString(16).padStart(8, '0');
  return (part1 + part2).repeat(4);
}

function canonicalParamsSha256(parameters: Record<string, unknown>): string {
  const sortedKeys = Object.keys(parameters).sort();
  const canonical: Record<string, unknown> = {};
  for (const k of sortedKeys) {
    canonical[k] = parameters[k];
  }
  return fakeSha256(JSON.stringify(canonical));
}

function uid(prefix: string): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}-${crypto.randomUUID().slice(0, 8)}`;
  }
  return `${prefix}-${Math.random().toString(36).slice(2, 10)}`;
}

class MockWarRoomStore {
  services: ServiceNode[] = clone(SEED_SERVICES);
  edges: ServiceEdge[] = clone(SEED_EDGES);
  incidents: Incident[] = clone(INITIAL_INCIDENTS);
  eventsByIncident: Record<string, NormalizedEvent[]> = clone(INITIAL_EVENTS);
  artifacts: Record<string, RawArtifactDetail> = clone(INITIAL_ARTIFACTS);
  investigationsByIncident: Record<string, InvestigationRun[]> = clone(INITIAL_INVESTIGATIONS);
  evidenceByIncident: Record<string, EvidenceItem[]> = clone(INITIAL_EVIDENCE);
  hypothesesByIncident: Record<string, RootCauseHypothesis[]> = clone(INITIAL_HYPOTHESES);
  remediationsByIncident: Record<string, RemediationAction[]> = clone(INITIAL_REMEDIATIONS);
  executionsByIncident: Record<string, ExecutionRun[]> = {};
  verificationsByIncident: Record<string, RecoveryVerification[]> = {};
  commsByIncident: Record<string, StakeholderUpdate[]> = clone(INITIAL_COMMS);
  knowledgeArticles: KnowledgeArticle[] = clone(INITIAL_KNOWLEDGE_ARTICLES);
  auditLogs: AuditLogEntry[] = clone(INITIAL_AUDIT_LOGS);
  evaluations: EvaluationRun[] = clone(INITIAL_EVALUATIONS);
  seqByIncident: Record<string, number> = {};
  incidentSeq = 2;

  requireUser(allowedRoles?: UserRole[]) {
    const user = useAuthStore.getState().user;
    if (!user) {
      throw new ApiClientError(401, 'UNAUTHORIZED', 'Authentication required.');
    }
    if (allowedRoles && !allowedRoles.includes(user.role)) {
      throw new ApiClientError(
        403,
        'FORBIDDEN',
        `Requires one of roles: ${allowedRoles.join(', ')}. Current role: ${user.role}.`,
      );
    }
    return user;
  }

  emitEvent(
    incidentId: string,
    eventType: SSEEventType,
    payload: Record<string, unknown>,
    actor = 'system',
  ): void {
    const seq = (this.seqByIncident[incidentId] ?? 10) + 1;
    this.seqByIncident[incidentId] = seq;
    emitMockSseEvent({
      event_id: `${incidentId}:${seq}`,
      event_type: eventType,
      incident_id: incidentId,
      sequence_no: seq,
      timestamp: new Date().toISOString(),
      actor,
      payload,
    });
  }

  appendAudit(
    incidentId: string | null,
    actorType: 'user' | 'agent' | 'system',
    actorId: string,
    action: string,
    resourceType: string,
    resourceId: string,
    details: Record<string, unknown>,
  ): void {
    const prevHash =
      this.auditLogs.length > 0
        ? this.auditLogs[this.auditLogs.length - 1].entry_hash
        : '0'.repeat(64);
    const createdAt = new Date().toISOString();
    const entryHash = fakeSha256(
      `${prevHash}|${actorType}|${actorId}|${action}|${resourceType}|${resourceId}|${JSON.stringify(details)}|${createdAt}`,
    );
    this.auditLogs.push({
      id: uid('aud'),
      incident_id: incidentId,
      actor_type: actorType,
      actor_id: actorId,
      action,
      resource_type: resourceType,
      resource_id: resourceId,
      details_json: details,
      prev_hash: prevHash,
      entry_hash: entryHash,
      created_at: createdAt,
    });
  }

  findAction(actionId: string): { incident: Incident; action: RemediationAction } {
    for (const incident of this.incidents) {
      const list = this.remediationsByIncident[incident.id] ?? [];
      const found = list.find((a) => a.id === actionId);
      if (found) {
        return { incident, action: found };
      }
    }
    throw new ApiClientError(404, 'NOT_FOUND', `Remediation action ${actionId} not found.`);
  }
}

const store = new MockWarRoomStore();

function buildScenarioArtifactsAndEvents(scenarioId: string, incidentId: string): {
  title: string;
  summary: string;
  primaryServiceId: string;
  primaryServiceName: string;
  correlationKey: string;
  events: NormalizedEvent[];
} {
  const now = Date.now();
  if (scenarioId === 'SCN-02') {
    const art1 = uid('art');
    store.artifacts[art1] = {
      id: art1,
      artifact_type: 'metric_snapshot',
      content_type: 'application/json',
      storage_path: `/app/data/artifacts/2026/12/09/${art1}.json`,
      sha256_checksum: fakeSha256(art1),
      byte_size: 380,
      metadata_json: { service: 'payment-gateway-proxy' },
      created_at: new Date(now).toISOString(),
      content: JSON.stringify(
        { service: 'payment-gateway-proxy', p99_latency_ms: 11800, baseline_ms: 180, circuit_breaker: false },
        null,
        2,
      ),
    };
    return {
      title: 'Payment Proxy Latency Storm & Cascading Order Service Saturation',
      summary: 'payment-gateway-proxy upstream p99 jumped to 11.8s with circuit breaker disabled, exhausting order-service threads and causing 503s on api-gateway.',
      primaryServiceId: 'svc-payment-proxy',
      primaryServiceName: 'payment-gateway-proxy',
      correlationKey: 'payment-gateway-proxy:UpstreamTimeoutStorm',
      events: [
        {
          id: uid('evt'),
          source_type: 'metric',
          source_system: 'prometheus',
          event_type: 'upstream_latency_spike',
          service_id: 'svc-payment-proxy',
          service_name: 'payment-gateway-proxy',
          severity: 'sev1',
          occurred_at: new Date(now - 45_000).toISOString(),
          trace_id: 'tr-scn02-881',
          deployment_id: null,
          error_signature: 'UpstreamLatencyP99Exceeded',
          message: 'payment-gateway-proxy p99 latency spiked 180ms -> 11,800ms',
          payload_json: { p99_ms: 11800, baseline_ms: 180 },
          raw_artifact_id: art1,
          correlation_reason: 'new_incident_seed',
          correlation_score: 1.0,
        },
        {
          id: uid('evt'),
          source_type: 'log',
          source_system: 'loki',
          event_type: 'thread_pool_exhausted',
          service_id: 'svc-order-service',
          service_name: 'order-service',
          severity: 'sev1',
          occurred_at: new Date(now - 25_000).toISOString(),
          trace_id: 'tr-scn02-881',
          deployment_id: null,
          error_signature: 'ThreadPoolExhausted',
          message: 'order-service worker thread pool 100% saturated waiting on payment-gateway-proxy',
          payload_json: { active_threads: 200, max_threads: 200 },
          raw_artifact_id: art1,
          correlation_reason: 'trace_id_match',
          correlation_score: 0.94,
        },
        {
          id: uid('evt'),
          source_type: 'alert',
          source_system: 'prometheus',
          event_type: 'http_503_surge',
          service_id: 'svc-api-gateway',
          service_name: 'api-gateway',
          severity: 'sev1',
          occurred_at: new Date(now - 10_000).toISOString(),
          trace_id: 'tr-scn02-881',
          deployment_id: null,
          error_signature: 'ServiceUnavailable:503',
          message: 'api-gateway 503 surge on /orders (28.4% failure rate)',
          payload_json: { route: '/orders', error_rate_pct: 28.4 },
          raw_artifact_id: null,
          correlation_reason: 'dependency_hop_1',
          correlation_score: 0.88,
        },
        {
          id: uid('evt'),
          source_type: 'metric',
          source_system: 'prometheus',
          event_type: 'backup_cpu_blip',
          service_id: 'svc-analytics-worker',
          service_name: 'analytics-worker',
          severity: 'sev4',
          occurred_at: new Date(now - 30_000).toISOString(),
          trace_id: null,
          deployment_id: null,
          error_signature: 'NightlyBackupCPU',
          message: 'Scheduled nightly backup CPU blip (78%) on analytics-worker',
          payload_json: { cpu_pct: 78 },
          raw_artifact_id: null,
          correlation_reason: 'temporal_proximity',
          correlation_score: 0.45,
        },
      ],
    };
  }

  if (scenarioId === 'SCN-03') {
    const art1 = uid('art');
    store.artifacts[art1] = {
      id: art1,
      artifact_type: 'raw_log',
      content_type: 'text/plain',
      storage_path: `/app/data/artifacts/2026/12/09/${art1}.log`,
      sha256_checksum: fakeSha256(art1),
      byte_size: 320,
      metadata_json: { service: 'inventory-service' },
      created_at: new Date(now).toISOString(),
      content: 'Kubernetes Event: Pod inventory-service-7f9b OOMKilled (Exit Code 137) after cfg-inv-cache-ttl-9999',
    };
    return {
      title: 'Inventory Service Heap Exhaustion & OOMKill Restart Loop',
      summary: 'Config change cfg-inv-cache-ttl-9999 disabled LRU eviction in inventory-service, causing RSS memory growth to 98% and OOMKill exit 137.',
      primaryServiceId: 'svc-inventory-service',
      primaryServiceName: 'inventory-service',
      correlationKey: 'inventory-service:OOMKilled:137',
      events: [
        {
          id: uid('evt'),
          source_type: 'deployment',
          source_system: 'argocd',
          event_type: 'config_changed',
          service_id: 'svc-inventory-service',
          service_name: 'inventory-service',
          severity: 'sev3',
          occurred_at: new Date(now - 55_000).toISOString(),
          trace_id: null,
          deployment_id: 'cfg-inv-cache-ttl-9999',
          error_signature: null,
          message: 'Applied config cfg-inv-cache-ttl-9999 (lru_eviction=false, ttl=9999)',
          payload_json: { config_id: 'cfg-inv-cache-ttl-9999', lru_eviction: false },
          raw_artifact_id: art1,
          correlation_reason: 'deployment_window_match',
          correlation_score: 0.91,
        },
        {
          id: uid('evt'),
          source_type: 'metric',
          source_system: 'prometheus',
          event_type: 'memory_saturation',
          service_id: 'svc-inventory-service',
          service_name: 'inventory-service',
          severity: 'sev1',
          occurred_at: new Date(now - 25_000).toISOString(),
          trace_id: null,
          deployment_id: 'cfg-inv-cache-ttl-9999',
          error_signature: 'HeapMemoryExhausted',
          message: 'inventory-service RSS memory climbed 45% -> 98% with GC thrashing',
          payload_json: { memory_pct: 98, baseline_pct: 45 },
          raw_artifact_id: art1,
          correlation_reason: 'same_service_temporal',
          correlation_score: 0.95,
        },
        {
          id: uid('evt'),
          source_type: 'alert',
          source_system: 'kubernetes',
          event_type: 'pod_oom_killed',
          service_id: 'svc-inventory-service',
          service_name: 'inventory-service',
          severity: 'sev1',
          occurred_at: new Date(now - 5_000).toISOString(),
          trace_id: null,
          deployment_id: 'cfg-inv-cache-ttl-9999',
          error_signature: 'OOMKilled:Exit137',
          message: 'Container inventory-service OOMKilled (exit 137) — CrashLoopBackOff',
          payload_json: { exit_code: 137, restarts: 4 },
          raw_artifact_id: art1,
          correlation_reason: 'new_incident_seed',
          correlation_score: 1.0,
        },
      ],
    };
  }

  if (scenarioId === 'SCN-04') {
    const art1 = uid('art');
    store.artifacts[art1] = {
      id: art1,
      artifact_type: 'security_trace',
      content_type: 'application/json',
      storage_path: `/app/data/artifacts/2026/12/09/${art1}.json`,
      sha256_checksum: fakeSha256(art1),
      byte_size: 410,
      metadata_json: { service: 'auth-service', cidr: '198.51.100.0/24' },
      created_at: new Date(now).toISOString(),
      content: JSON.stringify(
        { source_cidr: '198.51.100.0/24', endpoint: '/oauth/token', failed_per_min: 4800, fail_ratio: 0.991 },
        null,
        2,
      ),
    };
    return {
      title: 'Credential-Stuffing Attack & Auth Service CPU Saturation',
      summary: 'Rotating credential-stuffing traffic from 198.51.100.0/24 targeting /oauth/token (4,800 fails/min, 99.1% fail ratio) saturated bcrypt CPU.',
      primaryServiceId: 'svc-auth-service',
      primaryServiceName: 'auth-service',
      correlationKey: 'auth-service:BruteForceAuthSpike',
      events: [
        {
          id: uid('evt'),
          source_type: 'security',
          source_system: 'waf',
          event_type: 'BruteForceAuthSpike',
          service_id: 'svc-auth-service',
          service_name: 'auth-service',
          severity: 'sev1',
          occurred_at: new Date(now - 35_000).toISOString(),
          trace_id: 'tr-sec-4041',
          deployment_id: null,
          error_signature: 'WAF:CredentialStuffing:198.51.100.0/24',
          message: 'WAF anomaly BruteForceAuthSpike from CIDR 198.51.100.0/24 (4,800 failed logins/min, 99.1% failure ratio)',
          payload_json: { cidr: '198.51.100.0/24', failed_per_min: 4800, failure_ratio: 0.991 },
          raw_artifact_id: art1,
          correlation_reason: 'new_incident_seed',
          correlation_score: 1.0,
        },
        {
          id: uid('evt'),
          source_type: 'metric',
          source_system: 'prometheus',
          event_type: 'cpu_saturation',
          service_id: 'svc-auth-service',
          service_name: 'auth-service',
          severity: 'sev1',
          occurred_at: new Date(now - 20_000).toISOString(),
          trace_id: 'tr-sec-4041',
          deployment_id: null,
          error_signature: 'BcryptCPUSaturation',
          message: 'auth-service CPU at 96%, /oauth/token p95 latency 4,200ms',
          payload_json: { cpu_pct: 96, p95_ms: 4200 },
          raw_artifact_id: art1,
          correlation_reason: 'trace_id_match',
          correlation_score: 0.95,
        },
        {
          id: uid('evt'),
          source_type: 'alert',
          source_system: 'edge-gateway',
          event_type: 'http_401_429_spike',
          service_id: 'svc-api-gateway',
          service_name: 'api-gateway',
          severity: 'sev2',
          occurred_at: new Date(now - 8_000).toISOString(),
          trace_id: 'tr-sec-4041',
          deployment_id: null,
          error_signature: 'AuthRateSpike:401',
          message: 'api-gateway 401/429 surge on /oauth/token',
          payload_json: { status_401_pct: 64.2 },
          raw_artifact_id: null,
          correlation_reason: 'dependency_hop_1',
          correlation_score: 0.87,
        },
      ],
    };
  }

  // Default SCN-01 or SCN-01-R
  const isRecurrence = scenarioId === 'SCN-01-R';
  const depId = isRecurrence ? 'dep-checkout-v2.15.0' : 'dep-checkout-v2.14.0';
  const version = isRecurrence ? 'v2.15.0' : 'v2.14.0';
  const art1 = uid('art');
  store.artifacts[art1] = {
    id: art1,
    artifact_type: 'raw_log',
    content_type: 'text/plain',
    storage_path: `/app/data/artifacts/2026/12/09/${art1}.log`,
    sha256_checksum: fakeSha256(art1),
    byte_size: 480,
    metadata_json: { service: 'checkout-service', deployment_id: depId },
    created_at: new Date(now).toISOString(),
    content: `ERROR [checkout-service ${version}] SQLAlchemyTimeoutError: QueuePool limit 50/50 exhausted (142 waiting) after ${depId}`,
  };

  return {
    title: isRecurrence
      ? 'Recurrence: Checkout v2.15.0 DB Connection Pool Exhaustion'
      : 'Checkout 504 Surge & Orders DB Connection Pool Exhaustion',
    summary: `Deployment ${depId} exhausted orders-db connection pool (50/50 active, 142 waiting), triggering 504s at api-gateway.`,
    primaryServiceId: 'svc-checkout-service',
    primaryServiceName: 'checkout-service',
    correlationKey: `checkout-service:QueuePoolLimitReached:${incidentId.slice(-4)}`,
    events: [
      {
        id: uid('evt'),
        source_type: 'deployment',
        source_system: 'github_actions',
        event_type: 'deployment_completed',
        service_id: 'svc-checkout-service',
        service_name: 'checkout-service',
        severity: 'sev3',
        occurred_at: new Date(now - 60_000).toISOString(),
        trace_id: null,
        deployment_id: depId,
        error_signature: null,
        message: `Deployed checkout-service ${version}`,
        payload_json: { version, deployment_id: depId },
        raw_artifact_id: art1,
        correlation_reason: 'deployment_window_match',
        correlation_score: 0.92,
      },
      {
        id: uid('evt'),
        source_type: 'alert',
        source_system: 'prometheus',
        event_type: 'db_pool_exhausted',
        service_id: 'svc-checkout-service',
        service_name: 'checkout-service',
        severity: 'sev1',
        occurred_at: new Date(now - 15_000).toISOString(),
        trace_id: `tr-${incidentId.slice(-5)}`,
        deployment_id: depId,
        error_signature: 'SQLAlchemyTimeoutError:QueuePoolLimitReached',
        message: 'Connection pool exhausted: 50/50 active connections, 142 waiting',
        payload_json: { active_connections: 50, max_connections: 50, wait_queue: 142 },
        raw_artifact_id: art1,
        correlation_reason: 'new_incident_seed',
        correlation_score: 1.0,
      },
      {
        id: uid('evt'),
        source_type: 'alert',
        source_system: 'cdn-edge',
        event_type: 'cdn_404_blip',
        service_id: 'svc-catalog-service',
        service_name: 'catalog-service',
        severity: 'sev3',
        occurred_at: new Date(now - 20_000).toISOString(),
        trace_id: null,
        deployment_id: null,
        error_signature: 'CDNStaticAsset404',
        message: 'Unrelated catalog-service CDN 404 blip on static promo banner',
        payload_json: { status: 404 },
        raw_artifact_id: null,
        correlation_reason: 'dependency_hop_2',
        correlation_score: 0.45,
      },
    ],
  };
}

function populateInvestigationResults(
  incident: Incident,
  run: InvestigationRun,
  targetAgents: AgentName[],
  feedbackText: string | null,
): void {
  const events = store.eventsByIncident[incident.id] ?? [];
  const primaryEvt = events.find((e) => e.severity === 'sev1') ?? events[0];
  const distractorEvt = events.find((e) => e.service_name === 'catalog-service' || e.service_name === 'analytics-worker');
  const scenarioId = incident.scenario_id ?? 'SCN-01';

  const priorArticle = store.knowledgeArticles.find(
    (ka) => ka.affected_services_json.includes(incident.primary_service_name ?? '') || ka.incident_id !== null,
  );

  const findings: AgentFinding[] = targetAgents.map((agentName) => {
    const base = {
      id: uid('af'),
      investigation_run_id: run.id,
      agent_name: agentName,
      status: 'completed' as const,
      relevant_services_json: [incident.primary_service_name ?? 'checkout-service'],
      limitations_json: feedbackText ? [`Re-evaluated with engineer feedback: "${feedbackText}"`] : [],
      follow_up_checks_json: ['Verify recovery telemetry after remediation execution'],
      latency_ms: 850 + Math.floor(Math.random() * 650),
      token_usage_json: { prompt_tokens: 740, completion_tokens: 210 },
      created_at: new Date().toISOString(),
    };

    if (agentName === 'monitoring_agent') {
      return {
        ...base,
        summary:
          scenarioId === 'SCN-04'
            ? 'auth-service CPU surged to 96% and /oauth/token p95 reached 4,200ms.'
            : `Detected severe resource saturation on ${incident.primary_service_name ?? 'primary service'} aligned with incident onset.`,
        confidence: 0.9,
        findings_json: {
          anomalous_metrics: [
            {
              service: incident.primary_service_name ?? 'checkout-service',
              metric: scenarioId === 'SCN-03' ? 'memory_rss_pct' : scenarioId === 'SCN-04' ? 'cpu_pct' : 'saturation_pct',
              baseline: 18,
              observed: 98,
              delta_pct: 444,
            },
          ],
        },
      };
    }

    if (agentName === 'log_analysis_agent') {
      return {
        ...base,
        summary: `Clustered primary error signature ${primaryEvt?.error_signature ?? 'ServiceFault'} across correlated traces.${
          distractorEvt ? ` Dismissed ${distractorEvt.service_name} blip as distractor.` : ''
        }`,
        confidence: 0.87,
        findings_json: {
          error_clusters: [
            {
              signature: primaryEvt?.error_signature ?? 'RuntimeTimeout',
              count: 96,
              first_seen: primaryEvt?.occurred_at ?? new Date().toISOString(),
              sample_trace_id: primaryEvt?.trace_id ?? null,
            },
          ],
          red_herrings_dismissed: distractorEvt
            ? [{ event_id: distractorEvt.id, reason: 'Unrelated low-severity background noise.' }]
            : [],
        },
      };
    }

    if (agentName === 'security_agent') {
      const isSec = scenarioId === 'SCN-04';
      return {
        ...base,
        summary: isSec
          ? 'Identified coordinated credential-stuffing attack from 198.51.100.0/24 (99.1% auth failure ratio).'
          : 'No WAF anomaly, suspicious CIDR burst, or credential-stuffing signal detected.',
        confidence: isSec ? 0.95 : 0.82,
        findings_json: {
          threat_detected: isSec,
          attack_vector: isSec ? 'credential_stuffing' : null,
          suspicious_cidrs: isSec ? ['198.51.100.0/24'] : [],
          auth_failure_ratio: isSec ? 0.991 : 0.01,
          affected_endpoints: isSec ? ['/oauth/token'] : [],
        },
      };
    }

    return {
      ...base,
      summary: priorArticle
        ? `Matched historical knowledge article "${priorArticle.title}" (rerank 0.91) with verified prior resolution.`
        : 'Retrieved baseline service runbook from ChromaDB.',
      confidence: priorArticle ? 0.89 : 0.72,
      findings_json: {
        matched_articles: priorArticle
          ? [
              {
                article_id: priorArticle.id,
                title: priorArticle.title,
                similarity_score: 0.88,
                rerank_score: 0.91,
                prior_resolution: priorArticle.resolution_summary,
              },
            ]
          : [],
      },
    };
  });

  run.agent_findings = findings;
  run.status = 'completed';
  run.completed_at = new Date().toISOString();

  const evidenceList: EvidenceItem[] = [];
  if (primaryEvt) {
    evidenceList.push({
      id: uid('ev'),
      incident_id: incident.id,
      investigation_run_id: run.id,
      discovered_by_agent: scenarioId === 'SCN-04' ? 'security_agent' : 'log_analysis_agent',
      source_type: primaryEvt.source_type === 'trace' ? 'log' : primaryEvt.source_type,
      source_ref_id: primaryEvt.id,
      raw_artifact_id: primaryEvt.raw_artifact_id,
      title: `Primary signal: ${primaryEvt.event_type} on ${primaryEvt.service_name}`,
      excerpt: primaryEvt.message,
      metadata_json: primaryEvt.payload_json,
      relevance_score: 0.96,
      is_contradictory: false,
      created_at: new Date().toISOString(),
    });
  }
  for (const evt of events.filter((e) => e.id !== primaryEvt?.id && e.id !== distractorEvt?.id)) {
    evidenceList.push({
      id: uid('ev'),
      incident_id: incident.id,
      investigation_run_id: run.id,
      discovered_by_agent: 'monitoring_agent',
      source_type: evt.source_type === 'trace' ? 'log' : evt.source_type,
      source_ref_id: evt.id,
      raw_artifact_id: evt.raw_artifact_id,
      title: `Corroborating ${evt.source_type}: ${evt.service_name}`,
      excerpt: evt.message,
      metadata_json: evt.payload_json,
      relevance_score: 0.89,
      is_contradictory: false,
      created_at: new Date().toISOString(),
    });
  }
  if (priorArticle) {
    evidenceList.push({
      id: uid('ev'),
      incident_id: incident.id,
      investigation_run_id: run.id,
      discovered_by_agent: 'knowledge_retrieval_agent',
      source_type: 'knowledge_article',
      source_ref_id: priorArticle.id,
      raw_artifact_id: priorArticle.raw_artifact_id,
      title: `RAG Match: ${priorArticle.title}`,
      excerpt: priorArticle.resolution_summary,
      metadata_json: { article_id: priorArticle.id },
      relevance_score: 0.88,
      is_contradictory: false,
      created_at: new Date().toISOString(),
    });
  }
  if (distractorEvt) {
    evidenceList.push({
      id: uid('ev'),
      incident_id: incident.id,
      investigation_run_id: run.id,
      discovered_by_agent: 'log_analysis_agent',
      source_type: distractorEvt.source_type === 'trace' ? 'log' : distractorEvt.source_type,
      source_ref_id: distractorEvt.id,
      raw_artifact_id: distractorEvt.raw_artifact_id,
      title: `Contradictory/Distractor: ${distractorEvt.service_name}`,
      excerpt: distractorEvt.message,
      metadata_json: { distractor: true },
      relevance_score: 0.22,
      is_contradictory: true,
      created_at: new Date().toISOString(),
    });
  }

  store.evidenceByIncident[incident.id] = evidenceList;

  const supIds = evidenceList.filter((e) => !e.is_contradictory).map((e) => e.id);
  const contraIds = evidenceList.filter((e) => e.is_contradictory).map((e) => e.id);

  const rcaTitles: Record<string, { title: string; desc: string }> = {
    'SCN-02': {
      title: 'Upstream payment-gateway-proxy timeout storm without circuit breaker saturated order-service',
      desc: '11.8s upstream latency on payment-gateway-proxy held order-service worker threads until saturation, cascading 503s to api-gateway.',
    },
    'SCN-03': {
      title: 'Config cfg-inv-cache-ttl-9999 disabled LRU eviction causing inventory-service OOMKills',
      desc: 'Unbounded in-memory SKU cache growth drove heap utilization to 98% and repeated Kubernetes exit 137 restarts.',
    },
    'SCN-04': {
      title: 'Credential-stuffing attack from 198.51.100.0/24 saturated auth-service /oauth/token',
      desc: '4,800 failed login attempts/min with 99.1% failure ratio exhausted bcrypt CPU on auth-service.',
    },
  };
  const rcaMeta = rcaTitles[scenarioId] ?? {
    title: `Session leak in checkout-service ${scenarioId === 'SCN-01-R' ? 'v2.15.0' : 'v2.14.0'} exhausted orders-db pool`,
    desc: 'Recent deployment altered DB session cleanup, saturating 50/50 active connections and queueing 142 checkout requests.',
  };

  const priorHypotheses = store.hypothesesByIncident[incident.id] ?? [];
  for (const h of priorHypotheses) {
    h.status = 'superseded';
  }

  const newHypotheses: RootCauseHypothesis[] = [
    {
      id: uid('hyp'),
      incident_id: incident.id,
      investigation_run_id: run.id,
      rank: 1,
      title: rcaMeta.title,
      description: feedbackText ? `${rcaMeta.desc} (Updated with feedback: ${feedbackText})` : rcaMeta.desc,
      confidence: 0.905,
      confidence_basis: `Heuristic score (uncalibrated): 35% evidence volume (${supIds.length} verified), 25% avg relevance (0.91), 20% cross-agent agreement (0.85), 20% LLM prior (0.92), minus 0.00 contradiction penalty.`,
      supporting_evidence_ids_json: supIds,
      contradicting_evidence_ids_json: contraIds,
      affected_service_ids_json: incident.primary_service_id ? [incident.primary_service_id] : [],
      status: 'proposed',
      created_at: new Date().toISOString(),
    },
  ];
  store.hypothesesByIncident[incident.id] = newHypotheses;

  incident.status = 'rca_ready';
  incident.version += 1;
}

function scheduleInvestigationProgression(
  incident: Incident,
  run: InvestigationRun,
  targetAgents: AgentName[],
  feedbackText: string | null,
): void {
  store.emitEvent(
    incident.id,
    'investigation.started',
    {
      investigation_run_id: run.id,
      run_number: run.run_number,
      trigger_reason: run.trigger_reason,
      target_agents: targetAgents,
    },
    'langgraph_orchestrator',
  );

  window.setTimeout(() => {
    for (const agent of targetAgents) {
      store.emitEvent(
        incident.id,
        'agent.started',
        { investigation_run_id: run.id, agent_name: agent },
        agent,
      );
    }
  }, 250);

  window.setTimeout(() => {
    populateInvestigationResults(incident, run, targetAgents, feedbackText);
    for (const finding of run.agent_findings ?? []) {
      store.emitEvent(
        incident.id,
        'agent.completed',
        {
          investigation_run_id: run.id,
          agent_name: finding.agent_name,
          status: finding.status,
          confidence: finding.confidence,
          evidence_count: 1,
          latency_ms: finding.latency_ms,
        },
        finding.agent_name,
      );
    }
    const evs = store.evidenceByIncident[incident.id] ?? [];
    for (const ev of evs) {
      store.emitEvent(
        incident.id,
        'evidence.discovered',
        {
          investigation_run_id: run.id,
          evidence_id: ev.id,
          source_type: ev.source_type,
          title: ev.title,
          relevance_score: ev.relevance_score,
          is_contradictory: ev.is_contradictory,
        },
        ev.discovered_by_agent,
      );
    }
    const topHyp = (store.hypothesesByIncident[incident.id] ?? [])[0];
    if (topHyp) {
      store.emitEvent(
        incident.id,
        'rca.generated',
        {
          investigation_run_id: run.id,
          hypothesis_count: 1,
          top_hypothesis_id: topHyp.id,
          top_title: topHyp.title,
          top_confidence: topHyp.confidence,
        },
        'root_cause_agent',
      );
    }
    store.emitEvent(
      incident.id,
      'incident.updated',
      {
        incident_key: incident.incident_key,
        previous_status: 'investigating',
        status: 'rca_ready',
        severity: incident.severity,
        version: incident.version,
      },
      'state_machine',
    );
    store.appendAudit(incident.id, 'agent', 'root_cause_agent', 'rca.generated', 'investigation_run', run.id, {
      run_number: run.run_number,
      top_confidence: topHyp?.confidence ?? 0,
    });
  }, 900);
}

function buildRemediationForIncident(incident: Incident, hypothesis: RootCauseHypothesis, runId: string): RemediationAction {
  const scenarioId = incident.scenario_id ?? 'SCN-01';
  let actionType: RemediationActionType = 'rollback_deployment';
  let title = `Rollback ${incident.primary_service_name ?? 'checkout-service'} to last healthy version`;
  let parameters: Record<string, unknown> = { target_version: 'v2.13.4', reason: 'Revert session leak regression' };
  let riskLevel: RemediationAction['risk_level'] = 'medium';
  let expectedImpact = 'Restores connection pool headroom below 15/50 and eliminates 504 errors within 20s.';

  if (scenarioId === 'SCN-02') {
    actionType = 'toggle_feature_flag';
    title = 'Enable payment_circuit_breaker feature flag on payment-gateway-proxy';
    parameters = { flag_name: 'payment_circuit_breaker', enabled: true };
    riskLevel = 'low';
    expectedImpact = 'Trips fast-fail circuit breaker, draining order-service thread pool and dropping 503s < 0.2%.';
  } else if (scenarioId === 'SCN-03') {
    actionType = 'rollback_deployment';
    title = 'Rollback inventory-service config cfg-inv-cache-ttl-9999 to v4.2.0';
    parameters = { target_version: 'v4.2.0', reason: 'Restore LRU cache eviction to stop OOMKills' };
    riskLevel = 'medium';
    expectedImpact = 'Stabilizes inventory-service RSS memory below 55% and stops OOMKill restart loop.';
  } else if (scenarioId === 'SCN-04') {
    actionType = 'block_ip_range';
    title = 'Block attacking CIDR 198.51.100.0/24 at edge WAF for 120 minutes';
    parameters = { cidr: '198.51.100.0/24', ttl_minutes: 120 };
    riskLevel = 'high';
    expectedImpact = 'Drops credential-stuffing traffic > 95% and restores auth-service CPU < 35%.';
  }

  return {
    id: uid('rem'),
    incident_id: incident.id,
    investigation_run_id: runId,
    hypothesis_id: hypothesis.id,
    action_type: actionType,
    target_service_id: incident.primary_service_id ?? 'svc-checkout-service',
    target_service_name: incident.primary_service_name ?? 'checkout-service',
    title,
    description: `Structured allowlisted remediation addressing rank-1 RCA: ${hypothesis.title}`,
    parameters_json: parameters,
    parameters_sha256: canonicalParamsSha256(parameters),
    version: 1,
    risk_level: riskLevel,
    rollback_plan_json: {
      steps: ['Monitor service telemetry for 60s', 'Revert parameter mutation if p95 latency degrades'],
    },
    expected_impact: expectedImpact,
    policy_validation_status: 'passed',
    policy_violations_json: [],
    status: 'pending_approval',
    approvals: [],
    created_at: new Date().toISOString(),
  };
}

export const mockApi: WarRoomApi = {
  async health() {
    return { status: 'ok', database: 'mock_in_memory', chromadb: 'mock_in_memory' };
  },

  async login(email: string, password: string) {
    const user = SEED_USERS.find((u) => u.email.toLowerCase() === email.trim().toLowerCase());
    if (!user || password !== 'warroom123') {
      throw new ApiClientError(401, 'INVALID_CREDENTIALS', 'Invalid email or password (demo password: warroom123).');
    }
    return {
      access_token: `mock-jwt-${user.role}-${user.id.slice(-4)}`,
      token_type: 'bearer',
      expires_in: 28800,
      user: clone(user),
    };
  },

  async me() {
    const user = store.requireUser();
    return clone(user);
  },

  async listServices() {
    store.requireUser();
    return clone(store.services);
  },

  async getServiceGraph() {
    store.requireUser();
    return { nodes: clone(store.services), edges: clone(store.edges) };
  },

  async createService(body) {
    const actor = store.requireUser(['admin']);
    const created: ServiceNode = {
      id: uid('svc'),
      name: body.name,
      display_name: body.display_name,
      tier: body.tier,
      owner_team: body.owner_team,
      current_version: body.current_version ?? '1.0.0',
      replicas: body.replicas ?? 2,
    };
    store.services.push(created);
    store.appendAudit(null, 'user', actor.email, 'service.created', 'service', created.id, { name: created.name });
    return clone(created);
  },

  async createServiceDependency(body) {
    const actor = store.requireUser(['admin']);
    const created: ServiceEdge = { id: uid('edge'), ...body };
    store.edges.push(created);
    store.appendAudit(null, 'user', actor.email, 'service_dependency.created', 'service_dependency', created.id, { ...body });
    return clone(created);
  },

  async listScenarios(): Promise<ScenarioDefinition[]> {
    store.requireUser();
    return clone(SCENARIO_DEFINITIONS);
  },

  async triggerScenario(scenarioId: string, body: TriggerScenarioRequest = { auto_investigate: true }) {
    const actor = store.requireUser(['responder', 'approver', 'admin']);
    const def = SCENARIO_DEFINITIONS.find((s) => s.scenario_id === scenarioId);
    if (!def) {
      throw new ApiClientError(404, 'SCENARIO_NOT_FOUND', `Unknown scenario ${scenarioId}`);
    }

    const incNum = String(store.incidentSeq).padStart(4, '0');
    store.incidentSeq += 1;
    const incidentId = uid('inc');
    const built = buildScenarioArtifactsAndEvents(scenarioId, incidentId);
    const incident: Incident = {
      id: incidentId,
      incident_key: `INC-2026-${incNum}`,
      title: built.title,
      summary: built.summary,
      status: body.auto_investigate === false ? 'detected' : 'investigating',
      severity: def.severity,
      primary_service_id: built.primaryServiceId,
      primary_service_name: built.primaryServiceName,
      correlation_key: built.correlationKey,
      scenario_id: scenarioId,
      version: 1,
      detected_at: new Date().toISOString(),
      resolved_at: null,
      mttr_seconds: null,
      event_count: built.events.length,
    };

    store.incidents.unshift(incident);
    store.eventsByIncident[incidentId] = built.events;
    store.investigationsByIncident[incidentId] = [];
    store.evidenceByIncident[incidentId] = [];
    store.hypothesesByIncident[incidentId] = [];
    store.remediationsByIncident[incidentId] = [];
    store.commsByIncident[incidentId] = [];

    store.appendAudit(incidentId, 'user', actor.email, 'scenario.triggered', 'incident', incidentId, {
      scenario_id: scenarioId,
      incident_key: incident.incident_key,
    });
    store.emitEvent(
      incidentId,
      'incident.created',
      {
        incident_key: incident.incident_key,
        title: incident.title,
        severity: incident.severity,
        primary_service: incident.primary_service_name,
        status: incident.status,
      },
      actor.email,
    );

    let runId: string | null = null;
    if (body.auto_investigate !== false) {
      const targetAgents: AgentName[] = [
        'monitoring_agent',
        'log_analysis_agent',
        'security_agent',
        'knowledge_retrieval_agent',
      ];
      const run: InvestigationRun = {
        id: uid('run'),
        incident_id: incidentId,
        run_number: 1,
        status: 'running',
        trigger_reason: 'initial',
        feedback_text: null,
        target_agents_json: targetAgents,
        started_at: new Date().toISOString(),
        completed_at: null,
        error_message: null,
        agent_findings: targetAgents.map((agent_name) => ({
          id: uid('af'),
          investigation_run_id: '',
          agent_name,
          status: 'running',
          summary: 'Analyzing correlated telemetry...',
          confidence: 0,
          findings_json: {},
          relevant_services_json: [],
          limitations_json: [],
          follow_up_checks_json: [],
          latency_ms: null,
          token_usage_json: {},
          created_at: new Date().toISOString(),
        })),
      };
      runId = run.id;
      for (const f of run.agent_findings ?? []) {
        f.investigation_run_id = run.id;
      }
      store.investigationsByIncident[incidentId].push(run);
      scheduleInvestigationProgression(incident, run, targetAgents, null);
    }

    return {
      scenario_id: scenarioId,
      incident_id: incidentId,
      incident_key: incident.incident_key,
      ingested_events: built.events.length,
      investigation_run_id: runId,
    };
  },

  async listIncidents(params: ListIncidentsParams = {}) {
    store.requireUser();
    let items = [...store.incidents];
    if (params.status) {
      items = items.filter((i) => i.status === params.status);
    }
    if (params.severity) {
      items = items.filter((i) => i.severity === params.severity);
    }
    if (params.service_id) {
      items = items.filter((i) => i.primary_service_id === params.service_id);
    }
    if (params.search) {
      const q = params.search.toLowerCase();
      items = items.filter(
        (i) =>
          i.incident_key.toLowerCase().includes(q) ||
          i.title.toLowerCase().includes(q) ||
          (i.primary_service_name ?? '').toLowerCase().includes(q),
      );
    }
    const limit = params.limit ?? 50;
    const offset = params.offset ?? 0;
    return {
      items: clone(items.slice(offset, offset + limit)),
      total: items.length,
      limit,
      offset,
    };
  },

  async getIncident(incidentId: string) {
    store.requireUser();
    const found = store.incidents.find((i) => i.id === incidentId);
    if (!found) {
      throw new ApiClientError(404, 'INCIDENT_NOT_FOUND', `Incident ${incidentId} not found.`);
    }
    return clone(found);
  },

  async patchIncident(incidentId: string, body: PatchIncidentRequest) {
    const actor = store.requireUser(['responder', 'approver', 'admin']);
    const found = store.incidents.find((i) => i.id === incidentId);
    if (!found) {
      throw new ApiClientError(404, 'INCIDENT_NOT_FOUND', `Incident ${incidentId} not found.`);
    }
    const prev = found.status;
    if (body.title) found.title = body.title;
    if (body.severity) found.severity = body.severity;
    if (body.status) found.status = body.status;
    found.version += 1;
    store.appendAudit(incidentId, 'user', actor.email, 'incident.updated', 'incident', incidentId, { ...body });
    store.emitEvent(
      incidentId,
      'incident.updated',
      {
        incident_key: found.incident_key,
        previous_status: prev,
        status: found.status,
        severity: found.severity,
        version: found.version,
      },
      actor.email,
    );
    return clone(found);
  },

  async getIncidentEvents(incidentId: string) {
    store.requireUser();
    return clone(store.eventsByIncident[incidentId] ?? []);
  },

  async getArtifact(artifactId: string) {
    store.requireUser();
    const art = store.artifacts[artifactId];
    if (!art) {
      throw new ApiClientError(404, 'ARTIFACT_NOT_FOUND', `Artifact ${artifactId} not found.`);
    }
    return clone(art);
  },

  async downloadArtifactContent(artifactId: string) {
    store.requireUser();
    const art = store.artifacts[artifactId];
    if (!art) {
      throw new ApiClientError(404, 'ARTIFACT_NOT_FOUND', `Artifact ${artifactId} not found.`);
    }
    return art.content ?? JSON.stringify(art.metadata_json, null, 2);
  },

  async triggerInvestigation(incidentId: string, body: TriggerInvestigationRequest) {
    const actor = store.requireUser(['responder', 'approver', 'admin']);
    const incident = store.incidents.find((i) => i.id === incidentId);
    if (!incident) {
      throw new ApiClientError(404, 'INCIDENT_NOT_FOUND', `Incident ${incidentId} not found.`);
    }
    const existing = store.investigationsByIncident[incidentId] ?? [];
    const runNumber = existing.length + 1;
    const targetAgents: AgentName[] =
      body.target_agents && body.target_agents.length > 0
        ? body.target_agents
        : ['monitoring_agent', 'log_analysis_agent', 'security_agent', 'knowledge_retrieval_agent'];

    const run: InvestigationRun = {
      id: uid('run'),
      incident_id: incidentId,
      run_number: runNumber,
      status: 'running',
      trigger_reason: body.trigger_reason ?? 'manual',
      feedback_text: body.feedback_text ?? null,
      target_agents_json: targetAgents,
      started_at: new Date().toISOString(),
      completed_at: null,
      error_message: null,
      agent_findings: targetAgents.map((agent_name) => ({
        id: uid('af'),
        investigation_run_id: '',
        agent_name,
        status: 'running',
        summary: 'Running targeted investigation...',
        confidence: 0,
        findings_json: {},
        relevant_services_json: [],
        limitations_json: [],
        follow_up_checks_json: [],
        latency_ms: null,
        token_usage_json: {},
        created_at: new Date().toISOString(),
      })),
    };
    for (const f of run.agent_findings ?? []) {
      f.investigation_run_id = run.id;
    }

    incident.status = 'investigating';
    incident.version += 1;
    existing.unshift(run);
    store.investigationsByIncident[incidentId] = existing;
    store.appendAudit(incidentId, 'user', actor.email, 'investigation.started', 'investigation_run', run.id, {
      run_number: runNumber,
      trigger_reason: run.trigger_reason,
    });

    scheduleInvestigationProgression(incident, run, targetAgents, body.feedback_text ?? null);

    return {
      investigation_run_id: run.id,
      incident_id: incidentId,
      run_number: runNumber,
      status: 'queued',
      langgraph_thread_id: `inc-${incidentId}-run-${runNumber}`,
    };
  },

  async listInvestigations(incidentId: string) {
    store.requireUser();
    return clone(store.investigationsByIncident[incidentId] ?? []);
  },

  async getInvestigation(runId: string) {
    store.requireUser();
    for (const runs of Object.values(store.investigationsByIncident)) {
      const found = runs.find((r) => r.id === runId);
      if (found) return clone(found);
    }
    throw new ApiClientError(404, 'RUN_NOT_FOUND', `Investigation run ${runId} not found.`);
  },

  async listEvidence(incidentId: string, params: ListEvidenceParams = {}) {
    store.requireUser();
    let list = store.evidenceByIncident[incidentId] ?? [];
    if (params.run_id) {
      list = list.filter((e) => e.investigation_run_id === params.run_id);
    }
    if (params.source_type) {
      list = list.filter((e) => e.source_type === params.source_type);
    }
    if (params.is_contradictory !== undefined) {
      list = list.filter((e) => e.is_contradictory === params.is_contradictory);
    }
    return clone(list);
  },

  async listHypotheses(incidentId: string, runId?: string) {
    store.requireUser();
    let list = store.hypothesesByIncident[incidentId] ?? [];
    if (runId) {
      list = list.filter((h) => h.investigation_run_id === runId);
    }
    return clone([...list].sort((a, b) => a.rank - b.rank));
  },

  async proposeRemediation(incidentId: string, body: ProposeRemediationRequest = {}) {
    const actor = store.requireUser(['responder', 'approver', 'admin']);
    const incident = store.incidents.find((i) => i.id === incidentId);
    if (!incident) {
      throw new ApiClientError(404, 'INCIDENT_NOT_FOUND', `Incident ${incidentId} not found.`);
    }
    const hypotheses = store.hypothesesByIncident[incidentId] ?? [];
    const targetHyp =
      (body.hypothesis_id ? hypotheses.find((h) => h.id === body.hypothesis_id) : hypotheses[0]) ??
      hypotheses[0];
    if (!targetHyp) {
      throw new ApiClientError(409, 'NO_HYPOTHESIS', 'Complete an investigation before proposing remediation.');
    }

    const runs = store.investigationsByIncident[incidentId] ?? [];
    const runId = targetHyp.investigation_run_id || runs[0]?.id || uid('run');
    const action = buildRemediationForIncident(incident, targetHyp, runId);

    const existing = store.remediationsByIncident[incidentId] ?? [];
    existing.unshift(action);
    store.remediationsByIncident[incidentId] = existing;

    incident.status = 'pending_approval';
    incident.version += 1;

    store.appendAudit(incidentId, 'user', actor.email, 'remediation.proposed', 'remediation_action', action.id, {
      action_type: action.action_type,
      parameters_sha256: action.parameters_sha256,
    });
    store.emitEvent(
      incidentId,
      'remediation.proposed',
      {
        remediation_action_id: action.id,
        action_type: action.action_type,
        target_service: action.target_service_name,
        risk_level: action.risk_level,
        version: action.version,
        parameters_sha256: action.parameters_sha256,
      },
      'remediation_agent',
    );
    store.emitEvent(
      incidentId,
      'approval.requested',
      {
        remediation_action_id: action.id,
        version: action.version,
        parameters_sha256: action.parameters_sha256,
        risk_level: action.risk_level,
      },
      'remediation_agent',
    );
    return clone(existing);
  },

  async listRemediations(incidentId: string) {
    store.requireUser();
    return clone(store.remediationsByIncident[incidentId] ?? []);
  },

  async approveRemediation(actionId: string, body: ApproveRemediationRequest) {
    const actor = store.requireUser(['approver', 'admin']);
    const { incident, action } = store.findAction(actionId);

    if (
      action.version !== body.action_version ||
      action.parameters_sha256 !== body.action_parameters_sha256
    ) {
      throw new ApiClientError(
        409,
        'STALE_APPROVAL_MISMATCH',
        'Approval version or parameters SHA-256 does not match the current remediation action.',
      );
    }

    const approval: HumanApproval = {
      id: uid('appr'),
      remediation_action_id: action.id,
      action_version: body.action_version,
      action_parameters_sha256: body.action_parameters_sha256,
      decision: 'approved',
      decided_by_user_id: actor.id,
      decided_by_email: actor.email,
      rationale: body.rationale,
      expires_at: new Date(Date.now() + 30 * 60 * 1000).toISOString(),
      decided_at: new Date().toISOString(),
    };

    action.status = 'approved';
    action.approvals = [...(action.approvals ?? []), approval];
    incident.status = 'approved';
    incident.version += 1;

    store.appendAudit(incident.id, 'user', actor.email, 'remediation.approved', 'remediation_action', action.id, {
      version: body.action_version,
      parameters_sha256: body.action_parameters_sha256,
    });
    store.emitEvent(
      incident.id,
      'approval.decided',
      {
        remediation_action_id: action.id,
        approval_id: approval.id,
        decision: 'approved',
        decided_by: actor.email,
        rationale: body.rationale,
      },
      actor.email,
    );
    return clone(approval);
  },

  async rejectRemediation(actionId: string, body: RejectRemediationRequest) {
    const actor = store.requireUser(['approver', 'admin']);
    if (!body.rationale || body.rationale.trim().length < 5) {
      throw new ApiClientError(422, 'VALIDATION_ERROR', 'Rejection rationale must be at least 5 characters.');
    }
    const { incident, action } = store.findAction(actionId);

    const rejection: HumanApproval = {
      id: uid('appr'),
      remediation_action_id: action.id,
      action_version: action.version,
      action_parameters_sha256: action.parameters_sha256,
      decision: 'rejected',
      decided_by_user_id: actor.id,
      decided_by_email: actor.email,
      rationale: body.rationale,
      expires_at: new Date().toISOString(),
      decided_at: new Date().toISOString(),
    };

    action.status = 'rejected';
    action.approvals = [...(action.approvals ?? []), rejection];

    store.appendAudit(incident.id, 'user', actor.email, 'remediation.rejected', 'remediation_action', action.id, {
      rationale: body.rationale,
      target_agents: body.target_agents ?? [],
    });
    store.emitEvent(
      incident.id,
      'approval.decided',
      {
        remediation_action_id: action.id,
        approval_id: rejection.id,
        decision: 'rejected',
        decided_by: actor.email,
        rationale: body.rationale,
      },
      actor.email,
    );

    await mockApi.triggerInvestigation(incident.id, {
      trigger_reason: 'rejection_feedback',
      feedback_text: body.rationale,
      target_agents: body.target_agents ?? null,
    });

    return clone(rejection);
  },

  async executeRemediation(actionId: string, idempotencyKey: string) {
    const actor = store.requireUser(['approver', 'admin']);
    const { incident, action } = store.findAction(actionId);

    const existingExecs = store.executionsByIncident[incident.id] ?? [];
    const dup = existingExecs.find((ex) => ex.idempotency_key === idempotencyKey);
    if (dup) {
      return clone(dup);
    }

    if (action.status !== 'approved') {
      throw new ApiClientError(
        409,
        'INVALID_STATE_TRANSITION',
        `Cannot execute remediation in status "${action.status}". Human approval required first.`,
      );
    }

    const latestApproval = (action.approvals ?? []).find(
      (a) =>
        a.decision === 'approved' &&
        a.action_version === action.version &&
        a.action_parameters_sha256 === action.parameters_sha256,
    );
    if (!latestApproval) {
      throw new ApiClientError(409, 'APPROVAL_NOT_FOUND', 'No matching active approval record.');
    }

    const stdoutArtId = uid('art');
    const cmdSummary = `${action.action_type} --service=${action.target_service_name ?? action.target_service_id} --params='${JSON.stringify(action.parameters_json)}'`;
    store.artifacts[stdoutArtId] = {
      id: stdoutArtId,
      artifact_type: 'execution_output',
      content_type: 'text/plain',
      storage_path: `/app/data/artifacts/2026/12/09/${stdoutArtId}.log`,
      sha256_checksum: fakeSha256(stdoutArtId),
      byte_size: 460,
      metadata_json: { action_id: action.id, idempotency_key: idempotencyKey },
      created_at: new Date().toISOString(),
      content: [
        `[sandbox-executor] Validated policy allowlist & SHA-256 binding (${action.parameters_sha256.slice(0, 12)}...)`,
        `[sandbox-executor] Executing: ${cmdSummary}`,
        `[sandbox-executor] Mutated SandboxStateStore for ${action.target_service_name ?? action.target_service_id}`,
        `[sandbox-executor] Exit code: 0 (SUCCEEDED)`,
      ].join('\n'),
    };

    const startedAt = new Date().toISOString();
    const execRun: ExecutionRun = {
      id: uid('exec'),
      incident_id: incident.id,
      remediation_action_id: action.id,
      approval_id: latestApproval.id,
      idempotency_key: idempotencyKey,
      status: 'succeeded',
      sandbox_target: action.target_service_name ?? action.target_service_id,
      command_summary: cmdSummary,
      stdout_artifact_id: stdoutArtId,
      result_json: { exit_code: 0, mutated_state: action.parameters_json },
      started_at: startedAt,
      completed_at: new Date().toISOString(),
      error_message: null,
    };

    action.status = 'executed';
    store.executionsByIncident[incident.id] = [execRun, ...existingExecs];

    const checks =
      incident.scenario_id === 'SCN-04'
        ? [
            { name: 'Failed Login Rate Reduction', passed: true, observed: '0.4%', threshold: '< 2.0%' },
            { name: 'auth-service CPU Utilization', passed: true, observed: '24%', threshold: '< 35%' },
            { name: 'Login p95 Latency', passed: true, observed: '112ms', threshold: '< 150ms' },
          ]
        : incident.scenario_id === 'SCN-03'
          ? [
              { name: 'inventory-service Heap RSS', passed: true, observed: '48%', threshold: '< 55%' },
              { name: 'OOMKill Events (3 checks)', passed: true, observed: '0', threshold: '== 0' },
              { name: 'Pod Ready Replicas', passed: true, observed: '3/3', threshold: '3/3' },
            ]
          : incident.scenario_id === 'SCN-02'
            ? [
                { name: 'order-service Thread Queue', passed: true, observed: '8/200', threshold: '< 100/200' },
                { name: 'api-gateway 503 Rate', passed: true, observed: '0.08%', threshold: '< 0.2%' },
                { name: 'Circuit Breaker State', passed: true, observed: 'OPEN_HEALTHY', threshold: 'ACTIVE' },
              ]
            : [
                { name: 'orders-db Active Connections', passed: true, observed: '11/50', threshold: '< 15/50' },
                { name: 'checkout-service 5xx Rate', passed: true, observed: '0.12%', threshold: '< 0.5%' },
                { name: 'api-gateway /checkout p95', passed: true, observed: '184ms', threshold: '< 500ms' },
              ];

    const verification: RecoveryVerification = {
      id: uid('ver'),
      incident_id: incident.id,
      execution_run_id: execRun.id,
      status: 'passed',
      checks_json: checks,
      metrics_snapshot_json: { verified_checks: 3, passed_checks: 3 },
      summary: 'All 3 deterministic recovery health checks passed against SandboxStateStore.',
      verified_at: new Date().toISOString(),
    };

    store.verificationsByIncident[incident.id] = [
      verification,
      ...(store.verificationsByIncident[incident.id] ?? []),
    ];

    const resolvedAt = new Date();
    const detectedAt = new Date(incident.detected_at);
    incident.status = 'resolved';
    incident.resolved_at = resolvedAt.toISOString();
    incident.mttr_seconds = Math.max(1, Math.round((resolvedAt.getTime() - detectedAt.getTime()) / 1000));
    incident.version += 1;

    store.appendAudit(incident.id, 'user', actor.email, 'remediation.executed', 'execution_run', execRun.id, {
      idempotency_key: idempotencyKey,
      verification_status: 'passed',
    });

    store.emitEvent(
      incident.id,
      'execution.started',
      {
        execution_run_id: execRun.id,
        remediation_action_id: action.id,
        sandbox_target: execRun.sandbox_target,
        command_summary: execRun.command_summary,
      },
      'sandbox_executor',
    );
    store.emitEvent(
      incident.id,
      'execution.completed',
      {
        execution_run_id: execRun.id,
        remediation_action_id: action.id,
        status: 'succeeded',
        error_message: null,
      },
      'sandbox_executor',
    );
    store.emitEvent(
      incident.id,
      'recovery.verified',
      {
        verification_id: verification.id,
        execution_run_id: execRun.id,
        status: 'passed',
        summary: verification.summary,
      },
      'recovery_verifier',
    );
    store.emitEvent(
      incident.id,
      'incident.resolved',
      {
        incident_key: incident.incident_key,
        resolved_at: incident.resolved_at,
        mttr_seconds: incident.mttr_seconds,
        knowledge_article_id: null,
      },
      'recovery_verifier',
    );

    return clone(execRun);
  },

  async listExecutions(incidentId: string) {
    store.requireUser();
    return clone(store.executionsByIncident[incidentId] ?? []);
  },

  async listVerifications(incidentId: string) {
    store.requireUser();
    return clone(store.verificationsByIncident[incidentId] ?? []);
  },

  async listCommunications(incidentId: string) {
    store.requireUser();
    return clone(store.commsByIncident[incidentId] ?? []);
  },

  async generateCommunication(incidentId: string, body: GenerateCommunicationRequest) {
    const actor = store.requireUser(['responder', 'approver', 'admin']);
    const incident = store.incidents.find((i) => i.id === incidentId);
    if (!incident) {
      throw new ApiClientError(404, 'INCIDENT_NOT_FOUND', `Incident ${incidentId} not found.`);
    }
    const topHyp = (store.hypothesesByIncident[incidentId] ?? [])[0];
    const audienceLabel =
      body.audience === 'executive'
        ? 'Executive Briefing'
        : body.audience === 'customer_status'
          ? 'Customer Status Notice'
          : 'Engineering War Room Update';

    const update: StakeholderUpdate = {
      id: uid('comm'),
      incident_id: incidentId,
      audience: body.audience,
      channel: body.channel,
      title: `[${incident.severity.toUpperCase()}] ${incident.incident_key} — ${audienceLabel}`,
      body_markdown: [
        `### ${audienceLabel} (${incident.status.replace(/_/g, ' ')})`,
        `- **Service:** \`${incident.primary_service_name ?? 'unknown'}\``,
        `- **Assessment:** ${topHyp?.title ?? incident.summary}`,
        body.audience === 'customer_status'
          ? '- **Customer Impact:** Engineering teams are actively applying verified mitigations to restore full service reliability.'
          : `- **Current Status:** Incident is currently in \`${incident.status}\` (version ${incident.version}).`,
      ].join('\n'),
      incident_status_at_time: incident.status,
      generated_by: 'communication_agent',
      created_at: new Date().toISOString(),
    };

    store.commsByIncident[incidentId] = [update, ...(store.commsByIncident[incidentId] ?? [])];
    store.appendAudit(incidentId, 'user', actor.email, 'communication.generated', 'stakeholder_update', update.id, {
      audience: body.audience,
      channel: body.channel,
    });
    store.emitEvent(
      incidentId,
      'communication.generated',
      { update_id: update.id, audience: update.audience, channel: update.channel, title: update.title },
      'communication_agent',
    );
    return clone(update);
  },

  async listKnowledge(params = {}) {
    store.requireUser();
    const limit = params.limit ?? 20;
    const offset = params.offset ?? 0;
    return {
      items: clone(store.knowledgeArticles.slice(offset, offset + limit)),
      total: store.knowledgeArticles.length,
      limit,
      offset,
    };
  },

  async searchKnowledge({ q, service, top_k = 5 }): Promise<KnowledgeSearchResult[]> {
    store.requireUser();
    const terms = q
      .toLowerCase()
      .split(/\s+/)
      .filter((t) => t.length > 1);

    const scored = store.knowledgeArticles
      .filter((a) => !service || a.affected_services_json.includes(service))
      .map((article) => {
        const hay = `${article.title} ${article.summary} ${article.root_cause_summary} ${article.resolution_summary} ${article.tags_json.join(' ')}`.toLowerCase();
        const hits = terms.length === 0 ? 1 : terms.filter((t) => hay.includes(t)).length;
        const sim = terms.length === 0 ? 0.78 : Math.min(0.96, 0.35 + (hits / Math.max(1, terms.length)) * 0.6);
        return {
          article: clone(article),
          similarity_score: Number(sim.toFixed(3)),
          rerank_score: Number((sim * 0.94 + (service ? 0.05 : 0)).toFixed(3)),
        };
      })
      .sort((a, b) => b.rerank_score - a.rerank_score)
      .slice(0, top_k);

    return scored;
  },

  async getKnowledgeArticle(articleId: string) {
    store.requireUser();
    const found = store.knowledgeArticles.find((k) => k.id === articleId);
    if (!found) {
      throw new ApiClientError(404, 'KNOWLEDGE_NOT_FOUND', `Knowledge article ${articleId} not found.`);
    }
    return clone(found);
  },

  async generatePostmortem(incidentId: string) {
    const actor = store.requireUser(['responder', 'approver', 'admin']);
    const incident = store.incidents.find((i) => i.id === incidentId);
    if (!incident) {
      throw new ApiClientError(404, 'INCIDENT_NOT_FOUND', `Incident ${incidentId} not found.`);
    }
    const topHyp = (store.hypothesesByIncident[incidentId] ?? [])[0];
    const rems = store.remediationsByIncident[incidentId] ?? [];
    const latestRem = rems[0];

    const artId = uid('art-pm');
    const mdContent = [
      `# Postmortem: ${incident.incident_key} — ${incident.title}`,
      '',
      '## Root Cause',
      topHyp?.description ?? incident.summary,
      '',
      '## Resolution',
      latestRem ? `${latestRem.title}: ${latestRem.expected_impact}` : 'Mitigated via approved operational remediation.',
      '',
      '## Prevention',
      '- Add automated regression check in CI before deployment',
      '- Enforce continuous saturation alerting at 75% threshold',
    ].join('\n');

    store.artifacts[artId] = {
      id: artId,
      artifact_type: 'postmortem_md',
      content_type: 'text/markdown',
      storage_path: `/app/data/artifacts/2026/12/09/${artId}.md`,
      sha256_checksum: fakeSha256(mdContent),
      byte_size: mdContent.length,
      metadata_json: { incident_key: incident.incident_key },
      created_at: new Date().toISOString(),
      content: mdContent,
    };

    const article: KnowledgeArticle = {
      id: uid('ka'),
      incident_id: incidentId,
      title: `Postmortem (${incident.incident_key}): ${incident.title}`,
      summary: incident.summary,
      root_cause_summary: topHyp?.title ?? incident.summary,
      resolution_summary: latestRem?.title ?? 'Approved remediation executed and verified.',
      prevention_actions_json: [
        'Add automated regression check in CI before deployment',
        'Configure early-warning saturation threshold alert',
      ],
      affected_services_json: incident.primary_service_name ? [incident.primary_service_name] : [],
      tags_json: [incident.scenario_id ?? 'incident', incident.severity, incident.primary_service_name ?? 'service'],
      raw_artifact_id: artId,
      is_indexed: true,
      created_at: new Date().toISOString(),
    };

    store.knowledgeArticles.unshift(article);
    incident.status = 'closed';
    incident.version += 1;

    store.appendAudit(incidentId, 'user', actor.email, 'postmortem.generated', 'knowledge_article', article.id, {
      is_indexed: true,
      raw_artifact_id: artId,
    });
    store.emitEvent(
      incidentId,
      'incident.updated',
      {
        incident_key: incident.incident_key,
        previous_status: 'resolved',
        status: 'closed',
        severity: incident.severity,
        version: incident.version,
      },
      actor.email,
    );

    return clone(article);
  },

  async listAuditLogs(params: ListAuditParams = {}) {
    store.requireUser();
    let list = [...store.auditLogs].reverse();
    if (params.actor_type) {
      list = list.filter((a) => a.actor_type === params.actor_type);
    }
    if (params.action) {
      const q = params.action.toLowerCase();
      list = list.filter((a) => a.action.toLowerCase().includes(q));
    }
    const limit = params.limit ?? 50;
    const offset = params.offset ?? 0;
    return {
      items: clone(list.slice(offset, offset + limit)),
      total: list.length,
      limit,
      offset,
      chain_valid: true,
    };
  },

  async listIncidentAuditLogs(incidentId: string, params: ListAuditParams = {}) {
    store.requireUser();
    let list = store.auditLogs.filter((a) => a.incident_id === incidentId).reverse();
    if (params.actor_type) {
      list = list.filter((a) => a.actor_type === params.actor_type);
    }
    if (params.action) {
      const q = params.action.toLowerCase();
      list = list.filter((a) => a.action.toLowerCase().includes(q));
    }
    const limit = params.limit ?? 50;
    const offset = params.offset ?? 0;
    return {
      items: clone(list.slice(offset, offset + limit)),
      total: list.length,
      limit,
      offset,
      chain_valid: true,
    };
  },

  async listEvaluations(params = {}) {
    store.requireUser();
    let list = [...store.evaluations];
    if (params.scenario_id) {
      list = list.filter((e) => e.scenario_id === params.scenario_id);
    }
    const limit = params.limit ?? 50;
    const offset = params.offset ?? 0;
    return {
      items: clone(list.slice(offset, offset + limit)),
      total: list.length,
      limit,
      offset,
    };
  },

  async runEvaluation(body: RunEvaluationRequest) {
    const actor = store.requireUser(['responder', 'approver', 'admin']);
    const isAgent = body.mode === 'agent_assisted';
    const def = SCENARIO_DEFINITIONS.find((s) => s.scenario_id === body.scenario_id);
    const run: EvaluationRun = {
      id: uid('eval'),
      scenario_id: body.scenario_id,
      mode: body.mode,
      incident_id: null,
      ground_truth_rca: def?.description ?? `Ground truth root cause for ${body.scenario_id}`,
      predicted_rca: isAgent
        ? `Agent-assisted RCA: ${def?.title ?? body.scenario_id}`
        : `Manual triage baseline for ${body.scenario_id}`,
      rca_match_score: isAgent ? 0.93 : 0.84,
      precision_at_1: true,
      detection_to_rca_seconds: isAgent ? 13 : 610,
      total_mttr_seconds: isAgent ? 61 : 1340,
      approval_wait_seconds: isAgent ? 11 : 120,
      recovery_success: true,
      created_at: new Date().toISOString(),
    };
    store.evaluations.unshift(run);
    store.appendAudit(null, 'user', actor.email, 'evaluation.executed', 'evaluation_run', run.id, {
      scenario_id: body.scenario_id,
      mode: body.mode,
    });
    return clone(run);
  },

  async getEvaluationSummary(): Promise<EvaluationSummaryResponse> {
    store.requireUser();
    const agentRuns = store.evaluations.filter((e) => e.mode === 'agent_assisted');
    const manualRuns = store.evaluations.filter((e) => e.mode === 'manual_baseline');

    const avg = (arr: number[]) => (arr.length ? Math.round(arr.reduce((s, n) => s + n, 0) / arr.length) : 0);
    const agentAvg = avg(agentRuns.map((r) => r.total_mttr_seconds));
    const manualAvg = avg(manualRuns.map((r) => r.total_mttr_seconds));
    const reductionPct = manualAvg > 0 ? Number((((manualAvg - agentAvg) / manualAvg) * 100).toFixed(1)) : 0;

    const precisionRate = agentRuns.length
      ? Number((agentRuns.filter((r) => r.precision_at_1).length / agentRuns.length).toFixed(3))
      : 0;
    const avgMatch = agentRuns.length
      ? Number((agentRuns.reduce((s, r) => s + r.rca_match_score, 0) / agentRuns.length).toFixed(3))
      : 0;
    const recoveryRate = agentRuns.length
      ? Number((agentRuns.filter((r) => r.recovery_success).length / agentRuns.length).toFixed(3))
      : 0;

    const scenarioIds = Array.from(new Set(store.evaluations.map((e) => e.scenario_id)));
    const by_scenario = scenarioIds.map((scenario_id) => {
      const a = agentRuns.find((r) => r.scenario_id === scenario_id);
      const m = manualRuns.find((r) => r.scenario_id === scenario_id);
      return {
        scenario_id,
        agent_assisted_mttr_seconds: a ? a.total_mttr_seconds : null,
        manual_baseline_mttr_seconds: m ? m.total_mttr_seconds : null,
        precision_at_1: a ? a.precision_at_1 : null,
        rca_match_score: a ? a.rca_match_score : null,
      };
    });

    return {
      total_runs: store.evaluations.length,
      agent_assisted_avg_mttr_seconds: agentAvg,
      manual_baseline_avg_mttr_seconds: manualAvg,
      mttr_reduction_pct: reductionPct,
      precision_at_1_rate: precisionRate,
      avg_rca_match_score: avgMatch,
      recovery_success_rate: recoveryRate,
      by_scenario,
    };
  },
};
