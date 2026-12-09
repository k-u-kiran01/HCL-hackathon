import { useQuery } from '@tanstack/react-query';
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  Clock,
  Flame,
  Search,
  ShieldAlert,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/provider';
import { EmptyState } from '../components/common/EmptyState';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { IncidentStatusBadge, SeverityBadge } from '../components/common/StatusBadge';
import { ScenarioTriggerModal } from '../components/scenarios/ScenarioTriggerModal';
import { canRespond, useAuthStore } from '../store/authStore';
import { useWarRoomStore } from '../store/warRoomStore';
import type { IncidentStatus, SeverityLevel } from '../types/contracts';

const ALL_STATUSES: IncidentStatus[] = [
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
  'closed',
];

function formatDurationSeconds(seconds: number): string {
  if (seconds < 60) return `${seconds}s`;
  const mins = Math.floor(seconds / 60);
  const rem = seconds % 60;
  return `${mins}m ${rem}s`;
}

export function IncidentListPage() {
  const user = useAuthStore((s) => s.user);
  const responderAllowed = canRespond(user);
  const liveFeed = useWarRoomStore((s) => s.liveFeed);

  const [statusFilter, setStatusFilter] = useState<string>('');
  const [severityFilter, setSeverityFilter] = useState<string>('');
  const [serviceFilter, setServiceFilter] = useState<string>('');
  const [search, setSearch] = useState<string>('');
  const [scenarioModalOpen, setScenarioModalOpen] = useState(false);
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const servicesQuery = useQuery({
    queryKey: ['services'],
    queryFn: () => api.listServices(),
  });

  const incidentsQuery = useQuery({
    queryKey: ['incidents', { statusFilter, severityFilter, serviceFilter, search }],
    queryFn: () =>
      api.listIncidents({
        status: (statusFilter || undefined) as IncidentStatus | undefined,
        severity: (severityFilter || undefined) as SeverityLevel | undefined,
        service_id: serviceFilter || undefined,
        search: search.trim() || undefined,
        limit: 50,
        offset: 0,
      }),
  });

  const incidents = incidentsQuery.data?.items ?? [];
  const activeCount = incidents.filter((i) => i.status !== 'resolved' && i.status !== 'closed').length;
  const sev12Count = incidents.filter(
    (i) => (i.severity === 'sev1' || i.severity === 'sev2') && i.status !== 'closed',
  ).length;
  const pendingApprovalCount = incidents.filter((i) => i.status === 'pending_approval').length;
  const resolvedWithMttr = incidents.filter((i) => i.mttr_seconds !== null);
  const avgMttr =
    resolvedWithMttr.length > 0
      ? Math.round(
          resolvedWithMttr.reduce((acc, i) => acc + (i.mttr_seconds ?? 0), 0) /
            resolvedWithMttr.length,
        )
      : null;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-100">
            Incident Command Center
          </h1>
          <p className="mt-0.5 text-xs text-slate-400">
            Real-time correlated incident stream, parallel AI triage, and HITL remediation governance.
          </p>
        </div>

        <button
          type="button"
          disabled={!responderAllowed}
          title={
            responderAllowed
              ? 'Replay synthetic incident scenario'
              : 'Requires responder, approver, or admin role'
          }
          onClick={() => setScenarioModalOpen(true)}
          className="inline-flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
        >
          <Flame className="h-4 w-4" />
          Launch Synthetic Scenario
        </button>
      </div>

      {/* KPI Tiles */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Active Incidents</span>
            <Activity className="h-4 w-4 text-cyan-400" />
          </div>
          <div className="font-mono-telemetry mt-2 text-2xl font-bold text-slate-100">
            {activeCount}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            {incidentsQuery.data?.total ?? 0} total recorded
          </div>
        </div>

        <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>SEV1 / SEV2 Critical</span>
            <AlertTriangle className="h-4 w-4 text-red-400" />
          </div>
          <div className="font-mono-telemetry mt-2 text-2xl font-bold text-red-400">
            {sev12Count}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">High-priority outages</div>
        </div>

        <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Pending Human Approval</span>
            <ShieldAlert className="h-4 w-4 text-amber-400" />
          </div>
          <div className="font-mono-telemetry mt-2 text-2xl font-bold text-amber-300">
            {pendingApprovalCount}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">HITL SHA-256 gate active</div>
        </div>

        <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Observed Mean TTR</span>
            <Clock className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="font-mono-telemetry mt-2 text-2xl font-bold text-emerald-400">
            {avgMttr !== null ? formatDurationSeconds(avgMttr) : '--'}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            {resolvedWithMttr.length} resolved incidents
          </div>
        </div>
      </div>

      {/* Live SSE Ticker */}
      {liveFeed.length > 0 ? (
        <div className="flex items-center gap-3 overflow-x-auto rounded-lg border border-cyan-500/30 bg-[#111827] px-4 py-2 text-xs">
          <span className="font-mono-telemetry shrink-0 rounded bg-cyan-500/15 px-2 py-0.5 text-[10px] font-semibold text-cyan-300 uppercase">
            LIVE STREAM
          </span>
          <span className="font-mono-telemetry truncate text-slate-300">
            [{liveFeed[0].event_type}] {liveFeed[0].actor} — {JSON.stringify(liveFeed[0].payload)}
          </span>
        </div>
      ) : null}

      {/* Filter Bar */}
      <div className="grid grid-cols-1 gap-3 rounded-xl border border-[#1F2937] bg-[#111827] p-3.5 md:grid-cols-4">
        <div className="relative">
          <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-500" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search key, title, service..."
            className="w-full rounded-lg border border-[#1F2937] bg-[#0B1120] py-2 pr-3 pl-9 text-xs text-slate-200 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
          />
        </div>

        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-[#1F2937] bg-[#0B1120] px-3 py-2 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
        >
          <option value="">All Statuses</option>
          {ALL_STATUSES.map((st) => (
            <option key={st} value={st}>
              {st.replace(/_/g, ' ').toUpperCase()}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by severity"
          value={severityFilter}
          onChange={(e) => setSeverityFilter(e.target.value)}
          className="rounded-lg border border-[#1F2937] bg-[#0B1120] px-3 py-2 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
        >
          <option value="">All Severities</option>
          <option value="sev1">SEV1 (Critical)</option>
          <option value="sev2">SEV2 (High)</option>
          <option value="sev3">SEV3 (Medium)</option>
          <option value="sev4">SEV4 (Low)</option>
        </select>

        <select
          aria-label="Filter by service"
          value={serviceFilter}
          onChange={(e) => setServiceFilter(e.target.value)}
          className="rounded-lg border border-[#1F2937] bg-[#0B1120] px-3 py-2 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
        >
          <option value="">All Services</option>
          {(servicesQuery.data ?? []).map((svc) => (
            <option key={svc.id} value={svc.id}>
              {svc.name}
            </option>
          ))}
        </select>
      </div>

      {/* Incident List */}
      {incidentsQuery.error ? (
        <ErrorBanner
          error={incidentsQuery.error}
          onRetry={() => void incidentsQuery.refetch()}
        />
      ) : null}

      {incidentsQuery.isLoading ? (
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-24 animate-pulse rounded-xl border border-[#1F2937] bg-[#111827]" />
          ))}
        </div>
      ) : incidents.length === 0 ? (
        <EmptyState
          title="No incidents match your filters"
          description="Launch a synthetic scenario (SCN-01 through SCN-04) or clear your active filters."
          action={
            responderAllowed ? (
              <button
                type="button"
                onClick={() => setScenarioModalOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
              >
                <Flame className="h-3.5 w-3.5" />
                Launch Scenario
              </button>
            ) : undefined
          }
        />
      ) : (
        <div className="space-y-3">
          {incidents.map((inc) => {
            const elapsedSec =
              inc.mttr_seconds !== null
                ? inc.mttr_seconds
                : Math.max(0, Math.floor((nowMs - new Date(inc.detected_at).getTime()) / 1000));

            return (
              <Link
                key={inc.id}
                to={`/incidents/${inc.id}`}
                className="block rounded-xl border border-[#1F2937] bg-[#111827] p-4 transition hover:border-cyan-500/50 hover:bg-[#161F33]"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono-telemetry text-xs font-bold text-cyan-300">
                        {inc.incident_key}
                      </span>
                      <SeverityBadge severity={inc.severity} />
                      <IncidentStatusBadge status={inc.status} />
                      {inc.scenario_id ? (
                        <span className="font-mono-telemetry rounded border border-slate-700 bg-[#0B1120] px-1.5 py-0.5 text-[10px] text-slate-300">
                          {inc.scenario_id}
                        </span>
                      ) : null}
                      {inc.primary_service_name ? (
                        <span className="font-mono-telemetry rounded border border-indigo-500/30 bg-indigo-500/10 px-2 py-0.5 text-[11px] text-indigo-300">
                          {inc.primary_service_name}
                        </span>
                      ) : null}
                    </div>
                    <h2 className="mt-1.5 text-sm font-semibold text-slate-100">{inc.title}</h2>
                    <p className="mt-1 line-clamp-2 text-xs text-slate-400">{inc.summary}</p>
                  </div>

                  <div className="flex shrink-0 flex-col items-end gap-2">
                    <div className="inline-flex items-center gap-1 text-xs font-medium text-cyan-300">
                      <span>Open War Room</span>
                      <ArrowUpRight className="h-3.5 w-3.5" />
                    </div>
                    <div className="font-mono-telemetry flex items-center gap-3 text-[11px] text-slate-400">
                      <span>v{inc.version}</span>
                      <span>{inc.event_count ?? 0} events</span>
                      <span className={inc.mttr_seconds !== null ? 'text-emerald-400' : 'text-amber-300'}>
                        {inc.mttr_seconds !== null ? 'MTTR ' : 'ELAPSED '}
                        {formatDurationSeconds(elapsedSec)}
                      </span>
                    </div>
                  </div>
                </div>
              </Link>
            );
          })}
        </div>
      )}

      <ScenarioTriggerModal
        open={scenarioModalOpen}
        onClose={() => setScenarioModalOpen(false)}
      />
    </div>
  );
}
