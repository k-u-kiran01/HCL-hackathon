import { AlertTriangle, CheckCircle2, Info, Sparkles } from 'lucide-react';
import type { RootCauseHypothesis } from '../../types/contracts';
import { EmptyState } from '../common/EmptyState';

export interface RcaHypothesesPanelProps {
  hypotheses: RootCauseHypothesis[];
  isLoading?: boolean;
  onProposeRemediation?: (hypothesisId: string) => void;
  canPropose?: boolean;
  proposing?: boolean;
}

export function RcaHypothesesPanel({
  hypotheses,
  isLoading = false,
  onProposeRemediation,
  canPropose = false,
  proposing = false,
}: RcaHypothesesPanelProps) {
  if (isLoading) {
    return (
      <div className="space-y-3">
        {[1, 2].map((i) => (
          <div key={i} className="h-32 animate-pulse rounded-xl bg-slate-800/60" />
        ))}
      </div>
    );
  }

  if (hypotheses.length === 0) {
    return (
      <EmptyState
        title="No Root Cause Hypotheses Generated"
        description="Ranked RCA hypotheses appear once the investigation agents finish aggregating verified evidence."
      />
    );
  }

  const sorted = [...hypotheses].sort((a, b) => a.rank - b.rank);

  return (
    <div className="space-y-4">
      <div>
        <h3 className="text-sm font-semibold text-slate-100">Ranked Root Cause Hypotheses</h3>
        <p className="text-xs text-slate-400">
          Ordered causal explanations scored with explicit, uncalibrated heuristic confidence breakdowns.
        </p>
      </div>

      <div className="space-y-3">
        {sorted.map((hyp) => {
          const pct = Math.round(hyp.confidence * 100);
          return (
            <div
              key={hyp.id}
              className={`rounded-xl border p-4 ${
                hyp.rank === 1
                  ? 'border-cyan-500/40 bg-[#0B1120]'
                  : 'border-[#1F2937] bg-[#0B1120]/80'
              }`}
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono-telemetry rounded bg-cyan-500/15 px-2 py-0.5 text-xs font-bold text-cyan-300">
                    RANK #{hyp.rank}
                  </span>
                  <span className="font-mono-telemetry rounded border border-slate-700 bg-[#111827] px-2 py-0.5 text-[10px] text-slate-300 uppercase">
                    {hyp.status}
                  </span>
                </div>

                {onProposeRemediation && hyp.status !== 'superseded' ? (
                  <button
                    type="button"
                    disabled={!canPropose || proposing}
                    title={
                      canPropose
                        ? 'Generate remediation proposal for this hypothesis'
                        : 'Requires responder, approver, or admin role'
                    }
                    onClick={() => onProposeRemediation(hyp.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25 disabled:cursor-not-allowed disabled:border-slate-700 disabled:bg-slate-800 disabled:text-slate-500"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    Propose Remediation
                  </button>
                ) : null}
              </div>

              <h4 className="mt-2.5 text-sm font-semibold text-slate-100">{hyp.title}</h4>
              <p className="mt-1 text-xs leading-relaxed text-slate-300">{hyp.description}</p>

              {/* Heuristic Confidence Bar + Explicit Basis */}
              <div className="mt-3 rounded-lg border border-[#1F2937] bg-[#111827] p-3">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-slate-200">Heuristic Confidence</span>
                  <span className="font-mono-telemetry font-bold text-cyan-300">{pct}%</span>
                </div>
                <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-slate-800">
                  <div
                    className={`h-full transition-all ${
                      pct >= 70 ? 'bg-emerald-400' : pct >= 40 ? 'bg-amber-400' : 'bg-red-400'
                    }`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
                <div className="mt-2 flex items-start gap-1.5 text-[11px] text-slate-400">
                  <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-cyan-400" />
                  <span className="font-mono-telemetry">{hyp.confidence_basis}</span>
                </div>
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-3 text-[11px]">
                <span className="inline-flex items-center gap-1 text-emerald-300">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {hyp.supporting_evidence_ids_json.length} supporting evidence
                </span>
                <span className="inline-flex items-center gap-1 text-amber-300">
                  <AlertTriangle className="h-3.5 w-3.5" />
                  {hyp.contradicting_evidence_ids_json.length} contradicting
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
