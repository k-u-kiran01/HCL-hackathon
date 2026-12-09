import { Activity, AlertCircle, BookOpen, Cpu, FileSearch, Shield } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import type { AgentFinding, AgentName, InvestigationRun } from '../../types/contracts';
import { EmptyState } from '../common/EmptyState';
import { AgentStatusBadge } from '../common/StatusBadge';

const SPECIALIST_META: Record<
  Extract<
    AgentName,
    'monitoring_agent' | 'log_analysis_agent' | 'security_agent' | 'knowledge_retrieval_agent'
  >,
  { label: string; subtitle: string; icon: ReactNode }
> = {
  monitoring_agent: {
    label: 'Monitoring Agent',
    subtitle: 'Metrics, resource saturation & deploy deltas',
    icon: <Activity className="h-4 w-4 text-cyan-400" />,
  },
  log_analysis_agent: {
    label: 'Log Analysis Agent',
    subtitle: 'Error signature clustering & distractor filtering',
    icon: <FileSearch className="h-4 w-4 text-violet-400" />,
  },
  security_agent: {
    label: 'Security Agent',
    subtitle: 'Auth ratios, WAF signals & suspicious CIDRs',
    icon: <Shield className="h-4 w-4 text-amber-400" />,
  },
  knowledge_retrieval_agent: {
    label: 'Knowledge Retrieval Agent',
    subtitle: 'ChromaDB RAG runbooks & past postmortems',
    icon: <BookOpen className="h-4 w-4 text-emerald-400" />,
  },
};

const SPECIALIST_ORDER: Array<keyof typeof SPECIALIST_META> = [
  'monitoring_agent',
  'log_analysis_agent',
  'security_agent',
  'knowledge_retrieval_agent',
];

export interface AgentInvestigationBoardProps {
  runs: InvestigationRun[];
  isLoading?: boolean;
  onStartInvestigation?: () => void;
  canTrigger?: boolean;
}

export function AgentInvestigationBoard({
  runs,
  isLoading = false,
  onStartInvestigation,
  canTrigger = false,
}: AgentInvestigationBoardProps) {
  const [selectedRunId, setSelectedRunId] = useState<string>('');

  if (isLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="h-44 animate-pulse rounded-xl bg-slate-800/60" />
        ))}
      </div>
    );
  }

  if (runs.length === 0) {
    return (
      <EmptyState
        title="No AI Investigation Runs Yet"
        description="Start a parallel 4-agent LangGraph investigation to gather grounded evidence across metrics, logs, security, and historical knowledge."
        icon={<Cpu className="h-5 w-5" />}
        action={
          onStartInvestigation ? (
            <button
              type="button"
              disabled={!canTrigger}
              title={canTrigger ? 'Start investigation' : 'Requires responder, approver, or admin role'}
              onClick={onStartInvestigation}
              className="rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
            >
              Start Investigation
            </button>
          ) : undefined
        }
      />
    );
  }

  const sortedRuns = [...runs].sort((a, b) => b.run_number - a.run_number);
  const activeRun = sortedRuns.find((r) => r.id === selectedRunId) ?? sortedRuns[0];
  const findingsByAgent = new Map<AgentName, AgentFinding>();
  for (const f of activeRun.agent_findings ?? []) {
    findingsByAgent.set(f.agent_name, f);
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-100">
            Parallel Multi-Agent Investigation Board
          </h3>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-400">
            <span className="font-mono-telemetry rounded border border-slate-700 bg-[#0B1120] px-2 py-0.5 text-[11px] text-cyan-300">
              Run #{activeRun.run_number}
            </span>
            <span className="font-mono-telemetry rounded border border-slate-700 bg-[#0B1120] px-2 py-0.5 text-[11px] text-slate-300">
              trigger: {activeRun.trigger_reason}
            </span>
            <span className="font-mono-telemetry rounded border border-slate-700 bg-[#0B1120] px-2 py-0.5 text-[11px] text-slate-300">
              status: {activeRun.status}
            </span>
          </div>
        </div>

        {sortedRuns.length > 1 ? (
          <select
            aria-label="Select investigation run"
            value={activeRun.id}
            onChange={(e) => setSelectedRunId(e.target.value)}
            className="rounded-lg border border-[#1F2937] bg-[#0B1120] px-3 py-1.5 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
          >
            {sortedRuns.map((run) => (
              <option key={run.id} value={run.id}>
                Run #{run.run_number} ({run.trigger_reason} — {run.status})
              </option>
            ))}
          </select>
        ) : null}
      </div>

      {activeRun.feedback_text ? (
        <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-200">
          <span className="font-semibold">Engineer Reinvestigation Feedback: </span>
          <span>{activeRun.feedback_text}</span>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {SPECIALIST_ORDER.map((agentKey) => {
          const meta = SPECIALIST_META[agentKey];
          const finding = findingsByAgent.get(agentKey);
          const totalTokens =
            (finding?.token_usage_json?.prompt_tokens ?? 0) +
            (finding?.token_usage_json?.completion_tokens ?? 0);

          return (
            <div
              key={agentKey}
              data-testid={`agent-card-${agentKey}`}
              className="flex flex-col justify-between rounded-xl border border-[#1F2937] bg-[#0B1120] p-4"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="rounded-lg border border-[#1F2937] bg-[#111827] p-2">
                      {meta.icon}
                    </div>
                    <div>
                      <div className="text-xs font-semibold text-slate-100">{meta.label}</div>
                      <div className="text-[11px] text-slate-500">{meta.subtitle}</div>
                    </div>
                  </div>
                  <AgentStatusBadge status={finding?.status ?? 'pending'} />
                </div>

                <p className="mt-3 text-xs leading-relaxed text-slate-300">
                  {finding?.summary || 'Waiting for LangGraph fan-out dispatch...'}
                </p>

                {finding && finding.relevant_services_json.length > 0 ? (
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {finding.relevant_services_json.map((svc) => (
                      <span
                        key={svc}
                        className="font-mono-telemetry rounded border border-slate-700 bg-[#111827] px-1.5 py-0.5 text-[10px] text-slate-300"
                      >
                        {svc}
                      </span>
                    ))}
                  </div>
                ) : null}

                {finding && finding.limitations_json.length > 0 ? (
                  <div className="mt-2.5 space-y-1 rounded border border-amber-500/30 bg-amber-500/5 p-2 text-[11px] text-amber-200/90">
                    <div className="flex items-center gap-1 font-semibold text-amber-300">
                      <AlertCircle className="h-3 w-3" />
                      Limitations
                    </div>
                    {finding.limitations_json.map((lim, i) => (
                      <div key={i}>• {lim}</div>
                    ))}
                  </div>
                ) : null}
              </div>

              <div className="font-mono-telemetry mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[#1F2937] pt-2.5 text-[11px] text-slate-400">
                <span>
                  conf:{' '}
                  <strong className="text-cyan-300">
                    {finding ? `${Math.round(finding.confidence * 100)}%` : '--'}
                  </strong>
                </span>
                <span>
                  latency: {finding?.latency_ms !== null && finding?.latency_ms !== undefined ? `${finding.latency_ms}ms` : '--'}
                </span>
                <span>tokens: {totalTokens > 0 ? totalTokens : '--'}</span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
