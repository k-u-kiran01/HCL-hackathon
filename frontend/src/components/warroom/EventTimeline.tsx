import { FileCode2, Filter } from 'lucide-react';
import { useState } from 'react';
import type { NormalizedEvent } from '../../types/contracts';
import { EmptyState } from '../common/EmptyState';
import { SeverityBadge } from '../common/StatusBadge';

export interface EventTimelineProps {
  events: NormalizedEvent[];
  isLoading?: boolean;
  onInspectArtifact: (artifactId: string) => void;
}

export function EventTimeline({
  events,
  isLoading = false,
  onInspectArtifact,
}: EventTimelineProps) {
  const [sourceFilter, setSourceFilter] = useState<string>('all');

  const filtered = events
    .filter((ev) => sourceFilter === 'all' || ev.source_type === sourceFilter)
    .sort((a, b) => new Date(a.occurred_at).getTime() - new Date(b.occurred_at).getTime());

  if (isLoading) {
    return (
      <div className="space-y-2.5">
        {[1, 2, 3].map((i) => (
          <div key={i} className="h-20 animate-pulse rounded-lg bg-slate-800/60" />
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-100">Correlated Event Timeline</h3>
          <p className="text-xs text-slate-400">
            Normalized multi-source signals ordered chronologically with deterministic correlation scores.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Filter className="h-3.5 w-3.5 text-slate-400" />
          <select
            aria-label="Filter timeline by source type"
            value={sourceFilter}
            onChange={(e) => setSourceFilter(e.target.value)}
            className="rounded-lg border border-[#1F2937] bg-[#0B1120] px-2.5 py-1.5 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
          >
            <option value="all">All Sources ({events.length})</option>
            <option value="alert">Alert</option>
            <option value="metric">Metric</option>
            <option value="log">Log</option>
            <option value="deployment">Deployment</option>
            <option value="security">Security</option>
            <option value="trace">Trace</option>
          </select>
        </div>
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          title="No correlated events"
          description="No normalized events match the selected filter."
        />
      ) : (
        <ol className="relative space-y-3 border-l border-[#1F2937] pl-5">
          {filtered.map((ev) => (
            <li
              key={ev.id}
              className="relative rounded-lg border border-[#1F2937] bg-[#0B1120] p-3.5"
            >
              <span className="absolute top-4 -left-[25px] h-2.5 w-2.5 rounded-full border border-cyan-400 bg-[#0B1120]" />
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono-telemetry text-[11px] text-slate-400">
                    {new Date(ev.occurred_at).toLocaleTimeString()}
                  </span>
                  <SeverityBadge severity={ev.severity} />
                  <span className="font-mono-telemetry rounded border border-slate-700 bg-[#111827] px-1.5 py-0.5 text-[10px] text-cyan-300 uppercase">
                    {ev.source_type} / {ev.source_system}
                  </span>
                  <span className="font-mono-telemetry rounded border border-indigo-500/30 bg-indigo-500/10 px-1.5 py-0.5 text-[10px] text-indigo-300">
                    {ev.service_name}
                  </span>
                </div>

                <div className="flex items-center gap-2">
                  {ev.correlation_reason ? (
                    <span className="font-mono-telemetry rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] text-emerald-300">
                      {ev.correlation_reason}
                      {ev.correlation_score !== undefined
                        ? ` (${ev.correlation_score.toFixed(2)})`
                        : ''}
                    </span>
                  ) : null}
                  {ev.raw_artifact_id ? (
                    <button
                      type="button"
                      onClick={() => onInspectArtifact(ev.raw_artifact_id!)}
                      className="inline-flex items-center gap-1 rounded border border-[#1F2937] bg-[#111827] px-2 py-1 text-[11px] text-cyan-300 hover:border-cyan-500/40"
                    >
                      <FileCode2 className="h-3 w-3" />
                      Raw Artifact
                    </button>
                  ) : null}
                </div>
              </div>

              <p className="mt-2 text-xs text-slate-200">{ev.message}</p>

              <div className="font-mono-telemetry mt-2 flex flex-wrap gap-3 text-[10px] text-slate-500">
                <span>event_type: {ev.event_type}</span>
                {ev.trace_id ? <span>trace: {ev.trace_id}</span> : null}
                {ev.deployment_id ? <span>deploy: {ev.deployment_id}</span> : null}
                {ev.error_signature ? <span>sig: {ev.error_signature}</span> : null}
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
