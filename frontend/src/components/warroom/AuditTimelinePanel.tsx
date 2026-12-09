import { ShieldAlert, ShieldCheck } from 'lucide-react';
import type { AuditLogEntry } from '../../types/contracts';
import { EmptyState } from '../common/EmptyState';

export interface AuditTimelinePanelProps {
  entries: AuditLogEntry[];
  chainValid: boolean;
  isLoading?: boolean;
}

export function AuditTimelinePanel({
  entries,
  chainValid,
  isLoading = false,
}: AuditTimelinePanelProps) {
  if (isLoading) {
    return <div className="h-36 animate-pulse rounded-xl bg-slate-800/60" />;
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-100">
            Immutable Hash-Chained Audit Trail
          </h3>
          <p className="text-xs text-slate-400">
            Every human, agent, and system transition is linked by cryptographic SHA-256 chain hashes.
          </p>
        </div>

        <div
          className={`font-mono-telemetry inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold ${
            chainValid
              ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
              : 'border-red-500/50 bg-red-500/15 text-red-300'
          }`}
        >
          {chainValid ? (
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
          ) : (
            <ShieldAlert className="h-4 w-4 text-red-400" />
          )}
          <span>chain_valid: {String(chainValid)}</span>
        </div>
      </div>

      {entries.length === 0 ? (
        <EmptyState
          title="No audit entries recorded"
          description="Audit events appear automatically as actions occur."
        />
      ) : (
        <div className="space-y-2.5">
          {entries.map((entry) => (
            <div
              key={entry.id}
              className="rounded-lg border border-[#1F2937] bg-[#0B1120] p-3.5 text-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono-telemetry rounded border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 text-[11px] font-semibold text-cyan-300">
                    {entry.action}
                  </span>
                  <span className="font-mono-telemetry text-slate-300">
                    {entry.actor_type}:{entry.actor_id}
                  </span>
                  <span className="font-mono-telemetry text-slate-500">
                    → {entry.resource_type}/{entry.resource_id}
                  </span>
                </div>
                <span className="font-mono-telemetry text-[11px] text-slate-500">
                  {new Date(entry.created_at).toLocaleString()}
                </span>
              </div>

              <pre className="font-mono-telemetry mt-2 overflow-x-auto rounded bg-[#111827] p-2 text-[11px] text-slate-300">
                {JSON.stringify(entry.details_json)}
              </pre>

              <div className="font-mono-telemetry mt-2 flex flex-wrap gap-4 text-[10px] text-slate-500">
                <span>prev: {entry.prev_hash.slice(0, 16)}...</span>
                <span className="text-emerald-400/80">hash: {entry.entry_hash.slice(0, 16)}...</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
