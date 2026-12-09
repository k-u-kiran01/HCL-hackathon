import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  AlertOctagon,
  Check,
  Copy,
  Play,
  RotateCcw,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { useState } from 'react';
import { api } from '../../api/provider';
import { canApprove, canRespond, useAuthStore } from '../../store/authStore';
import type { RemediationAction } from '../../types/contracts';
import { EmptyState } from '../common/EmptyState';
import { ErrorBanner } from '../common/ErrorBanner';
import { PolicyBadge, RemediationStatusBadge, RiskBadge } from '../common/StatusBadge';
import { ApprovalModal } from './ApprovalModal';
import { RejectionModal } from './RejectionModal';

export interface RemediationPanelProps {
  incidentId: string;
  remediations: RemediationAction[];
  isLoading?: boolean;
  canProposeNow?: boolean;
}

function generateIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `idem-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function RemediationPanel({
  incidentId,
  remediations,
  isLoading = false,
  canProposeNow = false,
}: RemediationPanelProps) {
  const user = useAuthStore((s) => s.user);
  const responderAllowed = canRespond(user);
  const approverAllowed = canApprove(user);
  const queryClient = useQueryClient();

  const [approveTarget, setApproveTarget] = useState<RemediationAction | null>(null);
  const [rejectTarget, setRejectTarget] = useState<RemediationAction | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [executingId, setExecutingId] = useState<string | null>(null);

  const proposeMutation = useMutation({
    mutationFn: () => api.proposeRemediation(incidentId, {}),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['remediations', incidentId] });
      void queryClient.invalidateQueries({ queryKey: ['incident', incidentId] });
      void queryClient.invalidateQueries({ queryKey: ['audit', incidentId] });
    },
  });

  const executeMutation = useMutation({
    mutationFn: ({ actionId, idempotencyKey }: { actionId: string; idempotencyKey: string }) => {
      setExecutingId(actionId);
      return api.executeRemediation(actionId, idempotencyKey);
    },
    onSettled: () => {
      setExecutingId(null);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['remediations', incidentId] });
      void queryClient.invalidateQueries({ queryKey: ['executions', incidentId] });
      void queryClient.invalidateQueries({ queryKey: ['verifications', incidentId] });
      void queryClient.invalidateQueries({ queryKey: ['incident', incidentId] });
      void queryClient.invalidateQueries({ queryKey: ['audit', incidentId] });
    },
  });

  const handleCopySha = async (action: RemediationAction) => {
    await navigator.clipboard?.writeText(action.parameters_sha256);
    setCopiedId(action.id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  if (isLoading) {
    return (
      <div className="space-y-3">
        {[1, 2].map((i) => (
          <div key={i} className="h-44 animate-pulse rounded-xl bg-slate-800/60" />
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-100">
            Remediation Proposals & HITL Governance
          </h3>
          <p className="text-xs text-slate-400">
            Allowlisted actions require policy validation and cryptographic approver sign-off before execution.
          </p>
        </div>

        <button
          type="button"
          disabled={!responderAllowed || proposeMutation.isPending || !canProposeNow}
          title={
            !responderAllowed
              ? 'Requires responder, approver, or admin role'
              : !canProposeNow
                ? 'Available when incident is in rca_ready status'
                : 'Generate allowlisted remediation proposal'
          }
          onClick={() => proposeMutation.mutate()}
          className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
        >
          <Sparkles className="h-3.5 w-3.5" />
          {proposeMutation.isPending ? 'Proposing...' : 'Propose Remediation'}
        </button>
      </div>

      {proposeMutation.error ? <ErrorBanner error={proposeMutation.error} /> : null}
      {executeMutation.error ? (
        <ErrorBanner error={executeMutation.error} title="Execution Blocked" />
      ) : null}

      {remediations.length === 0 ? (
        <EmptyState
          title="No Remediation Proposals Yet"
          description="Once ranked RCA hypotheses are ready, responders can generate policy-checked remediation proposals."
        />
      ) : (
        <div className="space-y-4">
          {remediations.map((action) => {
            const canDecide =
              action.status === 'pending_approval' || action.status === 'proposed';
            const canExecute = action.status === 'approved';
            const isExecutingThis = executingId === action.id && executeMutation.isPending;

            return (
              <div
                key={action.id}
                data-testid={`remediation-card-${action.id}`}
                className="rounded-xl border border-[#1F2937] bg-[#0B1120] p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono-telemetry rounded border border-cyan-500/40 bg-cyan-500/15 px-2 py-0.5 text-[11px] font-semibold text-cyan-200">
                      {action.action_type}
                    </span>
                    <RemediationStatusBadge status={action.status} />
                    <RiskBadge risk={action.risk_level} />
                    <PolicyBadge status={action.policy_validation_status} />
                  </div>

                  <div className="font-mono-telemetry flex items-center gap-2 text-[11px] text-slate-400">
                    <span>v{action.version}</span>
                    <span>•</span>
                    <span>{action.parameters_sha256.slice(0, 12)}...</span>
                    <button
                      type="button"
                      onClick={() => handleCopySha(action)}
                      aria-label="Copy parameters sha256"
                      className="inline-flex items-center gap-1 rounded border border-[#1F2937] bg-[#111827] px-1.5 py-0.5 text-[10px] text-slate-300 hover:bg-slate-800"
                    >
                      {copiedId === action.id ? (
                        <Check className="h-3 w-3 text-emerald-400" />
                      ) : (
                        <Copy className="h-3 w-3" />
                      )}
                      SHA-256
                    </button>
                  </div>
                </div>

                <h4 className="mt-2.5 text-sm font-semibold text-slate-100">{action.title}</h4>
                <p className="mt-1 text-xs text-slate-300">{action.description}</p>

                {action.policy_violations_json.length > 0 ? (
                  <div className="mt-3 rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-200">
                    <div className="flex items-center gap-1.5 font-semibold">
                      <AlertOctagon className="h-3.5 w-3.5 text-red-400" />
                      Policy Violations
                    </div>
                    <ul className="mt-1 list-disc pl-4">
                      {action.policy_violations_json.map((v, idx) => (
                        <li key={idx}>{v}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}

                <div className="mt-3 grid grid-cols-1 gap-3 lg:grid-cols-2">
                  <div>
                    <div className="mb-1 text-[11px] font-medium text-slate-400">
                      Parameters ({action.target_service_name ?? action.target_service_id})
                    </div>
                    <pre className="font-mono-telemetry overflow-x-auto rounded-lg border border-[#1F2937] bg-[#111827] p-3 text-[11px] text-cyan-200">
                      {JSON.stringify(action.parameters_json, null, 2)}
                    </pre>
                  </div>

                  <div>
                    <div className="mb-1 text-[11px] font-medium text-slate-400">
                      Structured Rollback Plan & Expected Impact
                    </div>
                    <div className="rounded-lg border border-[#1F2937] bg-[#111827] p-3 text-xs text-slate-300">
                      <p className="text-emerald-300/90">{action.expected_impact}</p>
                      <pre className="font-mono-telemetry mt-2 overflow-x-auto text-[11px] text-slate-400">
                        {JSON.stringify(action.rollback_plan_json, null, 2)}
                      </pre>
                    </div>
                  </div>
                </div>

                {action.approvals && action.approvals.length > 0 ? (
                  <div className="mt-3 space-y-1.5 border-t border-[#1F2937] pt-3">
                    {action.approvals.map((appr) => (
                      <div
                        key={appr.id}
                        className="font-mono-telemetry flex flex-wrap items-center justify-between gap-2 rounded border border-[#1F2937] bg-[#111827] px-3 py-1.5 text-[11px]"
                      >
                        <span
                          className={
                            appr.decision === 'approved' ? 'text-emerald-300' : 'text-red-300'
                          }
                        >
                          {appr.decision.toUpperCase()} by {appr.decided_by_email ?? appr.decided_by_user_id} (v
                          {appr.action_version})
                        </span>
                        <span className="text-slate-400">{appr.rationale}</span>
                      </div>
                    ))}
                  </div>
                ) : null}

                {/* RBAC-aware Action Buttons */}
                <div className="mt-4 flex flex-wrap items-center justify-end gap-2.5 border-t border-[#1F2937] pt-3">
                  {canDecide ? (
                    <>
                      <button
                        type="button"
                        disabled={!approverAllowed}
                        title={
                          approverAllowed
                            ? 'Reject and trigger targeted reinvestigation'
                            : 'Requires approver or admin role'
                        }
                        onClick={() => setRejectTarget(action)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-red-500/40 bg-red-500/10 px-3.5 py-2 text-xs font-semibold text-red-200 hover:bg-red-500/20 disabled:cursor-not-allowed disabled:border-slate-700 disabled:bg-slate-800 disabled:text-slate-500"
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        Reject
                      </button>

                      <button
                        type="button"
                        disabled={!approverAllowed}
                        title={
                          approverAllowed
                            ? 'Approve remediation bound to version & SHA-256'
                            : 'Requires approver or admin role'
                        }
                        onClick={() => setApproveTarget(action)}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
                      >
                        <ShieldCheck className="h-3.5 w-3.5" />
                        Approve
                      </button>
                    </>
                  ) : null}

                  <button
                    type="button"
                    disabled={!approverAllowed || !canExecute || isExecutingThis}
                    title={
                      !approverAllowed
                        ? 'Requires approver or admin role'
                        : !canExecute
                          ? 'Requires approved remediation status'
                          : 'Execute approved action against sandbox'
                    }
                    onClick={() =>
                      executeMutation.mutate({
                        actionId: action.id,
                        idempotencyKey: generateIdempotencyKey(),
                      })
                    }
                    className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
                  >
                    <Play className="h-3.5 w-3.5" />
                    {isExecutingThis ? 'Executing...' : 'Execute Approved Action'}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      <ApprovalModal
        action={approveTarget}
        incidentId={incidentId}
        onClose={() => setApproveTarget(null)}
      />
      <RejectionModal
        action={rejectTarget}
        incidentId={incidentId}
        onClose={() => setRejectTarget(null)}
      />
    </div>
  );
}
