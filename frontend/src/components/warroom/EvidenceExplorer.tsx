import { AlertTriangle, FileCode2, Search } from 'lucide-react';
import { useState } from 'react';
import type { EvidenceItem } from '../../types/contracts';
import { EmptyState } from '../common/EmptyState';

export interface EvidenceExplorerProps {
  evidence: EvidenceItem[];
  isLoading?: boolean;
  onInspectArtifact: (artifactId: string) => void;
}

export function EvidenceExplorer({
  evidence,
  isLoading = false,
  onInspectArtifact,
}: EvidenceExplorerProps) {
  const [search, setSearch] = useState('');
  const [sourceFilter, setSourceFilter] = useState('all');
  const [onlyContradictory, setOnlyContradictory] = useState(false);

  if (isLoading) {
    return (
      <div className="space-y-2.5">
        {[1, 2, 3].map((i) => (
          <div key={i} className="h-16 animate-pulse rounded-lg bg-slate-800/60" />
        ))}
      </div>
    );
  }

  const filtered = evidence.filter((item) => {
    if (sourceFilter !== 'all' && item.source_type !== sourceFilter) return false;
    if (onlyContradictory && !item.is_contradictory) return false;
    if (search.trim()) {
      const q = search.toLowerCase();
      return (
        item.title.toLowerCase().includes(q) ||
        item.excerpt.toLowerCase().includes(q) ||
        item.discovered_by_agent.toLowerCase().includes(q)
      );
    }
    return true;
  });

  const contradictoryCount = evidence.filter((e) => e.is_contradictory).length;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-100">Grounded Evidence Explorer</h3>
          <p className="text-xs text-slate-400">
            Every item is deterministically grounded to a real event, knowledge article, or artifact ID.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute top-2 left-2.5 h-3.5 w-3.5 text-slate-500" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search evidence..."
              className="rounded-lg border border-[#1F2937] bg-[#0B1120] py-1.5 pr-2.5 pl-8 text-xs text-slate-200 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
            />
          </div>

          <select
            aria-label="Filter evidence by source type"
            value={sourceFilter}
            onChange={(e) => setSourceFilter(e.target.value)}
            className="rounded-lg border border-[#1F2937] bg-[#0B1120] px-2.5 py-1.5 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
          >
            <option value="all">All Types</option>
            <option value="metric">Metric</option>
            <option value="log">Log</option>
            <option value="alert">Alert</option>
            <option value="deployment">Deployment</option>
            <option value="security">Security</option>
            <option value="knowledge_article">Knowledge Article</option>
          </select>

          <button
            type="button"
            onClick={() => setOnlyContradictory((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium ${
              onlyContradictory
                ? 'border-amber-500/60 bg-amber-500/20 text-amber-200'
                : 'border-[#1F2937] bg-[#0B1120] text-slate-300 hover:border-slate-600'
            }`}
          >
            <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
            Contradictory ({contradictoryCount})
          </button>
        </div>
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          title="No grounded evidence items"
          description="Evidence items appear here once parallel specialist agents complete verification."
        />
      ) : (
        <div className="space-y-2.5">
          {filtered.map((item) => (
            <div
              key={item.id}
              data-testid={`evidence-item-${item.id}`}
              className={`rounded-lg border p-3.5 ${
                item.is_contradictory
                  ? 'border-amber-500/50 bg-amber-500/5'
                  : 'border-[#1F2937] bg-[#0B1120]'
              }`}
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono-telemetry rounded border border-slate-700 bg-[#111827] px-1.5 py-0.5 text-[10px] text-cyan-300 uppercase">
                    {item.source_type}
                  </span>
                  <span className="font-mono-telemetry text-[11px] text-slate-400">
                    by {item.discovered_by_agent}
                  </span>
                  {item.is_contradictory ? (
                    <span className="font-mono-telemetry inline-flex items-center gap-1 rounded border border-amber-500/50 bg-amber-500/20 px-2 py-0.5 text-[10px] font-semibold text-amber-200 uppercase">
                      <AlertTriangle className="h-3 w-3" />
                      Contradictory
                    </span>
                  ) : null}
                </div>

                <div className="flex items-center gap-2.5">
                  <div className="flex items-center gap-1.5">
                    <span className="font-mono-telemetry text-[10px] text-slate-400">REL</span>
                    <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-800">
                      <div
                        className={`h-full ${item.is_contradictory ? 'bg-amber-400' : 'bg-emerald-400'}`}
                        style={{ width: `${Math.round(item.relevance_score * 100)}%` }}
                      />
                    </div>
                    <span className="font-mono-telemetry text-[11px] text-slate-200">
                      {item.relevance_score.toFixed(2)}
                    </span>
                  </div>

                  {item.raw_artifact_id ? (
                    <button
                      type="button"
                      onClick={() => onInspectArtifact(item.raw_artifact_id!)}
                      className="inline-flex items-center gap-1 rounded border border-[#1F2937] bg-[#111827] px-2 py-1 text-[11px] text-cyan-300 hover:border-cyan-500/40"
                    >
                      <FileCode2 className="h-3 w-3" />
                      Artifact
                    </button>
                  ) : null}
                </div>
              </div>

              <h4 className="mt-2 text-xs font-semibold text-slate-100">{item.title}</h4>
              <p className="mt-1 text-xs text-slate-400">{item.excerpt}</p>
              <div className="font-mono-telemetry mt-2 text-[10px] text-slate-500">
                source_ref_id: {item.source_ref_id}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
