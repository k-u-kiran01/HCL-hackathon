import { CheckCircle2, FileTerminal, Terminal, XCircle } from 'lucide-react';
import type { ExecutionRun, RecoveryVerification } from '../../types/contracts';
import { EmptyState } from '../common/EmptyState';
import { VerificationBadge } from '../common/StatusBadge';

export interface ExecutionRecoveryPanelProps {
  executions: ExecutionRun[];
  verifications: RecoveryVerification[];
  isLoading?: boolean;
  onInspectArtifact: (artifactId: string) => void;
}

export function ExecutionRecoveryPanel({
  executions,
  verifications,
  isLoading = false,
  onInspectArtifact,
}: ExecutionRecoveryPanelProps) {
  if (isLoading) {
    return (
      <div className="space-y-3">
        <div className="h-32 animate-pulse rounded-xl bg-slate-800/60" />
        <div className="h-32 animate-pulse rounded-xl bg-slate-800/60" />
      </div>
    );
  }

  if (executions.length === 0 && verifications.length === 0) {
    return (
      <EmptyState
        title="No Execution or Verification Runs Yet"
        description="Approve and execute a remediation action to view deterministic sandbox logs and recovery health checks."
        icon={<Terminal className="h-5 w-5" />}
      />
    );
  }

  return (
    <div className="space-y-6">
      {/* Execution Runs */}
      <div className="space-y-3">
        <h3 className="text-sm font-semibold text-slate-100">Sandbox Execution Runs</h3>
        {executions.map((exec) => (
          <div
            key={exec.id}
            className="rounded-xl border border-[#1F2937] bg-[#0B1120] p-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className={`font-mono-telemetry rounded border px-2 py-0.5 text-[11px] font-semibold uppercase ${
                    exec.status === 'succeeded'
                      ? 'border-emerald-500/50 bg-emerald-500/15 text-emerald-300'
                      : exec.status === 'failed'
                        ? 'border-red-500/50 bg-red-500/15 text-red-300'
                        : 'border-cyan-500/50 bg-cyan-500/15 text-cyan-300'
                  }`}
                >
                  {exec.status}
                </span>
                <span className="font-mono-telemetry text-xs text-slate-300">
                  target: {exec.sandbox_target}
                </span>
              </div>

              {exec.stdout_artifact_id ? (
                <button
                  type="button"
                  onClick={() => onInspectArtifact(exec.stdout_artifact_id!)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#1F2937] bg-[#111827] px-2.5 py-1 text-xs text-cyan-300 hover:border-cyan-500/40"
                >
                  <FileTerminal className="h-3.5 w-3.5" />
                  Inspect Stdout Artifact
                </button>
              ) : null}
            </div>

            <pre className="font-mono-telemetry mt-2.5 overflow-x-auto rounded border border-[#1F2937] bg-[#111827] p-2.5 text-[11px] text-slate-200">
              {exec.command_summary}
            </pre>

            <div className="font-mono-telemetry mt-2 flex flex-wrap gap-4 text-[10px] text-slate-500">
              <span>idempotency_key: {exec.idempotency_key}</span>
              {exec.completed_at ? (
                <span>completed: {new Date(exec.completed_at).toLocaleTimeString()}</span>
              ) : null}
            </div>
            {exec.error_message ? (
              <p className="mt-2 text-xs text-red-300">{exec.error_message}</p>
            ) : null}
          </div>
        ))}
      </div>

      {/* Recovery Verifications */}
      <div className="space-y-3">
        <h3 className="text-sm font-semibold text-slate-100">
          Deterministic Recovery Verification
        </h3>
        {verifications.map((ver) => (
          <div
            key={ver.id}
            data-testid={`verification-card-${ver.id}`}
            className="rounded-xl border border-[#1F2937] bg-[#0B1120] p-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <VerificationBadge status={ver.status} />
                <span className="text-xs font-medium text-slate-200">{ver.summary}</span>
              </div>
              <span className="font-mono-telemetry text-[11px] text-slate-500">
                {new Date(ver.verified_at).toLocaleTimeString()}
              </span>
            </div>

            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#1F2937] text-[11px] text-slate-400 uppercase">
                    <th className="py-2 pr-3">Health Check</th>
                    <th className="py-2 pr-3">Observed</th>
                    <th className="py-2 pr-3">Threshold</th>
                    <th className="py-2">Result</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1F2937]">
                  {ver.checks_json.map((chk, idx) => (
                    <tr key={idx}>
                      <td className="py-2 pr-3 font-medium text-slate-200">{chk.name}</td>
                      <td className="font-mono-telemetry py-2 pr-3 text-cyan-300">
                        {chk.observed}
                      </td>
                      <td className="font-mono-telemetry py-2 pr-3 text-slate-400">
                        {chk.threshold}
                      </td>
                      <td className="py-2">
                        {chk.passed ? (
                          <span className="inline-flex items-center gap-1 text-emerald-400">
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            PASS
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-red-400">
                            <XCircle className="h-3.5 w-3.5" />
                            FAIL
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
