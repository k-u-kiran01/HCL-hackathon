import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowLeft,
  BookCheck,
  Clock,
  Cpu,
  FileSearch,
  MessageSquare,
  RotateCw,
  ShieldCheck,
  Sparkles,
  Wrench,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api } from '../api/provider';
import { ArtifactModal } from '../components/common/ArtifactModal';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { IncidentStatusBadge, SeverityBadge } from '../components/common/StatusBadge';
import { AgentInvestigationBoard } from '../components/warroom/AgentInvestigationBoard';
import { AuditTimelinePanel } from '../components/warroom/AuditTimelinePanel';
import { EventTimeline } from '../components/warroom/EventTimeline';
import { EvidenceExplorer } from '../components/warroom/EvidenceExplorer';
import { ExecutionRecoveryPanel } from '../components/warroom/ExecutionRecoveryPanel';
import { LifecycleStepper } from '../components/warroom/LifecycleStepper';
import { RcaHypothesesPanel } from '../components/warroom/RcaHypothesesPanel';
import { RemediationPanel } from '../components/warroom/RemediationPanel';
import { ServiceTopologyGraph } from '../components/warroom/ServiceTopologyGraph';
import { StakeholderCommsPanel } from '../components/warroom/StakeholderCommsPanel';
import { canRespond, useAuthStore } from '../store/authStore';
import { useWarRoomStore } from '../store/warRoomStore';

type WarRoomTab = 'overview' | 'timeline' | 'remediation' | 'comms' | 'audit';

function formatSec(sec: number): string {
  if (sec < 60) return `${sec}s`;
  return `${Math.floor(sec / 60)}m ${sec % 60}s`;
}

export function IncidentWarRoomPage() {
  const { incidentId = '' } = useParams<{ incidentId: string }>();
  const user = useAuthStore((s) => s.user);
  const responderAllowed = canRespond(user);
  const queryClient = useQueryClient();
  const liveFeed = useWarRoomStore((s) => s.liveFeed);

  const [activeTab, setActiveTab] = useState<WarRoomTab>('overview');
  const [inspectArtifactId, setInspectArtifactId] = useState<string | null>(null);
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const incidentQuery = useQuery({
    queryKey: ['incident', incidentId],
    queryFn: () => api.getIncident(incidentId),
    enabled: Boolean(incidentId),
  });

  const eventsQuery = useQuery({
    queryKey: ['incident-events', incidentId],
    queryFn: () => api.getIncidentEvents(incidentId),
    enabled: Boolean(incidentId),
  });

  const investigationsQuery = useQuery({
    queryKey: ['investigations', incidentId],
    queryFn: () => api.listInvestigations(incidentId),
    enabled: Boolean(incidentId),
  });

  const evidenceQuery = useQuery({
    queryKey: ['evidence', incidentId],
    queryFn: () => api.listEvidence(incidentId),
    enabled: Boolean(incidentId),
  });

  const hypothesesQuery = useQuery({
    queryKey: ['hypotheses', incidentId],
    queryFn: () => api.listHypotheses(incidentId),
    enabled: Boolean(incidentId),
  });

  const graphQuery = useQuery({
    queryKey: ['service-graph'],
    queryFn: () => api.getServiceGraph(),
  });

  const remediationsQuery = useQuery({
    queryKey: ['remediations', incidentId],
    queryFn: () => api.listRemediations(incidentId),
    enabled: Boolean(incidentId),
  });

  const executionsQuery = useQuery({
    queryKey: ['executions', incidentId],
    queryFn: () => api.listExecutions(incidentId),
    enabled: Boolean(incidentId),
  });

  const verificationsQuery = useQuery({
    queryKey: ['verifications', incidentId],
    queryFn: () => api.listVerifications(incidentId),
    enabled: Boolean(incidentId),
  });

  const commsQuery = useQuery({
    queryKey: ['comms', incidentId],
    queryFn: () => api.listCommunications(incidentId),
    enabled: Boolean(incidentId),
  });

  const auditQuery = useQuery({
    queryKey: ['audit', incidentId],
    queryFn: () => api.listIncidentAuditLogs(incidentId, { limit: 100 }),
    enabled: Boolean(incidentId),
  });

  const investigateMutation = useMutation({
    mutationFn: () => api.triggerInvestigation(incidentId, { trigger_reason: 'manual' }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['investigations', incidentId] });
      void queryClient.invalidateQueries({ queryKey: ['incident', incidentId] });
    },
  });

  const proposeMutation = useMutation({
    mutationFn: (hypothesisId?: string) =>
      api.proposeRemediation(incidentId, { hypothesis_id: hypothesisId ?? null }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['remediations', incidentId] });
      void queryClient.invalidateQueries({ queryKey: ['incident', incidentId] });
      setActiveTab('remediation');
    },
  });

  const postmortemMutation = useMutation({
    mutationFn: () => api.generatePostmortem(incidentId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['incident', incidentId] });
      void queryClient.invalidateQueries({ queryKey: ['knowledge'] });
      void queryClient.invalidateQueries({ queryKey: ['audit', incidentId] });
    },
  });

  if (incidentQuery.isLoading) {
    return (
      <div className="space-y-4">
        <div className="h-32 animate-pulse rounded-xl bg-[#111827]" />
        <div className="h-96 animate-pulse rounded-xl bg-[#111827]" />
      </div>
    );
  }

  if (incidentQuery.error || !incidentQuery.data) {
    return (
      <div className="space-y-4">
        <Link
          to="/incidents"
          className="inline-flex items-center gap-1.5 text-xs text-cyan-300 hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Command Center
        </Link>
        <ErrorBanner
          error={incidentQuery.error ?? new Error('Incident not found')}
          onRetry={() => void incidentQuery.refetch()}
        />
      </div>
    );
  }

  const incident = incidentQuery.data;
  const events = eventsQuery.data ?? [];
  const investigations = investigationsQuery.data ?? [];
  const evidence = evidenceQuery.data ?? [];
  const hypotheses = hypothesesQuery.data ?? [];
  const remediations = remediationsQuery.data ?? [];
  const executions = executionsQuery.data ?? [];
  const verifications = verificationsQuery.data ?? [];
  const comms = commsQuery.data ?? [];
  const auditEntries = auditQuery.data?.items ?? [];
  const chainValid = auditQuery.data?.chain_valid ?? true;

  const elapsedSec =
    incident.mttr_seconds !== null
      ? incident.mttr_seconds
      : Math.max(0, Math.floor((nowMs - new Date(incident.detected_at).getTime()) / 1000));

  const topHypothesis = hypotheses[0];
  const affectedServiceIds = Array.from(
    new Set([
      ...(topHypothesis?.affected_service_ids_json ?? []),
      ...events.map((e) => e.service_id).filter((id): id is string => Boolean(id)),
    ]),
  );

  const incidentSseFeed = liveFeed.filter((e) => e.incident_id === incidentId);

  const tabs: Array<{ id: WarRoomTab; label: string; count: number; icon: typeof Cpu }> = [
    { id: 'overview', label: 'Overview & Agents', count: hypotheses.length, icon: Cpu },
    {
      id: 'timeline',
      label: 'Timeline & Evidence',
      count: events.length + evidence.length,
      icon: FileSearch,
    },
    { id: 'remediation', label: 'Remediation & Recovery', count: remediations.length, icon: Wrench },
    { id: 'comms', label: 'Communications', count: comms.length, icon: MessageSquare },
    { id: 'audit', label: 'Audit Trail', count: auditEntries.length, icon: ShieldCheck },
  ];

  const renderPrimaryCta = () => {
    if (incident.status === 'detected' || incident.status === 'correlating') {
      return (
        <button
          type="button"
          disabled={!responderAllowed || investigateMutation.isPending}
          title={responderAllowed ? 'Dispatch 4 parallel agents' : 'Requires responder, approver, or admin role'}
          onClick={() => investigateMutation.mutate()}
          className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
        >
          <Cpu className="h-3.5 w-3.5" />
          Start Investigation
        </button>
      );
    }

    if (incident.status === 'rca_ready') {
      return (
        <button
          type="button"
          disabled={!responderAllowed || proposeMutation.isPending}
          title={responderAllowed ? 'Generate remediation proposal' : 'Requires responder, approver, or admin role'}
          onClick={() => proposeMutation.mutate(topHypothesis?.id)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
        >
          <Sparkles className="h-3.5 w-3.5" />
          Propose Remediation
        </button>
      );
    }

    if (incident.status === 'resolved') {
      return (
        <button
          type="button"
          disabled={!responderAllowed || postmortemMutation.isPending}
          title={
            responderAllowed
              ? 'Generate postmortem, index in ChromaDB, and close incident'
              : 'Requires responder, approver, or admin role'
          }
          onClick={() => postmortemMutation.mutate()}
          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
        >
          <BookCheck className="h-3.5 w-3.5" />
          {postmortemMutation.isPending ? 'Generating Postmortem...' : 'Generate Postmortem'}
        </button>
      );
    }

    return null;
  };

  return (
    <div className="space-y-5">
      {/* Header Card */}
      <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2.5">
              <Link
                to="/incidents"
                className="inline-flex items-center gap-1 rounded border border-[#1F2937] bg-[#0B1120] px-2 py-1 text-[11px] text-slate-300 hover:border-slate-600"
              >
                <ArrowLeft className="h-3 w-3" />
                Incidents
              </Link>
              <span className="font-mono-telemetry text-sm font-bold text-cyan-300">
                {incident.incident_key}
              </span>
              <SeverityBadge severity={incident.severity} />
              <IncidentStatusBadge status={incident.status} />
              {incident.scenario_id ? (
                <span className="font-mono-telemetry rounded border border-slate-700 bg-[#0B1120] px-2 py-0.5 text-[11px] text-slate-300">
                  {incident.scenario_id}
                </span>
              ) : null}
              <span className="font-mono-telemetry inline-flex items-center gap-1 rounded border border-[#1F2937] bg-[#0B1120] px-2 py-0.5 text-[11px] text-slate-300">
                <Clock className="h-3 w-3 text-cyan-400" />
                {incident.mttr_seconds !== null ? 'MTTR: ' : 'Elapsed: '}
                {formatSec(elapsedSec)}
              </span>
            </div>

            <h1 className="mt-2.5 text-lg font-bold tracking-tight text-slate-100">
              {incident.title}
            </h1>
            <p className="mt-1 text-xs text-slate-400">{incident.summary}</p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {renderPrimaryCta()}
            {incident.status !== 'closed' ? (
              <button
                type="button"
                disabled={!responderAllowed || investigateMutation.isPending}
                title={
                  responderAllowed
                    ? 'Run manual reinvestigation'
                    : 'Requires responder, approver, or admin role'
                }
                onClick={() => investigateMutation.mutate()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#1F2937] bg-[#0B1120] px-3 py-2 text-xs font-medium text-slate-200 hover:border-slate-600 disabled:cursor-not-allowed disabled:text-slate-600"
              >
                <RotateCw className="h-3.5 w-3.5" />
                Re-investigate
              </button>
            ) : null}
          </div>
        </div>

        <div className="mt-4">
          <LifecycleStepper status={incident.status} />
        </div>

        {investigateMutation.error ? (
          <div className="mt-3">
            <ErrorBanner error={investigateMutation.error} />
          </div>
        ) : null}
        {proposeMutation.error ? (
          <div className="mt-3">
            <ErrorBanner error={proposeMutation.error} />
          </div>
        ) : null}
        {postmortemMutation.error ? (
          <div className="mt-3">
            <ErrorBanner error={postmortemMutation.error} />
          </div>
        ) : null}

        {incidentSseFeed.length > 0 ? (
          <div className="font-mono-telemetry mt-3 flex items-center gap-2 overflow-x-auto rounded border border-cyan-500/25 bg-[#0B1120] px-3 py-1.5 text-[11px] text-cyan-200">
            <span className="shrink-0 font-semibold text-cyan-400">LIVE SSE:</span>
            <span className="truncate">
              {incidentSseFeed[0].event_type} ({incidentSseFeed[0].actor}) @{' '}
              {new Date(incidentSseFeed[0].timestamp).toLocaleTimeString()}
            </span>
          </div>
        ) : null}
      </div>

      {/* Sub-navigation Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-[#1F2937] pb-3">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`inline-flex items-center gap-2 rounded-lg border px-3.5 py-2 text-xs font-medium transition ${
                isActive
                  ? 'border-cyan-500/50 bg-cyan-500/15 text-cyan-200'
                  : 'border-[#1F2937] bg-[#111827] text-slate-400 hover:text-slate-200'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              <span>{tab.label}</span>
              <span className="font-mono-telemetry rounded bg-[#0B1120] px-1.5 py-0.5 text-[10px] text-slate-300">
                {tab.count}
              </span>
            </button>
          );
        })}
      </div>

      {/* Tab Content */}
      {activeTab === 'overview' ? (
        <div className="space-y-6">
          <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-5">
            <AgentInvestigationBoard
              runs={investigations}
              isLoading={investigationsQuery.isLoading}
              onStartInvestigation={() => investigateMutation.mutate()}
              canTrigger={responderAllowed}
            />
          </div>

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
            <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-5 xl:col-span-7">
              <RcaHypothesesPanel
                hypotheses={hypotheses}
                isLoading={hypothesesQuery.isLoading}
                onProposeRemediation={(hypId) => proposeMutation.mutate(hypId)}
                canPropose={responderAllowed && incident.status === 'rca_ready'}
                proposing={proposeMutation.isPending}
              />
            </div>

            <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-5 xl:col-span-5">
              <h3 className="mb-2 text-sm font-semibold text-slate-100">
                Service Blast Radius
              </h3>
              <ServiceTopologyGraph
                nodes={graphQuery.data?.nodes ?? []}
                edges={graphQuery.data?.edges ?? []}
                primaryServiceId={incident.primary_service_id}
                affectedServiceIds={affectedServiceIds}
                heightClass="h-80"
              />
            </div>
          </div>
        </div>
      ) : null}

      {activeTab === 'timeline' ? (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
          <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-5">
            <EventTimeline
              events={events}
              isLoading={eventsQuery.isLoading}
              onInspectArtifact={(id) => setInspectArtifactId(id)}
            />
          </div>
          <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-5">
            <EvidenceExplorer
              evidence={evidence}
              isLoading={evidenceQuery.isLoading}
              onInspectArtifact={(id) => setInspectArtifactId(id)}
            />
          </div>
        </div>
      ) : null}

      {activeTab === 'remediation' ? (
        <div className="space-y-6">
          <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-5">
            <RemediationPanel
              incidentId={incidentId}
              remediations={remediations}
              isLoading={remediationsQuery.isLoading}
              canProposeNow={incident.status === 'rca_ready'}
            />
          </div>
          <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-5">
            <ExecutionRecoveryPanel
              executions={executions}
              verifications={verifications}
              isLoading={executionsQuery.isLoading || verificationsQuery.isLoading}
              onInspectArtifact={(id) => setInspectArtifactId(id)}
            />
          </div>
        </div>
      ) : null}

      {activeTab === 'comms' ? (
        <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-5">
          <StakeholderCommsPanel
            incidentId={incidentId}
            updates={comms}
            isLoading={commsQuery.isLoading}
          />
        </div>
      ) : null}

      {activeTab === 'audit' ? (
        <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-5">
          <AuditTimelinePanel
            entries={auditEntries}
            chainValid={chainValid}
            isLoading={auditQuery.isLoading}
          />
        </div>
      ) : null}

      <ArtifactModal
        artifactId={inspectArtifactId}
        onClose={() => setInspectArtifactId(null)}
      />
    </div>
  );
}
