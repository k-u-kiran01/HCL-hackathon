import { clsx } from 'clsx';
import { Check } from 'lucide-react';
import type { IncidentStatus } from '../../types/contracts';

const LIFECYCLE_STEPS: Array<{ status: IncidentStatus; label: string }> = [
  { status: 'detected', label: 'Detected' },
  { status: 'correlating', label: 'Correlating' },
  { status: 'investigating', label: 'Investigating' },
  { status: 'rca_ready', label: 'RCA Ready' },
  { status: 'remediation_proposed', label: 'Proposed' },
  { status: 'pending_approval', label: 'Approval' },
  { status: 'approved', label: 'Approved' },
  { status: 'executing', label: 'Executing' },
  { status: 'verifying_recovery', label: 'Verifying' },
  { status: 'resolved', label: 'Resolved' },
  { status: 'closed', label: 'Closed' },
];

export function LifecycleStepper({ status }: { status: IncidentStatus }) {
  const currentIdx = LIFECYCLE_STEPS.findIndex((s) => s.status === status);

  return (
    <div
      aria-label="Incident lifecycle progress"
      className="overflow-x-auto rounded-lg border border-[#1F2937] bg-[#0B1120] px-3 py-2.5"
    >
      <ol className="flex min-w-max items-center gap-1">
        {LIFECYCLE_STEPS.map((step, idx) => {
          const isCompleted = idx < currentIdx;
          const isCurrent = idx === currentIdx;
          return (
            <li key={step.status} className="flex items-center">
              <div
                className={clsx(
                  'font-mono-telemetry flex items-center gap-1 rounded px-2 py-1 text-[10px] font-medium tracking-wide uppercase transition-colors',
                  isCompleted && 'bg-emerald-500/15 text-emerald-300',
                  isCurrent &&
                    'border border-cyan-500/50 bg-cyan-500/20 font-semibold text-cyan-200',
                  !isCompleted && !isCurrent && 'text-slate-500',
                )}
              >
                {isCompleted ? <Check className="h-3 w-3 text-emerald-400" /> : null}
                <span>{step.label}</span>
              </div>
              {idx < LIFECYCLE_STEPS.length - 1 ? (
                <div
                  className={clsx(
                    'mx-1 h-px w-3',
                    isCompleted ? 'bg-emerald-500/50' : 'bg-[#1F2937]',
                  )}
                />
              ) : null}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
