import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BarChart3, CheckCircle2, Clock, Play, Target } from 'lucide-react';
import { useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api/provider';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { canRespond, useAuthStore } from '../store/authStore';
import type { EvaluationMode } from '../types/contracts';

const EVAL_SCENARIOS = ['SCN-01', 'SCN-02', 'SCN-03', 'SCN-04', 'SCN-01-R'];

export function EvaluationDashboardPage() {
  const user = useAuthStore((s) => s.user);
  const responderAllowed = canRespond(user);
  const queryClient = useQueryClient();

  const [scenarioId, setScenarioId] = useState('SCN-01');
  const [mode, setMode] = useState<EvaluationMode>('agent_assisted');

  const summaryQuery = useQuery({
    queryKey: ['evaluations-summary'],
    queryFn: () => api.getEvaluationSummary(),
  });

  const runsQuery = useQuery({
    queryKey: ['evaluations'],
    queryFn: () => api.listEvaluations({ limit: 50, offset: 0 }),
  });

  const runMutation = useMutation({
    mutationFn: () => api.runEvaluation({ scenario_id: scenarioId, mode }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['evaluations'] });
      void queryClient.invalidateQueries({ queryKey: ['evaluations-summary'] });
    },
  });

  const summary = summaryQuery.data;
  const runs = runsQuery.data?.items ?? [];

  const chartData = (summary?.by_scenario ?? []).map((row) => ({
    scenario: row.scenario_id,
    'Agent-Assisted (s)': row.agent_assisted_mttr_seconds ?? 0,
    'Manual Baseline (s)': row.manual_baseline_mttr_seconds ?? 0,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-100">
            MTTR & RCA Accuracy Evaluation Dashboard
          </h1>
          <p className="mt-0.5 text-xs text-slate-400">
            Reproducible comparison of live Agent-Assisted War Room timings against auditable manual baseline workflows.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Evaluation scenario"
            value={scenarioId}
            onChange={(e) => setScenarioId(e.target.value)}
            className="rounded-lg border border-[#1F2937] bg-[#111827] px-3 py-2 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
          >
            {EVAL_SCENARIOS.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>

          <select
            aria-label="Evaluation mode"
            value={mode}
            onChange={(e) => setMode(e.target.value as EvaluationMode)}
            className="rounded-lg border border-[#1F2937] bg-[#111827] px-3 py-2 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
          >
            <option value="agent_assisted">agent_assisted</option>
            <option value="manual_baseline">manual_baseline</option>
          </select>

          <button
            type="button"
            disabled={!responderAllowed || runMutation.isPending}
            title={
              responderAllowed
                ? 'Execute reproducible evaluation run'
                : 'Requires responder, approver, or admin role'
            }
            onClick={() => runMutation.mutate()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
          >
            <Play className="h-3.5 w-3.5" />
            {runMutation.isPending ? 'Running Eval...' : 'Run Evaluation'}
          </button>
        </div>
      </div>

      {summaryQuery.error ? <ErrorBanner error={summaryQuery.error} /> : null}
      {runsQuery.error ? <ErrorBanner error={runsQuery.error} /> : null}
      {runMutation.error ? <ErrorBanner error={runMutation.error} /> : null}

      {/* KPI Summary */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Agent-Assisted Avg MTTR</span>
            <Clock className="h-4 w-4 text-cyan-400" />
          </div>
          <div className="font-mono-telemetry mt-2 text-2xl font-bold text-cyan-300">
            {summary ? `${summary.agent_assisted_avg_mttr_seconds}s` : '--'}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            vs {summary ? `${summary.manual_baseline_avg_mttr_seconds}s` : '--'} manual baseline
          </div>
        </div>

        <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>MTTR Reduction</span>
            <BarChart3 className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="font-mono-telemetry mt-2 text-2xl font-bold text-emerald-400">
            {summary ? `${summary.mttr_reduction_pct}%` : '--'}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">End-to-end resolution speedup</div>
        </div>

        <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>RCA Precision@1</span>
            <Target className="h-4 w-4 text-violet-400" />
          </div>
          <div className="font-mono-telemetry mt-2 text-2xl font-bold text-violet-300">
            {summary ? `${Math.round(summary.precision_at_1_rate * 100)}%` : '--'}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            Avg match score: {summary ? summary.avg_rca_match_score.toFixed(2) : '--'}
          </div>
        </div>

        <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Recovery Success Rate</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="font-mono-telemetry mt-2 text-2xl font-bold text-emerald-300">
            {summary ? `${Math.round(summary.recovery_success_rate * 100)}%` : '--'}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            {summary?.total_runs ?? 0} total evaluation runs
          </div>
        </div>
      </div>

      {/* Recharts MTTR Comparison */}
      <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-5">
        <h2 className="mb-4 text-sm font-semibold text-slate-100">
          MTTR Comparison by Scenario (Seconds — Lower is Better)
        </h2>
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 8, right: 20, left: 0, bottom: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1F2937" />
              <XAxis dataKey="scenario" stroke="#94A3B8" fontSize={12} />
              <YAxis stroke="#94A3B8" fontSize={12} />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0B1120',
                  border: '1px solid #1F2937',
                  borderRadius: '8px',
                  fontSize: '12px',
                  color: '#F1F5F9',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '12px' }} />
              <Bar dataKey="Agent-Assisted (s)" fill="#06B6D4" radius={[4, 4, 0, 0]} />
              <Bar dataKey="Manual Baseline (s)" fill="#64748B" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Run History Table */}
      <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-5">
        <h2 className="mb-3 text-sm font-semibold text-slate-100">Evaluation Runs</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#1F2937] text-[11px] text-slate-400 uppercase">
                <th className="py-2 pr-3">Scenario</th>
                <th className="py-2 pr-3">Mode</th>
                <th className="py-2 pr-3">Precision@1</th>
                <th className="py-2 pr-3">Match</th>
                <th className="py-2 pr-3">Detect→RCA</th>
                <th className="py-2 pr-3">Total MTTR</th>
                <th className="py-2">Recovery</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1F2937]">
              {runs.map((run) => (
                <tr key={run.id} className="hover:bg-[#161F33]">
                  <td className="font-mono-telemetry py-2.5 pr-3 font-semibold text-cyan-300">
                    {run.scenario_id}
                  </td>
                  <td className="font-mono-telemetry py-2.5 pr-3 text-slate-300">{run.mode}</td>
                  <td className="font-mono-telemetry py-2.5 pr-3">
                    <span className={run.precision_at_1 ? 'text-emerald-400' : 'text-red-400'}>
                      {run.precision_at_1 ? 'HIT' : 'MISS'}
                    </span>
                  </td>
                  <td className="font-mono-telemetry py-2.5 pr-3 text-slate-200">
                    {run.rca_match_score.toFixed(2)}
                  </td>
                  <td className="font-mono-telemetry py-2.5 pr-3 text-slate-300">
                    {run.detection_to_rca_seconds}s
                  </td>
                  <td className="font-mono-telemetry py-2.5 pr-3 font-semibold text-slate-100">
                    {run.total_mttr_seconds}s
                  </td>
                  <td className="font-mono-telemetry py-2.5">
                    <span className={run.recovery_success ? 'text-emerald-400' : 'text-red-400'}>
                      {run.recovery_success ? 'PASSED' : 'FAILED'}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
