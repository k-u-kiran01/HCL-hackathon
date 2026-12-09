import { clsx } from 'clsx';
import type {
  AgentRunStatus,
  IncidentStatus,
  PolicyStatus,
  RemediationStatus,
  RiskLevel,
  SeverityLevel,
  UserRole,
  VerificationStatus,
} from '../../types/contracts';

export function SeverityBadge({ severity }: { severity: SeverityLevel }) {
  const styles: Record<SeverityLevel, string> = {
    sev1: 'border-red-500/50 bg-red-500/15 text-red-300',
    sev2: 'border-amber-500/50 bg-amber-500/15 text-amber-300',
    sev3: 'border-cyan-500/40 bg-cyan-500/10 text-cyan-300',
    sev4: 'border-slate-600 bg-slate-800/70 text-slate-300',
  };
  return (
    <span
      className={clsx(
        'font-mono-telemetry inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider',
        styles[severity],
      )}
    >
      {severity}
    </span>
  );
}

export function IncidentStatusBadge({ status }: { status: IncidentStatus }) {
  const styles: Record<IncidentStatus, string> = {
    detected: 'border-slate-600 bg-slate-800 text-slate-200',
    correlating: 'border-indigo-500/40 bg-indigo-500/15 text-indigo-300',
    investigating: 'border-cyan-500/50 bg-cyan-500/15 text-cyan-300',
    rca_ready: 'border-violet-500/50 bg-violet-500/15 text-violet-300',
    remediation_proposed: 'border-amber-500/40 bg-amber-500/15 text-amber-300',
    pending_approval: 'border-amber-500/60 bg-amber-500/20 text-amber-200',
    approved: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300',
    executing: 'border-cyan-400/60 bg-cyan-500/20 text-cyan-200',
    verifying_recovery: 'border-sky-500/50 bg-sky-500/15 text-sky-200',
    resolved: 'border-emerald-500/50 bg-emerald-500/20 text-emerald-300',
    closed: 'border-slate-700 bg-slate-900 text-slate-400',
  };
  return (
    <span
      className={clsx(
        'font-mono-telemetry inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium uppercase tracking-wide',
        styles[status],
      )}
    >
      {status.replace(/_/g, ' ')}
    </span>
  );
}

export function RemediationStatusBadge({ status }: { status: RemediationStatus }) {
  const styles: Record<RemediationStatus, string> = {
    proposed: 'border-slate-600 bg-slate-800 text-slate-200',
    pending_approval: 'border-amber-500/60 bg-amber-500/20 text-amber-200',
    approved: 'border-emerald-500/50 bg-emerald-500/15 text-emerald-300',
    rejected: 'border-red-500/50 bg-red-500/15 text-red-300',
    expired: 'border-slate-600 bg-slate-800 text-slate-400',
    executing: 'border-cyan-500/60 bg-cyan-500/20 text-cyan-200',
    executed: 'border-emerald-500/60 bg-emerald-500/20 text-emerald-200',
    failed: 'border-red-500/60 bg-red-500/20 text-red-200',
    rolled_back: 'border-amber-500/50 bg-amber-500/15 text-amber-300',
  };
  return (
    <span
      className={clsx(
        'font-mono-telemetry inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium uppercase',
        styles[status],
      )}
    >
      {status.replace(/_/g, ' ')}
    </span>
  );
}

export function RiskBadge({ risk }: { risk: RiskLevel }) {
  const styles: Record<RiskLevel, string> = {
    low: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300',
    medium: 'border-amber-500/40 bg-amber-500/15 text-amber-300',
    high: 'border-orange-500/50 bg-orange-500/15 text-orange-300',
    critical: 'border-red-500/60 bg-red-500/20 text-red-300',
  };
  return (
    <span
      className={clsx(
        'font-mono-telemetry inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-semibold uppercase',
        styles[risk],
      )}
    >
      RISK: {risk}
    </span>
  );
}

export function PolicyBadge({ status }: { status: PolicyStatus }) {
  const styles: Record<PolicyStatus, string> = {
    pending: 'border-slate-600 bg-slate-800 text-slate-300',
    passed: 'border-emerald-500/50 bg-emerald-500/15 text-emerald-300',
    failed: 'border-red-500/50 bg-red-500/15 text-red-300',
  };
  return (
    <span
      className={clsx(
        'font-mono-telemetry inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-semibold uppercase',
        styles[status],
      )}
    >
      POLICY: {status}
    </span>
  );
}

export function VerificationBadge({ status }: { status: VerificationStatus }) {
  const styles: Record<VerificationStatus, string> = {
    pending: 'border-slate-600 bg-slate-800 text-slate-300',
    passed: 'border-emerald-500/50 bg-emerald-500/15 text-emerald-300',
    failed: 'border-red-500/60 bg-red-500/20 text-red-300',
    inconclusive: 'border-amber-500/50 bg-amber-500/15 text-amber-300',
  };
  return (
    <span
      className={clsx(
        'font-mono-telemetry inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-semibold uppercase',
        styles[status],
      )}
    >
      {status}
    </span>
  );
}

export function AgentStatusBadge({ status }: { status: AgentRunStatus }) {
  const styles: Record<AgentRunStatus, string> = {
    pending: 'border-slate-700 bg-slate-800 text-slate-400',
    running: 'border-cyan-500/50 bg-cyan-500/15 text-cyan-300 animate-pulse',
    completed: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300',
    failed: 'border-red-500/50 bg-red-500/15 text-red-300',
    skipped: 'border-slate-700 bg-slate-900 text-slate-500',
  };
  return (
    <span
      className={clsx(
        'font-mono-telemetry inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium uppercase',
        styles[status],
      )}
    >
      {status}
    </span>
  );
}

export function RoleBadge({ role }: { role: UserRole }) {
  const styles: Record<UserRole, string> = {
    viewer: 'border-slate-600 bg-slate-800 text-slate-300',
    responder: 'border-cyan-500/40 bg-cyan-500/15 text-cyan-300',
    approver: 'border-amber-500/50 bg-amber-500/15 text-amber-300',
    admin: 'border-violet-500/50 bg-violet-500/15 text-violet-300',
  };
  return (
    <span
      className={clsx(
        'font-mono-telemetry inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-semibold uppercase',
        styles[role],
      )}
    >
      {role}
    </span>
  );
}
