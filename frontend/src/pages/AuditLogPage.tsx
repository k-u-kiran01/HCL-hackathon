import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { api } from '../api/provider';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { AuditTimelinePanel } from '../components/warroom/AuditTimelinePanel';

export function AuditLogPage() {
  const [actorType, setActorType] = useState<string>('');
  const [actionFilter, setActionFilter] = useState<string>('');
  const [offset, setOffset] = useState(0);
  const limit = 25;

  const auditQuery = useQuery({
    queryKey: ['audit-global', { actorType, actionFilter, offset }],
    queryFn: () =>
      api.listAuditLogs({
        actor_type: (actorType || undefined) as 'user' | 'agent' | 'system' | undefined,
        action: actionFilter.trim() || undefined,
        limit,
        offset,
      }),
  });

  const entries = auditQuery.data?.items ?? [];
  const total = auditQuery.data?.total ?? 0;
  const chainValid = auditQuery.data?.chain_valid ?? true;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-100">
            Global Immutable Audit Log
          </h1>
          <p className="mt-0.5 text-xs text-slate-400">
            Append-only cryptographic ledger across all incidents, approvals, executions, and system events.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter by actor type"
            value={actorType}
            onChange={(e) => {
              setActorType(e.target.value);
              setOffset(0);
            }}
            className="rounded-lg border border-[#1F2937] bg-[#111827] px-3 py-2 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
          >
            <option value="">All Actors</option>
            <option value="user">User</option>
            <option value="agent">Agent</option>
            <option value="system">System</option>
          </select>

          <input
            type="text"
            value={actionFilter}
            onChange={(e) => {
              setActionFilter(e.target.value);
              setOffset(0);
            }}
            placeholder="Filter action (e.g. approved)"
            className="rounded-lg border border-[#1F2937] bg-[#111827] px-3 py-2 text-xs text-slate-200 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
          />
        </div>
      </div>

      {auditQuery.error ? (
        <ErrorBanner error={auditQuery.error} onRetry={() => void auditQuery.refetch()} />
      ) : null}

      <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-5">
        <AuditTimelinePanel
          entries={entries}
          chainValid={chainValid}
          isLoading={auditQuery.isLoading}
        />

        {total > limit ? (
          <div className="mt-4 flex items-center justify-between border-t border-[#1F2937] pt-3 text-xs text-slate-400">
            <span className="font-mono-telemetry">
              Showing {offset + 1}–{Math.min(offset + limit, total)} of {total}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - limit))}
                className="rounded border border-[#1F2937] bg-[#0B1120] px-3 py-1 text-slate-200 disabled:opacity-40"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={offset + limit >= total}
                onClick={() => setOffset(offset + limit)}
                className="rounded border border-[#1F2937] bg-[#0B1120] px-3 py-1 text-slate-200 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
