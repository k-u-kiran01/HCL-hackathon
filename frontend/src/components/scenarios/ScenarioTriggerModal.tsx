import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Flame, Play, X } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../../api/provider';
import { ErrorBanner } from '../common/ErrorBanner';
import { SeverityBadge } from '../common/StatusBadge';

export interface ScenarioTriggerModalProps {
  open: boolean;
  onClose: () => void;
}

export function ScenarioTriggerModal({ open, onClose }: ScenarioTriggerModalProps) {
  const [selectedId, setSelectedId] = useState<string>('SCN-01');
  const [autoInvestigate, setAutoInvestigate] = useState(true);
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const scenariosQuery = useQuery({
    queryKey: ['scenarios'],
    queryFn: () => api.listScenarios(),
    enabled: open,
  });

  const triggerMutation = useMutation({
    mutationFn: () => api.triggerScenario(selectedId, { auto_investigate: autoInvestigate }),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ['incidents'] });
      onClose();
      navigate(`/incidents/${res.incident_id}`);
    },
  });

  if (!open) return null;

  const scenarios = scenariosQuery.data ?? [];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-label="Launch Synthetic Scenario"
    >
      <div className="flex max-h-[90vh] w-full max-w-2xl flex-col rounded-xl border border-[#1F2937] bg-[#111827] shadow-2xl">
        <div className="flex items-center justify-between border-b border-[#1F2937] px-5 py-4">
          <div className="flex items-center gap-2.5">
            <Flame className="h-4 w-4 text-amber-400" />
            <div>
              <h2 className="text-sm font-semibold text-slate-100">
                Launch Synthetic Incident Scenario
              </h2>
              <p className="text-xs text-slate-400">
                Replay deterministic multi-source telemetry into the ingestion & correlation pipeline.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close scenario modal"
            className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-4 overflow-y-auto p-5">
          {scenariosQuery.error ? <ErrorBanner error={scenariosQuery.error} /> : null}
          {triggerMutation.error ? <ErrorBanner error={triggerMutation.error} /> : null}

          {scenariosQuery.isLoading ? (
            <div className="space-y-2">
              {[1, 2, 3].map((i) => (
                <div key={i} className="h-20 animate-pulse rounded-lg bg-slate-800/70" />
              ))}
            </div>
          ) : (
            <div className="space-y-2.5">
              {scenarios.map((scn) => {
                const active = selectedId === scn.scenario_id;
                return (
                  <button
                    key={scn.scenario_id}
                    type="button"
                    onClick={() => setSelectedId(scn.scenario_id)}
                    className={`w-full rounded-lg border p-3.5 text-left transition ${
                      active
                        ? 'border-cyan-500/70 bg-cyan-500/10'
                        : 'border-[#1F2937] bg-[#0B1120] hover:border-slate-600'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-mono-telemetry rounded bg-slate-800 px-2 py-0.5 text-xs font-semibold text-cyan-300">
                          {scn.scenario_id}
                        </span>
                        <span className="text-sm font-semibold text-slate-100">{scn.title}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <SeverityBadge severity={scn.severity} />
                        <span className="font-mono-telemetry text-[11px] text-slate-400">
                          {scn.primary_service}
                        </span>
                      </div>
                    </div>
                    <p className="mt-1.5 text-xs text-slate-400">{scn.description}</p>
                  </button>
                );
              })}
            </div>
          )}

          <label className="flex items-center gap-2.5 rounded-lg border border-[#1F2937] bg-[#0B1120] px-3.5 py-2.5 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={autoInvestigate}
              onChange={(e) => setAutoInvestigate(e.target.checked)}
              className="h-4 w-4 rounded border-slate-600 bg-slate-900 text-cyan-500 focus:ring-cyan-500"
            />
            <span>
              Automatically start parallel 4-agent LangGraph investigation upon ingestion
            </span>
          </label>
        </div>

        <div className="flex items-center justify-end gap-2.5 border-t border-[#1F2937] px-5 py-3.5">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-[#1F2937] bg-[#0B1120] px-4 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={triggerMutation.isPending || !selectedId}
            onClick={() => triggerMutation.mutate()}
            className="inline-flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {triggerMutation.isPending ? 'Ingesting Scenario...' : `Trigger ${selectedId}`}
          </button>
        </div>
      </div>
    </div>
  );
}
