import { useMutation, useQueryClient } from '@tanstack/react-query';
import { RotateCcw, X } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { api } from '../../api/provider';
import type { AgentName, RemediationAction } from '../../types/contracts';
import { ErrorBanner } from '../common/ErrorBanner';

const SPECIALIST_AGENTS: Array<{ id: AgentName; label: string }> = [
  { id: 'monitoring_agent', label: 'Monitoring Agent' },
  { id: 'log_analysis_agent', label: 'Log Analysis Agent' },
  { id: 'security_agent', label: 'Security Agent' },
  { id: 'knowledge_retrieval_agent', label: 'Knowledge Retrieval Agent' },
];

export interface RejectionModalProps {
  action: RemediationAction | null;
  incidentId: string;
  onClose: () => void;
}

export function RejectionModal({ action, incidentId, onClose }: RejectionModalProps) {
  const [rationale, setRationale] = useState('');
  const [selectedAgents, setSelectedAgents] = useState<AgentName[]>([]);
  const queryClient = useQueryClient();

  const rejectMutation = useMutation({
    mutationFn: () =>
      api.rejectRemediation(action!.id, {
        rationale: rationale.trim(),
        target_agents: selectedAgents.length > 0 ? selectedAgents : null,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['remediations', incidentId] });
      void queryClient.invalidateQueries({ queryKey: ['investigations', incidentId] });
      void queryClient.invalidateQueries({ queryKey: ['incident', incidentId] });
      void queryClient.invalidateQueries({ queryKey: ['audit', incidentId] });
      setRationale('');
      setSelectedAgents([]);
      onClose();
    },
  });

  if (!action) return null;

  const toggleAgent = (agent: AgentName) => {
    setSelectedAgents((prev) =>
      prev.includes(agent) ? prev.filter((a) => a !== agent) : [...prev, agent],
    );
  };

  const isRationaleValid = rationale.trim().length >= 5;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!isRationaleValid) return;
    rejectMutation.mutate();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-label="Reject Remediation and Reinvestigate"
    >
      <div className="flex max-h-[90vh] w-full max-w-lg flex-col rounded-xl border border-[#1F2937] bg-[#111827] shadow-2xl">
        <div className="flex items-center justify-between border-b border-[#1F2937] px-5 py-4">
          <div className="flex items-center gap-2.5">
            <RotateCcw className="h-4 w-4 text-red-400" />
            <div>
              <h2 className="text-sm font-semibold text-slate-100">
                Reject Remediation & Trigger Reinvestigation
              </h2>
              <p className="text-xs text-slate-400">
                Feedback is routed directly into LangGraph targeted reinvestigation.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close rejection modal"
            className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 overflow-y-auto p-5">
          {rejectMutation.error ? (
            <ErrorBanner error={rejectMutation.error} title="Rejection Failed" />
          ) : null}

          <div>
            <label
              htmlFor="rejection-rationale"
              className="mb-1.5 block text-xs font-medium text-slate-300"
            >
              Rejection Feedback Rationale (min 5 characters)
            </label>
            <textarea
              id="rejection-rationale"
              required
              minLength={5}
              rows={3}
              value={rationale}
              onChange={(e) => setRationale(e.target.value)}
              placeholder="Explain why this proposal is unsafe or inaccurate and what signals should be re-checked..."
              className="w-full rounded-lg border border-[#1F2937] bg-[#0B1120] px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-red-500 focus:outline-none"
            />
          </div>

          <div>
            <div className="mb-1.5 text-xs font-medium text-slate-300">
              Target Specific Agents (Optional — auto-routed if empty)
            </div>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {SPECIALIST_AGENTS.map((agent) => (
                <label
                  key={agent.id}
                  className="flex items-center gap-2 rounded-lg border border-[#1F2937] bg-[#0B1120] px-3 py-2 text-xs text-slate-300"
                >
                  <input
                    type="checkbox"
                    checked={selectedAgents.includes(agent.id)}
                    onChange={() => toggleAgent(agent.id)}
                    className="h-3.5 w-3.5 rounded border-slate-600 bg-slate-900 text-cyan-500"
                  />
                  <span>{agent.label}</span>
                </label>
              ))}
            </div>
          </div>

          <div className="flex items-center justify-end gap-2.5 border-t border-[#1F2937] pt-3">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-[#1F2937] bg-[#0B1120] px-4 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={rejectMutation.isPending || !isRationaleValid}
              className="inline-flex items-center gap-1.5 rounded-lg bg-red-500 px-4 py-2 text-xs font-semibold text-white hover:bg-red-400 disabled:opacity-50"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              {rejectMutation.isPending ? 'Rejecting...' : 'Reject & Reinvestigate'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
