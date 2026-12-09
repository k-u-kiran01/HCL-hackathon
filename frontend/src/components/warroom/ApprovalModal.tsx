import { useMutation, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, Check, Copy, ShieldCheck, X } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { ApiClientError } from '../../api/client';
import { api } from '../../api/provider';
import type { RemediationAction } from '../../types/contracts';
import { ErrorBanner } from '../common/ErrorBanner';

export interface ApprovalModalProps {
  action: RemediationAction | null;
  incidentId: string;
  onClose: () => void;
}

export function ApprovalModal({ action, incidentId, onClose }: ApprovalModalProps) {
  const [rationale, setRationale] = useState('');
  const [copied, setCopied] = useState(false);
  const [conflictStale, setConflictStale] = useState(false);
  const queryClient = useQueryClient();

  const approveMutation = useMutation({
    mutationFn: (payload: {
      action_version: number;
      action_parameters_sha256: string;
      rationale: string;
    }) => api.approveRemediation(action!.id, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['remediations', incidentId] });
      void queryClient.invalidateQueries({ queryKey: ['incident', incidentId] });
      void queryClient.invalidateQueries({ queryKey: ['audit', incidentId] });
      setRationale('');
      setConflictStale(false);
      onClose();
    },
    onError: (err) => {
      if (err instanceof ApiClientError && err.status === 409) {
        setConflictStale(true);
        void queryClient.invalidateQueries({ queryKey: ['remediations', incidentId] });
      }
    },
  });

  if (!action) return null;

  const handleCopySha = async () => {
    await navigator.clipboard?.writeText(action.parameters_sha256);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!rationale.trim()) return;
    approveMutation.mutate({
      action_version: action.version,
      action_parameters_sha256: action.parameters_sha256,
      rationale: rationale.trim(),
    });
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-label="Approve Remediation Action"
    >
      <div className="flex max-h-[90vh] w-full max-w-xl flex-col rounded-xl border border-[#1F2937] bg-[#111827] shadow-2xl">
        <div className="flex items-center justify-between border-b border-[#1F2937] px-5 py-4">
          <div className="flex items-center gap-2.5">
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
            <div>
              <h2 className="text-sm font-semibold text-slate-100">
                Cryptographic HITL Approval Sign-Off
              </h2>
              <p className="text-xs text-slate-400">
                Binds your approval strictly to the exact action version and parameter SHA-256 digest.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close approval modal"
            className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 overflow-y-auto p-5">
          {conflictStale ? (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-lg border border-amber-500/50 bg-amber-500/15 p-3 text-xs text-amber-200"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
              <div>
                <div className="font-semibold">409 Conflict — Stale or Expired Proposal</div>
                <p className="mt-0.5">
                  The remediation version or SHA-256 changed on the server. The action list has been refreshed—close and review the updated proposal before approving.
                </p>
              </div>
            </div>
          ) : null}

          {approveMutation.error && !conflictStale ? (
            <ErrorBanner error={approveMutation.error} title="Approval Failed" />
          ) : null}

          <div className="space-y-2.5 rounded-lg border border-[#1F2937] bg-[#0B1120] p-3.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="text-slate-400">Action Type: </span>
                <span className="font-mono-telemetry font-semibold text-cyan-300">
                  {action.action_type}
                </span>
              </div>
              <div>
                <span className="text-slate-400">Target Service: </span>
                <span className="font-mono-telemetry font-semibold text-slate-100">
                  {action.target_service_name ?? action.target_service_id}
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#1F2937] pt-2">
              <div>
                <span className="text-slate-400">Bound Version: </span>
                <span
                  data-testid="approval-action-version"
                  className="font-mono-telemetry rounded bg-slate-800 px-1.5 py-0.5 font-bold text-emerald-300"
                >
                  v{action.version}
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="text-slate-400">SHA-256: </span>
                <code
                  data-testid="approval-parameters-sha256"
                  className="font-mono-telemetry rounded bg-slate-900 px-1.5 py-0.5 text-[11px] text-amber-300"
                >
                  {action.parameters_sha256.slice(0, 16)}...
                </code>
                <button
                  type="button"
                  onClick={handleCopySha}
                  aria-label="Copy SHA-256 digest"
                  className="inline-flex items-center gap-1 rounded border border-[#1F2937] bg-[#111827] px-1.5 py-0.5 text-[10px] text-slate-300 hover:bg-slate-800"
                >
                  {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                  {copied ? 'Copied' : 'Copy'}
                </button>
              </div>
            </div>

            <div className="border-t border-[#1F2937] pt-2">
              <div className="mb-1 text-[11px] text-slate-400">Parameters JSON</div>
              <pre className="font-mono-telemetry overflow-x-auto rounded bg-[#111827] p-2.5 text-[11px] text-slate-200">
                {JSON.stringify(action.parameters_json, null, 2)}
              </pre>
            </div>
          </div>

          <div>
            <label
              htmlFor="approval-rationale"
              className="mb-1.5 block text-xs font-medium text-slate-300"
            >
              Approval Rationale (Required)
            </label>
            <textarea
              id="approval-rationale"
              required
              rows={3}
              value={rationale}
              onChange={(e) => setRationale(e.target.value)}
              placeholder="e.g. Verified rollback target v2.13.4 is last known healthy release."
              className="w-full rounded-lg border border-[#1F2937] bg-[#0B1120] px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
            />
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
              disabled={approveMutation.isPending || !rationale.trim()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              {approveMutation.isPending ? 'Signing Approval...' : 'Confirm Approval'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
